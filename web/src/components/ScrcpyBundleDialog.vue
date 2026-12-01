<template>
  <el-dialog
    :model-value="modelValue"
    title="实时投屏组件 (scrcpy-server)"
    width="560px"
    @update:model-value="$emit('update:modelValue', $event)"
    @open="loadStatus"
  >
    <el-alert
      :type="status.ready ? 'success' : 'warning'"
      :closable="false"
      show-icon
      style="margin-bottom: 14px"
    >
      <template #title>
        <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <strong>{{ status.ready ? "scrcpy-server 已就绪" : "尚未配置 scrcpy-server（将降级为截图预览）" }}</strong>
          <el-tag v-if="status.version" size="small" type="info">v{{ status.version }}</el-tag>
        </div>
      </template>
      <div style="font-size: 12.5px; color: #475569; margin-top: 4px">
        当浏览器打开「实时画面」时，平台才按需通知宿主机 Agent 拉起设备端 <span class="mono">scrcpy-server</span>
        进行 H.264 实时串流，关闭窗口立即释放设备编码器与网络带宽。
      </div>
    </el-alert>

    <el-descriptions :column="1" border size="small" style="margin-bottom: 14px">
      <el-descriptions-item label="当前来源">
        {{
          status.source === "uploaded"
            ? "云端已托管 (Agent 自动缓存分发)"
            : status.local_fallback_available
            ? "本地内置目录 (agent/assets/scrcpy)"
            : "未配置"
        }}
      </el-descriptions-item>
      <el-descriptions-item label="版本号">
        <span class="mono">{{ status.version || "-" }}</span>
      </el-descriptions-item>
      <el-descriptions-item label="MD5">
        <span class="mono">{{ status.md5 || "-" }}</span>
      </el-descriptions-item>
      <el-descriptions-item label="文件大小">
        <span class="mono">{{ status.size_bytes ? `${(status.size_bytes / 1024).toFixed(1)} KB` : "-" }}</span>
      </el-descriptions-item>
    </el-descriptions>

    <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
      <el-input
        v-model="manualVersion"
        size="small"
        placeholder="可选：显式版本号（如 3.1 或 5.0.1）"
        style="width: 240px"
        clearable
      />
      <el-upload
        :show-file-list="false"
        :http-request="handleUpload"
      >
        <el-button size="small" type="primary" :loading="uploading">
          {{ status.source === "uploaded" ? "更新 scrcpy-server" : "上传 scrcpy-server" }}
        </el-button>
      </el-upload>
      <el-button
        v-if="status.source === 'uploaded'"
        size="small"
        type="danger"
        plain
        @click="handleDelete"
      >
        移除托管文件
      </el-button>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";

defineProps<{
  modelValue: boolean;
}>();

defineEmits<{
  (e: "update:modelValue", value: boolean): void;
}>();

const uploading = ref(false);
const manualVersion = ref("");

const status = reactive<{
  ready: boolean;
  source: string;
  version: string | null;
  md5: string | null;
  size_bytes: number;
  local_fallback_available: boolean;
}>({
  ready: false,
  source: "none",
  version: null,
  md5: null,
  size_bytes: 0,
  local_fallback_available: false,
});

async function loadStatus() {
  const { data } = await http.get("/engines/scrcpy/status");
  Object.assign(status, data);
}

async function handleUpload(options: any) {
  uploading.value = true;
  try {
    const fd = new FormData();
    fd.append("file", options.file);
    if (manualVersion.value.trim()) {
      fd.append("version", manualVersion.value.trim());
    }
    const { data } = await http.post("/engines/scrcpy/upload", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    Object.assign(status, data);
    ElMessage.success(`scrcpy-server (v${data.version}) 已上传并校验通过`);
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "scrcpy-server 上传失败");
  } finally {
    uploading.value = false;
  }
}

async function handleDelete() {
  const { data } = await http.delete("/engines/scrcpy");
  Object.assign(status, data);
  ElMessage.info("已移除云端托管的 scrcpy-server");
}
</script>
