<template>
  <el-drawer
    :model-value="modelValue"
    :size="drawerSize"
    destroy-on-close
    @update:model-value="$emit('update:modelValue', $event)"
    @open="handleOpen"
    @closed="cleanupAll"
  >
    <template #header>
      <div class="preview-header">
        <div>
          <span class="preview-title">设备实时画面 · {{ deviceLabel || serial }}</span>
          <span class="mono preview-serial">{{ serial }}</span>
        </div>
        <el-tag :type="statusTagType" size="small" effect="dark">
          {{ statusBadgeText }}
        </el-tag>
      </div>
    </template>

    <div class="preview-body">
      <div class="toolbar-row">
        <div class="quality-controls">
          <span class="ctrl-label">分辨率</span>
          <el-select v-model="maxSize" size="small" style="width: 88px" @change="applyQualityConfig">
            <el-option :value="480" label="480p" />
            <el-option :value="720" label="720p" />
            <el-option :value="1080" label="1080p" />
          </el-select>

          <span class="ctrl-label">帧率</span>
          <el-select v-model="maxFps" size="small" style="width: 82px" @change="applyQualityConfig">
            <el-option :value="10" label="10 fps" />
            <el-option :value="15" label="15 fps" />
            <el-option :value="30" label="30 fps" />
          </el-select>

          <span class="ctrl-label">码率</span>
          <el-select v-model="bitRate" size="small" style="width: 82px" @change="applyQualityConfig">
            <el-option :value="1000000" label="1 Mbps" />
            <el-option :value="2000000" label="2 Mbps" />
            <el-option :value="4000000" label="4 Mbps" />
          </el-select>
        </div>

        <div class="action-buttons">
          <el-button size="small" plain :disabled="!hasRenderedFrame" @click="captureCurrentFrame">
            截取画面
          </el-button>
          <el-button size="small" type="primary" plain @click="reconnect">重连</el-button>
        </div>
      </div>

      <div class="stats-bar mono">
        <span>尺寸: {{ videoWidth > 0 ? `${videoWidth}×${videoHeight}` : "-" }}</span>
        <span>实时 FPS: {{ liveFps }}</span>
        <span>码流: {{ liveKbps }} KB/s</span>
      </div>

      <el-alert
        v-if="statusAlert"
        :type="streamState === 'error' ? 'error' : 'warning'"
        :title="statusAlert"
        :closable="false"
        show-icon
        style="margin-bottom: 10px"
      />

      <div class="stage-container">
        <div v-if="connecting && !hasRenderedFrame" class="stage-overlay">
          <div class="spinner-text">{{ statusMessage || "正在建立 scrcpy 实时投屏通道..." }}</div>
        </div>
        <canvas
          v-show="!useMseMode"
          ref="canvasRef"
          class="screen-surface"
        />
        <video
          v-show="useMseMode"
          ref="videoRef"
          class="screen-surface"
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
  return "正在连接...";
});

const statusTagType = computed(() => {
  if (streamState.value === "error") return "danger";
  if (streamState.value === "fallback") return "warning";
  if (streamState.value === "streaming") return "success";
  return "info";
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
.preview-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
  padding-right: 12px;
  gap: 8px;
}
.preview-title {
  font-weight: 600;
  font-size: 15px;
  margin-right: 8px;
}
.preview-serial {
  font-size: 12px;
  color: var(--text-muted);
}
.preview-body {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 108px);
}
.toolbar-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}
.quality-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.ctrl-label {
  font-size: 12px;
  color: var(--text-muted);
}
.action-buttons {
  display: flex;
  gap: 6px;
}
.stats-bar {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: #475569;
  margin-bottom: 10px;
}
.stage-container {
  position: relative;
  flex: 1;
  min-height: 360px;
  background: #0b1120;
  border-radius: 12px;
  border: 1px solid #1e293b;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  padding: 12px;
}
.stage-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #94a3b8;
  font-size: 13px;
  z-index: 2;
  padding: 20px;
  text-align: center;
}
.screen-surface {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: 8px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55);
  background: #000;
}
</style>
