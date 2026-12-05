<template>
  <el-drawer
    :model-value="modelValue"
    :size="drawerSize"
    destroy-on-close
    class="mh-preview-drawer"
    @update:model-value="$emit('update:modelValue', $event)"
    @open="handleOpen"
    @closed="cleanupAll"
  >
    <template #header>
      <div class="mh-preview-header">
        <div class="mh-preview-heading">
          <span class="mh-preview-title">设备实时画面 · {{ deviceLabel || serial }}</span>
          <span class="mono mh-preview-serial">{{ serial }}</span>
        </div>
        <span class="mh-stamp is-lg" :class="statusStampClass">
          <span
            v-if="streamState === 'streaming'"
            class="mh-dot is-sm is-ok pulse"
            aria-hidden="true"
          />
          {{ statusBadgeText }}
        </span>
      </div>
    </template>

    <div class="mh-preview-body">
      <div class="mh-preview-toolbar">
        <div class="mh-preview-controls">
          <span class="mh-preview-label">分辨率</span>
          <el-select v-model="maxSize" size="small" style="width: 86px" @change="applyQualityConfig">
            <el-option :value="480" label="480p" />
            <el-option :value="720" label="720p" />
            <el-option :value="1080" label="1080p" />
          </el-select>

          <span class="mh-preview-label">帧率</span>
          <el-select v-model="maxFps" size="small" style="width: 84px" @change="applyQualityConfig">
            <el-option :value="10" label="10 fps" />
            <el-option :value="15" label="15 fps" />
            <el-option :value="30" label="30 fps" />
          </el-select>

          <span class="mh-preview-label">码率</span>
          <el-select v-model="bitRate" size="small" style="width: 92px" @change="applyQualityConfig">
            <el-option :value="1000000" label="1 Mbps" />
            <el-option :value="2000000" label="2 Mbps" />
            <el-option :value="4000000" label="4 Mbps" />
          </el-select>
        </div>

        <div class="mh-preview-actions">
          <button
            type="button"
            class="mh-btn is-sm"
            :disabled="!hasRenderedFrame"
            @click="captureCurrentFrame"
          >
            截取画面
          </button>
          <button type="button" class="mh-btn is-sm is-primary" @click="reconnect">重连</button>
        </div>
      </div>

      <div class="mh-preview-stats mono">
        <span class="mh-preview-stat">
          <span class="k">尺寸</span>
          <span class="v">{{ videoWidth > 0 ? `${videoWidth}×${videoHeight}` : "—" }}</span>
        </span>
        <span class="mh-preview-stat">
          <span class="k">实时 FPS</span>
          <span class="v">{{ liveFps }}</span>
        </span>
        <span class="mh-preview-stat">
          <span class="k">码流</span>
          <span class="v">{{ liveKbps }} KB/s</span>
        </span>
      </div>

      <div
        v-if="statusAlert"
        class="mh-stream-alert"
        :class="streamState === 'error' ? 'is-crit' : 'is-warn'"
      >
        {{ statusAlert }}
      </div>

      <div class="mh-stage">
        <div v-if="connecting && !hasRenderedFrame" class="mh-stage-overlay">
          <span class="mh-stage-spinner" aria-hidden="true" />
          <span>{{ statusMessage || "正在建立 scrcpy 实时投屏通道..." }}</span>
        </div>
        <canvas v-show="!useMseMode" ref="canvasRef" class="mh-screen-surface" />
        <video
          v-show="useMseMode"
          ref="videoRef"
          class="mh-screen-surface"
          autoplay
          muted
          playsinline
        />
      </div>
    </div>
  </el-drawer>
</template>

<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import { TOKEN_KEY } from "@/api/http";
import {
  FRAME_CONFIG,
  FRAME_DELTA,
  FRAME_FALLBACK_PNG,
  FRAME_KEYFRAME,
  MseH264Player,
  WebCodecsH264Player,
} from "@/utils/h264Player";

const props = defineProps<{
  modelValue: boolean;
  serial: string;
  deviceLabel?: string;
}>();

defineEmits<{
  (e: "update:modelValue", value: boolean): void;
}>();

const canvasRef = ref<HTMLCanvasElement | null>(null);
const videoRef = ref<HTMLVideoElement | null>(null);

const maxSize = ref(720);
const maxFps = ref(15);
const bitRate = ref(2_000_000);

const streamState = ref<"idle" | "starting" | "streaming" | "fallback" | "error" | "stopped">("idle");
const statusMessage = ref("");
const decoderMode = ref<"webcodecs" | "mse" | "png">("webcodecs");
const videoWidth = ref(0);
const videoHeight = ref(0);
const hasRenderedFrame = ref(false);
const connecting = ref(false);

const liveFps = ref(0);
const liveKbps = ref(0);

let frameCounter = 0;
let byteCounter = 0;
let statsTimer: number | undefined;
let ws: WebSocket | null = null;
let wcPlayer: WebCodecsH264Player | null = null;
let msePlayer: MseH264Player | null = null;
let drawingPng = false;

const useMseMode = computed(() => decoderMode.value === "mse");

const drawerSize = computed(() => {
  if (videoWidth.value > 0 && videoHeight.value > 0 && videoWidth.value > videoHeight.value) {
    return "720px";
  }
  return "480px";
});

const statusBadgeText = computed(() => {
  if (streamState.value === "error") return "连接异常";
  if (streamState.value === "stopped") return "已断开";
  if (streamState.value === "fallback") return "screencap 降级模式";
  if (streamState.value === "streaming") {
    return decoderMode.value === "mse" ? "scrcpy H.264 · MSE" : "scrcpy H.264 · WebCodecs";
  }
  return "正在连接…";
});

const statusStampClass = computed(() => {
  if (streamState.value === "error") return "is-crit";
  if (streamState.value === "fallback") return "is-warn";
  if (streamState.value === "streaming") return "is-ok";
  if (streamState.value === "stopped") return "is-offline";
  return "is-neutral";
});

const statusAlert = computed(() => {
  if (streamState.value === "error" || streamState.value === "fallback") {
    return statusMessage.value;
  }
  return "";
});

function destroyDecoders() {
  if (wcPlayer) {
    wcPlayer.destroy();
    wcPlayer = null;
  }
  if (msePlayer) {
    msePlayer.destroy();
    msePlayer = null;
  }
}

function stopStatsTimer() {
  if (statsTimer) {
    clearInterval(statsTimer);
    statsTimer = undefined;
  }
}

function cleanupAll() {
  stopStatsTimer();
  if (ws) {
    try {
      ws.close();
    } catch {
      // ignore
    }
    ws = null;
  }
  destroyDecoders();
  streamState.value = "idle";
  statusMessage.value = "";
  videoWidth.value = 0;
  videoHeight.value = 0;
  liveFps.value = 0;
  liveKbps.value = 0;
  frameCounter = 0;
  byteCounter = 0;
  hasRenderedFrame.value = false;
  connecting.value = false;
}

function initH264Player() {
  destroyDecoders();
  if (WebCodecsH264Player.isSupported() && canvasRef.value) {
    decoderMode.value = "webcodecs";
    wcPlayer = new WebCodecsH264Player({
      canvas: canvasRef.value,
      onResize: (w, h) => {
        videoWidth.value = w;
        videoHeight.value = h;
      },
      onFrame: () => {
        frameCounter += 1;
        hasRenderedFrame.value = true;
        connecting.value = false;
      },
      onError: (err) => {
        // Fallback smoothly to MSE if WebCodecs fails at runtime
        if (MseH264Player.isSupported() && videoRef.value) {
          initMsePlayer();
        } else {
          statusMessage.value = err;
        }
      },
    });
    return;
  }
  initMsePlayer();
}

function initMsePlayer() {
  destroyDecoders();
  if (MseH264Player.isSupported() && videoRef.value) {
    decoderMode.value = "mse";
    msePlayer = new MseH264Player({
      video: videoRef.value,
      fps: maxFps.value,
      onFrame: () => {
        frameCounter += 1;
        hasRenderedFrame.value = true;
        connecting.value = false;
        if (videoRef.value && videoRef.value.videoWidth > 0) {
          videoWidth.value = videoRef.value.videoWidth;
          videoHeight.value = videoRef.value.videoHeight;
        }
      },
      onError: (err) => {
        streamState.value = "error";
        statusMessage.value = err;
      },
    });
  } else {
    streamState.value = "error";
    statusMessage.value = "当前浏览器既不支持 WebCodecs 也不支持 MSE H.264 解码";
  }
}

async function renderFallbackPng(pngBytes: Uint8Array) {
  if (drawingPng || !canvasRef.value) return;
  drawingPng = true;
  try {
    decoderMode.value = "png";
    const safeBytes = new Uint8Array(pngBytes);
    const blob = new Blob([safeBytes], { type: "image/png" });
    const bitmap = await createImageBitmap(blob);
    try {
      const canvas = canvasRef.value;
      if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
        canvas.width = bitmap.width;
        canvas.height = bitmap.height;
        videoWidth.value = bitmap.width;
        videoHeight.value = bitmap.height;
      }
      const ctx = canvas.getContext("2d");
      ctx?.drawImage(bitmap, 0, 0);
      frameCounter += 1;
      hasRenderedFrame.value = true;
      connecting.value = false;
    } finally {
      bitmap.close();
    }
  } catch {
    // ignore malformed png
  } finally {
    drawingPng = false;
  }
}

async function connectStream() {
  if (!props.serial) return;
  cleanupAll();
  await nextTick();

  connecting.value = true;
  streamState.value = "starting";
  statusMessage.value = "正在建立实时投屏连接...";

  initH264Player();

  statsTimer = window.setInterval(() => {
    liveFps.value = frameCounter;
    liveKbps.value = Math.round(byteCounter / 1024);
    frameCounter = 0;
    byteCounter = 0;
  }, 1000);

  const token = localStorage.getItem(TOKEN_KEY) || "";
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const qs = new URLSearchParams({
    token,
    max_size: String(maxSize.value),
    max_fps: String(maxFps.value),
    bit_rate: String(bitRate.value),
  });
  const url = `${proto}://${window.location.host}/ws/devices/${encodeURIComponent(props.serial)}/screen?${qs.toString()}`;

  ws = new WebSocket(url);
  ws.binaryType = "arraybuffer";

  ws.onmessage = (ev) => {
    if (typeof ev.data === "string") {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "screen.status") {
          streamState.value = msg.state || "starting";
          statusMessage.value = msg.message || "";
          if (msg.state === "error" || msg.state === "stopped") {
            connecting.value = false;
          }
        } else if (msg.type === "screen.meta") {
          if (msg.width > 0 && msg.height > 0) {
            videoWidth.value = msg.width;
            videoHeight.value = msg.height;
          }
          if (msg.mode === "screencap") {
            decoderMode.value = "png";
          }
        }
      } catch {
        // ignore invalid json
      }
      return;
    }

    if (ev.data instanceof ArrayBuffer) {
      byteCounter += ev.data.byteLength;
      if (ev.data.byteLength < 9) return;
      const view = new DataView(ev.data);
      const frameType = view.getUint8(0);
      const ptsHigh = view.getUint32(1);
      const ptsLow = view.getUint32(5);
      const ptsUs = ptsHigh * 4294967296 + ptsLow;
      const payload = new Uint8Array(ev.data, 9);

      if (frameType === FRAME_FALLBACK_PNG) {
        renderFallbackPng(payload);
        return;
      }

      if (wcPlayer) {
        if (frameType === FRAME_CONFIG) {
          wcPlayer.feedConfig(payload);
        } else if (frameType === FRAME_KEYFRAME) {
          wcPlayer.feedFrame(true, ptsUs, payload);
        } else if (frameType === FRAME_DELTA) {
          wcPlayer.feedFrame(false, ptsUs, payload);
        }
      } else if (msePlayer) {
        if (frameType === FRAME_CONFIG) {
          msePlayer.feedConfig(payload);
        } else if (frameType === FRAME_KEYFRAME) {
          msePlayer.feedFrame(true, payload);
        } else if (frameType === FRAME_DELTA) {
          msePlayer.feedFrame(false, payload);
        }
      }
    }
  };

  ws.onclose = () => {
    if (props.modelValue && streamState.value !== "error") {
      streamState.value = "stopped";
      connecting.value = false;
    }
  };

  ws.onerror = () => {
    streamState.value = "error";
    statusMessage.value = "WebSocket 投屏连接失败";
    connecting.value = false;
  };
}

function handleOpen() {
  connectStream();
}

function reconnect() {
  connectStream();
}

function applyQualityConfig() {
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    connectStream();
    return;
  }
  initH264Player();
  hasRenderedFrame.value = false;
  connecting.value = true;
  streamState.value = "starting";
  ws.send(
    JSON.stringify({
      type: "screen.config",
      max_size: maxSize.value,
      max_fps: maxFps.value,
      bit_rate: bitRate.value,
    })
  );
}

function captureCurrentFrame() {
  const filename = `screen_${props.serial}_${Date.now()}.png`;
  if (!useMseMode.value && canvasRef.value) {
    canvasRef.value.toBlob((blob) => {
      if (!blob) return;
      downloadBlob(blob, filename);
    }, "image/png");
    return;
  }
  if (useMseMode.value && videoRef.value && videoRef.value.videoWidth > 0) {
    const tmp = document.createElement("canvas");
    tmp.width = videoRef.value.videoWidth;
    tmp.height = videoRef.value.videoHeight;
    const ctx = tmp.getContext("2d");
    ctx?.drawImage(videoRef.value, 0, 0);
    tmp.toBlob((blob) => {
      if (!blob) return;
      downloadBlob(blob, filename);
    }, "image/png");
  }
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  ElMessage.success(`已保存截图 ${filename}`);
}

watch(
  () => props.serial,
  (newVal, oldVal) => {
    if (props.modelValue && newVal && newVal !== oldVal) {
      connectStream();
    }
  }
);

onUnmounted(cleanupAll);
</script>

<style scoped>
.mh-preview-drawer :deep(.el-drawer__body) {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 55px);
  padding: 12px 14px 14px;
}

.mh-preview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding-right: 10px;
}

.mh-preview-heading {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.mh-preview-title {
  font-size: 18.5px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-preview-serial {
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-preview-body {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
  min-height: 0;
}

.mh-preview-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.mh-preview-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.mh-preview-label {
  font-size: 15px;
  color: var(--ink-3);
}

.mh-preview-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.mh-preview-stats {
  display: flex;
  align-items: stretch;
  border: 1px solid var(--rule);
  border-radius: 4px;
  background: var(--surface-tint);
  overflow: hidden;
}

.mh-preview-stat {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-right: 1px solid var(--rule);
  font-size: 14.5px;
  white-space: nowrap;
}

.mh-preview-stat:last-child {
  border-right: none;
}

.mh-preview-stat .k {
  color: var(--ink-3);
}

.mh-preview-stat .v {
  color: var(--ink);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.mh-stream-alert {
  padding: 8px 12px;
  border: 1px solid var(--warn-rule);
  border-radius: 3px;
  background: var(--warn-soft);
  color: var(--warn);
  font-size: 15.5px;
  line-height: 1.5;
}

.mh-stream-alert.is-crit {
  border-color: var(--crit-rule);
  background: var(--crit-soft);
  color: var(--crit);
}

.mh-stage {
  position: relative;
  flex: 1;
  min-height: 320px;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
  overflow: hidden;
  background: var(--trace-bg);
  border: 1px solid var(--trace-border);
  border-radius: 4px;
}

.mh-stage-overlay {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 20px;
  text-align: center;
  color: var(--trace-dim);
  font-size: 16.5px;
  line-height: 1.6;
}

.mh-stage-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid rgba(220, 232, 235, 0.22);
  border-top-color: var(--trace-ok);
  border-radius: 50%;
  animation: mh-stage-spin 900ms linear infinite;
}

@keyframes mh-stage-spin {
  to {
    transform: rotate(360deg);
  }
}

.mh-screen-surface {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 3px;
  border: 1px solid rgba(220, 232, 235, 0.14);
  background: #000;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55);
}
</style>
