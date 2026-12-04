<template>
  <el-dialog
    v-model="visible"
    :title="taskName ? `执行失败原因 · ${taskName}` : '执行失败原因详情'"
    width="760px"
    top="5vh"
  >
    <div v-if="reasons.length > 0" class="mh-reason-list">
      <div v-for="item in reasons" :key="item.run_id || item.device_serial" class="mh-reason-card">
        <div class="mh-reason-head">
          <div class="mh-reason-id">
            <span class="mono mh-reason-serial">{{ item.device_serial }}</span>
            <StatusStamp :status="item.status" />
          </div>
          <div class="mh-reason-actions">
            <a
              v-if="item.has_monkey_log && item.run_id"
              :href="`/api/files/runs/${item.run_id}/logs/monkey?token=${encodeURIComponent(token)}`"
              target="_blank"
              class="mh-log-link"
            >
              Monkey日志
            </a>
            <a
              v-if="item.has_logcat_log && item.run_id"
              :href="`/api/files/runs/${item.run_id}/logs/logcat?token=${encodeURIComponent(token)}`"
              target="_blank"
              class="mh-log-link"
            >
              Logcat日志
            </a>
            <button type="button" class="mh-btn is-sm" @click="copyText(item.error_msg)">
              复制原因
            </button>
          </div>
        </div>
        <pre class="mh-trace mh-reason-box">{{ item.error_msg || "执行失败，未上报具体原因" }}</pre>
      </div>
    </div>
    <div v-else class="mh-empty">
      <div><strong>暂无可展示的失败原因</strong></div>
      <div>可能为历史任务，或节点在执行中断开导致未上报错误摘要。</div>
    </div>
    <template #footer>
      <button type="button" class="mh-btn is-primary" @click="visible = false">关闭</button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from "element-plus";
import { TOKEN_KEY } from "@/api/http";
import StatusStamp from "@/components/StatusStamp.vue";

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

function readToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

const token = readToken();

async function copyText(text: string) {
  const value = text || "";
  let copied = false;
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(value);
      copied = true;
    } catch {
      copied = false;
    }
  }
  if (!copied) {
    const textarea = document.createElement("textarea");
    textarea.value = value;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.top = "-9999px";
    textarea.style.left = "-9999px";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    textarea.setSelectionRange(0, value.length);
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    } finally {
      document.body.removeChild(textarea);
    }
  }
  if (copied) {
    ElMessage.success("已复制到剪贴板");
  } else {
    ElMessage.error("复制失败，请手动选中复制");
  }
}
</script>

<style scoped>
.mh-reason-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 64vh;
  overflow-y: auto;
}

.mh-reason-card {
  border: 1px solid var(--crit-rule);
  background: var(--crit-soft);
  border-radius: 4px;
  padding: 10px 12px;
}

.mh-reason-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}

.mh-reason-id {
  display: flex;
  align-items: center;
  gap: 8px;
}

.mh-reason-serial {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--crit);
}

.mh-reason-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.mh-log-link {
  font-size: 10.5px;
  font-weight: 600;
  color: var(--crit);
  text-decoration: none;
}

.mh-log-link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.mh-reason-box {
  margin: 0;
  max-height: 260px;
  overflow: auto;
  color: var(--trace-err);
  font-size: 10px;
}
</style>
