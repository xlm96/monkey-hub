<template>
  <el-alert
    :type="status.ready ? 'success' : 'warning'"
    :closable="false"
    show-icon
    style="margin-bottom: 14px"
  >
    <template #title>
      <div class="fb-header">
        <div>
          <strong>Fastbot_Android 运行依赖包</strong>
          <el-tag
            :type="status.ready ? 'success' : 'danger'"
            size="small"
            style="margin-left: 8px"
          >
            {{
              status.source === "uploaded"
                ? "云端已托管 (Agent 自动缓存分发)"
                : status.local_fallback_available
                ? "本地 Agent 目录已就绪"
                : "尚未上传依赖包"
            }}
          </el-tag>
          <span v-if="status.md5" class="mono" style="margin-left: 10px; font-size: 12px">
            MD5: {{ status.md5.slice(0, 12) }}
          </span>
          <span v-if="status.abis && status.abis.length > 0" style="margin-left: 10px; font-size: 12px">
            ABI: {{ status.abis.join(", ") }}
          </span>
        </div>
        <div style="display: flex; gap: 8px; align-items: center">
          <el-upload
            :show-file-list="false"
            accept=".zip"
            :http-request="handleUpload"
          >
            <el-button size="small" type="primary" :loading="uploading">
              {{ status.source === "uploaded" ? "更新 Fastbot .zip" : "上传 Fastbot .zip" }}
            </el-button>
          </el-upload>
          <el-button
            v-if="status.source === 'uploaded'"
            size="small"
            plain
            type="danger"
            @click="handleDelete"
          >
            移除
          </el-button>
        </div>
      </div>
    </template>
    <div style="font-size: 12.5px; color: #475569; margin-top: 4px">
      需打包 <span class="mono">monkeyq.jar</span>、<span class="mono">framework.jar</span>、
      <span class="mono">fastbot-thirdpart.jar</span> 及对应架构的
      <span class="mono">libs/&lt;abi&gt;/*.so</span>（例如 <span class="mono">arm64-v8a</span>）。
      上传后所有宿主机 Agent 将按 MD5 自动下载缓存并推送到手机，无需手工执行 <span class="mono">adb push</span>。
    </div>
  </el-alert>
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
.fb-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
</style>
