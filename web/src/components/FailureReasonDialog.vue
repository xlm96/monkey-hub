<template>
  <el-dialog
    v-model="visible"
    :title="taskName ? `执行失败原因 · ${taskName}` : '执行失败原因详情'"
    width="760px"
  >
    <div v-if="reasons.length > 0" class="reason-list">
      <div v-for="item in reasons" :key="item.run_id || item.device_serial" class="reason-card">
        <div class="reason-head">
          <div style="display: flex; align-items: center; gap: 8px">
            <span class="mono" style="font-weight: 600">{{ item.device_serial }}</span>
            <el-tag :type="statusTagType(item.status)" size="small">{{ item.status }}</el-tag>
          </div>
          <div style="display: flex; align-items: center; gap: 10px">
            <a
              v-if="item.has_monkey_log && item.run_id"
              :href="`/api/files/runs/${item.run_id}/logs/monkey?token=${encodeURIComponent(token)}`"
              target="_blank"
              style="font-size: 12.5px"
            >
              Monkey日志
            </a>
            <a
              v-if="item.has_logcat_log && item.run_id"
              :href="`/api/files/runs/${item.run_id}/logs/logcat?token=${encodeURIComponent(token)}`"
              target="_blank"
              style="font-size: 12.5px"
            >
              Logcat日志
            </a>
            <el-button size="small" plain @click="copyText(item.error_msg)">复制原因</el-button>
          </div>
        </div>
        <pre class="reason-box">{{ item.error_msg || "执行失败，未上报具体原因" }}</pre>
      </div>
    </div>
    <el-empty v-else description="暂无详细的失败原因记录（可能为历史任务或节点异常中断）" :image-size="70" />
    <template #footer>
      <el-button type="primary" @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from "element-plus";
import { TOKEN_KEY } from "@/api/http";
import { statusTagType } from "@/types/monkey";

export interface FailureReasonItem {
  run_id?: string;
  device_serial: string;
  status: string;
  error_msg: string;
  has_monkey_log?: boolean;
  has_logcat_log?: boolean;
}

const visible = defineModel<boolean>({ required: true });

withDefaults(
  defineProps<{
    taskName?: string;
    reasons: FailureReasonItem[];
  }>(),
  {
    taskName: "",
    reasons: () => [],
  }
);

const token = localStorage.getItem(TOKEN_KEY) || "";

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text || "");
    ElMessage.success("已复制到剪贴板");
  } catch {
    ElMessage.error("复制失败");
  }
}
</script>

<style scoped>
.reason-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 62vh;
  overflow-y: auto;
}
.reason-card {
  border: 1px solid #fecaca;
  background: #fef2f2;
  border-radius: 8px;
  padding: 12px 14px;
}
.reason-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}
.reason-box {
  margin: 0;
  background: #0f172a;
  color: #fecaca;
  padding: 10px 12px;
  border-radius: 6px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 260px;
  overflow-y: auto;
}
</style>
