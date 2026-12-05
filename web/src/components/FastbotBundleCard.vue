<template>
  <div class="mh-bundle" :class="status.ready ? 'is-ok' : 'is-warn'">
    <div class="mh-bundle-head">
      <div class="mh-bundle-title">
        <strong>Fastbot_Android 运行依赖包</strong>
        <span class="mh-stamp" :class="status.ready ? 'is-ok' : 'is-crit'">
          {{
            status.source === "uploaded"
              ? "云端已托管 · Agent 自动分发"
              : status.local_fallback_available
              ? "本地 Agent 目录已就绪"
              : "尚未上传依赖包"
          }}
        </span>
        <span v-if="status.md5" class="mono mh-bundle-meta">MD5: {{ status.md5.slice(0, 12) }}</span>
        <span v-if="status.abis && status.abis.length > 0" class="mono mh-bundle-meta">
          ABI: {{ status.abis.join(", ") }}
        </span>
      </div>
      <div class="mh-bundle-actions">
        <el-upload :show-file-list="false" accept=".zip" :http-request="handleUpload">
          <button type="button" class="mh-btn is-sm" :disabled="uploading">
            {{ uploading ? "上传中…" : status.source === "uploaded" ? "更新 Fastbot .zip" : "上传 Fastbot .zip" }}
          </button>
        </el-upload>
        <button
          v-if="status.source === 'uploaded'"
          type="button"
          class="mh-btn is-sm is-danger"
          @click="handleDelete"
        >
          移除
        </button>
      </div>
    </div>
    <div class="mh-bundle-desc">
      需打包 <code>monkeyq.jar</code>、<code>framework.jar</code>、<code>fastbot-thirdpart.jar</code>
      及对应架构的 <code>libs/&lt;abi&gt;/*.so</code>（例如 <code>arm64-v8a</code>）。上传后所有宿主机
      Agent 将按 MD5 自动下载缓存并推送到手机，无需手工执行 <code>adb push</code>。
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";

const uploading = ref(false);
const status = reactive<{
  ready: boolean;
  source: string;
  md5: string | null;
  abis: string[];
  local_fallback_available: boolean;
}>({
  ready: false,
  source: "none",
  md5: null,
  abis: [],
  local_fallback_available: false,
});

async function loadStatus() {
  const { data } = await http.get("/engines/fastbot/status");
  Object.assign(status, data);
}

async function handleUpload(options: any) {
  uploading.value = true;
  try {
    const fd = new FormData();
    fd.append("file", options.file);
    const { data } = await http.post("/engines/fastbot/upload", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    Object.assign(status, data);
    ElMessage.success("Fastbot 依赖包已上传并校验通过");
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "Fastbot 依赖包上传失败");
  } finally {
    uploading.value = false;
  }
}

async function handleDelete() {
  const { data } = await http.delete("/engines/fastbot");
  Object.assign(status, data);
  ElMessage.info("已移除云端托管的 Fastbot 依赖包");
}

onMounted(loadStatus);
</script>

<style scoped>
.mh-bundle {
  border: 1px solid var(--rule);
  border-radius: 4px;
  background: var(--surface-tint);
  padding: 10px 12px;
}

.mh-bundle.is-warn {
  border-color: var(--warn-rule);
  background: var(--warn-soft);
}

.mh-bundle.is-ok {
  border-color: var(--ok-rule);
  background: var(--ok-soft);
}

.mh-bundle-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.mh-bundle-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 17px;
  color: var(--ink);
}

.mh-bundle-title strong {
  font-weight: 700;
}

.mh-bundle-meta {
  font-size: 14.5px;
  color: var(--ink-3);
}

.mh-bundle-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.mh-bundle-desc {
  margin-top: 8px;
  font-size: 15.5px;
  line-height: 1.65;
  color: var(--ink-2);
}

.mh-bundle-desc code {
  padding: 2px 5px;
  border: 1px solid var(--rule);
  border-radius: 3px;
  background: var(--surface);
  color: var(--ink);
  font-size: 14.5px;
}
</style>
