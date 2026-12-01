<template>
  <div v-if="task">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ task.name }}</h2>
        <p class="page-subtitle">
          状态：<el-tag :type="statusTagType(task.status)" size="small">{{ task.status }}</el-tag>
          · 压测时长：<span class="mono">{{ formatDuration(task.duration_sec) }}</span>
          · 引擎：<span class="mono">{{ task.engine_type }}</span>
          · 创建人：{{ task.created_by }}
        </p>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="goBack">
          <el-icon><ArrowLeft /></el-icon>
          <span>返回上一级</span>
        </el-button>
        <el-button @click="loadTask">刷新</el-button>
        <el-button v-if="task.status === 'RUNNING'" type="danger" @click="stopWholeTask">停止全部设备</el-button>
        <el-button type="primary" @click="$router.push(`/tasks/${task.id}/report`)">查看测试报告</el-button>
      </div>
    </div>

    <el-alert
      v-if="failedRuns.length > 0"
      type="error"
      show-icon
      :closable="false"
      style="margin-bottom: 16px"
    >
      <template #title>
        <div style="display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap">
          <span>共有 {{ failedRuns.length }} 台设备执行失败：{{ failedRuns[0].device_serial }} · {{ firstErrorLine(failedRuns[0].error_msg) }}</span>
          <el-button size="small" type="danger" plain @click="openAllFailures">查看全部失败原因</el-button>
        </div>
      </template>
    </el-alert>

    <el-card shadow="never">
      <template #header>各设备执行实例 ({{ task.runs.length }})</template>
      <el-table :data="task.runs">
        <el-table-column prop="device_serial" label="设备 Serial" min-width="150">
          <template #default="{ row }"><span class="mono">{{ row.device_serial }}</span></template>
        </el-table-column>
        <el-table-column prop="agent_id" label="所属节点" width="150">
          <template #default="{ row }"><span class="mono">{{ row.agent_id }}</span></template>
        </el-table-column>
        <el-table-column prop="status" label="运行状态" width="125">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_msg" :content="firstErrorLine(row.error_msg)" placement="top">
              <el-tag :type="statusTagType(row.status)" size="small" style="cursor: pointer" @click="openRunFailure(row)">
                {{ row.status }}
              </el-tag>
            </el-tooltip>
            <el-tag v-else :type="statusTagType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="实际时长" width="110">
          <template #default="{ row }">
            <span class="mono">{{ formatDuration(row.duration_sec) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="seed_used" label="Seed" width="120">
          <template #default="{ row }"><span class="mono">{{ row.seed_used }}</span></template>
        </el-table-column>
        <el-table-column label="参数快照" min-width="200">
          <template #default="{ row }">
            <span class="mono" style="font-size: 12px">
              {{ row.effective_config.package_name || "整机" }} ·
              {{
                row.effective_config.stop_mode === "duration"
                  ? `${row.effective_config.duration_sec}s`
                  : `${row.effective_config.event_count}事件`
              }}
              · {{ row.effective_config.throttle_ms }}ms
            </span>
          </template>
        </el-table-column>
        <el-table-column label="Crash / ANR" width="140">
          <template #default="{ row }">
            <el-tag type="danger" size="small" effect="plain">C:{{ row.crash_count }}</el-tag>
            <el-tag type="warning" size="small" effect="plain" style="margin-left: 4px">A:{{ row.anr_count }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="380" fixed="right">
          <template #default="{ row }">
            <el-button link type="success" @click="openScreenPreview(row)">实时画面</el-button>
            <el-button link type="primary" @click="openLiveLog(row)">实时日志</el-button>
            <el-button link type="primary" @click="openPerfDrawer(row)">性能曲线</el-button>
            <el-button link @click="showCommand(row)">命令</el-button>
            <el-button
              v-if="row.status === 'FAILED' || row.error_msg"
              link
              type="danger"
              @click="openRunFailure(row)"
            >
              失败原因
            </el-button>
            <el-button
              v-if="['PENDING', 'DISPATCHING', 'PREPARING', 'RUNNING'].includes(row.status)"
              link
              type="danger"
              @click="stopSingleRun(row.id)"
            >
              停止
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer
      v-model="logDrawer"
      :title="`实时日志流 · ${activeLogSerial}`"
      size="760px"
      @closed="closeLogWs"
    >
      <div style="display: flex; justify-content: space-between; margin-bottom: 10px">
        <el-tag :type="wsConnected ? 'success' : 'info'" size="small">
          {{ wsConnected ? "WebSocket 已订阅 (按需推流)" : "未连接" }}
        </el-tag>
        <el-button size="small" @click="logLines = []">清空屏幕</el-button>
      </div>
      <div ref="logBoxRef" class="log-terminal">
        <div v-for="(line, idx) in logLines" :key="idx">{{ line }}</div>
        <div v-if="logLines.length === 0" style="color: #64748b">等待宿主机 Agent 推送日志...</div>
      </div>
    </el-drawer>

    <el-dialog v-model="cmdDialog" title="设备生效命令预览" width="700px">
      <div class="cmd-preview-box">{{ cmdPreview }}</div>
    </el-dialog>

    <el-drawer
      v-model="perfDrawer"
      :title="`实时性能监控 · ${activePerfSerial}`"
      size="860px"
      @closed="closePerfDrawer"
    >
      <div style="display: flex; justify-content: flex-end; margin-bottom: 10px">
        <el-button size="small" :loading="perfLoading" @click="loadPerfMetrics">刷新曲线</el-button>
      </div>
      <PerfChartsPanel v-if="perfRunEntry" :runs="[perfRunEntry]" :active-run-id="perfRunEntry.run_id" />
    </el-drawer>

    <FailureReasonDialog
      v-model="failureDialogVisible"
      :task-name="task.name"
      :reasons="failureReasons"
    />

    <ScreenPreviewDrawer
      v-model="screenDrawer"
      :serial="screenSerial"
      :device-label="screenSerial"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { http, TOKEN_KEY } from "@/api/http";
import FailureReasonDialog, { type FailureReasonItem } from "@/components/FailureReasonDialog.vue";
import PerfChartsPanel, { type PerfRunEntry } from "@/components/PerfChartsPanel.vue";
import ScreenPreviewDrawer from "@/components/ScreenPreviewDrawer.vue";
import { buildEnginePreviewCommand, formatDuration, statusTagType } from "@/types/monkey";

const route = useRoute();
const router = useRouter();
const taskId = route.params.id as string;

function goBack() {
  if (window.history.state?.back) {
    router.back();
  } else {
    router.push("/tasks");
  }
}
const task = ref<any>(null);
let timer: number | undefined;

const logDrawer = ref(false);
const activeLogSerial = ref("");
const logLines = ref<string[]>([]);
const wsConnected = ref(false);
const logBoxRef = ref<HTMLElement | null>(null);
let logWs: WebSocket | null = null;

const cmdDialog = ref(false);
const cmdPreview = ref("");

const failureDialogVisible = ref(false);
const failureReasons = ref<FailureReasonItem[]>([]);

const screenDrawer = ref(false);
const screenSerial = ref("");

function openScreenPreview(row: any) {
  screenSerial.value = row.device_serial;
  screenDrawer.value = true;
}

const failedRuns = computed(() =>
  (task.value?.runs || []).filter((r: any) => r.status === "FAILED" || (r.error_msg && r.error_msg.trim()))
);

function firstErrorLine(msg?: string | null): string {
  const txt = (msg || "").trim();
  if (!txt) return "执行失败，未上报具体原因";
  return txt.split(/\r?\n/)[0];
}

function toFailureItem(r: any): FailureReasonItem {
  return {
    run_id: r.id,
    device_serial: r.device_serial,
    status: r.status,
    error_msg: (r.error_msg || "").trim() || "执行失败，未上报具体原因",
    has_monkey_log: r.has_monkey_log,
    has_logcat_log: r.has_logcat_log,
  };
}

function openRunFailure(row: any) {
  failureReasons.value = [toFailureItem(row)];
  failureDialogVisible.value = true;
}

function openAllFailures() {
  failureReasons.value = failedRuns.value.map(toFailureItem);
  failureDialogVisible.value = true;
}

const perfDrawer = ref(false);
const activePerfRunId = ref("");
const activePerfSerial = ref("");
const perfLoading = ref(false);
const perfRunEntry = ref<PerfRunEntry | null>(null);
let perfTimer: number | undefined;

async function loadPerfMetrics() {
  if (!activePerfRunId.value) return;
  perfLoading.value = true;
  try {
    const { data } = await http.get(
      `/tasks/${taskId}/runs/${activePerfRunId.value}/metrics`
    );
    perfRunEntry.value = {
      run_id: data.run_id,
      device_serial: data.device_serial,
      perf_summary: data.perf_summary,
      perf_series: data.metrics,
      issue_markers: data.issues,
    };
  } finally {
    perfLoading.value = false;
  }
}

async function openPerfDrawer(row: any) {
  closePerfDrawer();
  activePerfRunId.value = row.id;
  activePerfSerial.value = row.device_serial;
  perfDrawer.value = true;
  await loadPerfMetrics();
  perfTimer = window.setInterval(() => {
    if (perfDrawer.value && task.value?.status === "RUNNING") {
      loadPerfMetrics();
    }
  }, 5000);
}

function closePerfDrawer() {
  if (perfTimer) {
    clearInterval(perfTimer);
    perfTimer = undefined;
  }
}

async function loadTask() {
  const { data } = await http.get(`/tasks/${taskId}`);
  task.value = data;
}

async function stopWholeTask() {
  await http.post(`/tasks/${taskId}/stop`);
  ElMessage.success("已发送整批停止指令");
  await loadTask();
}

async function stopSingleRun(runId: string) {
  await http.post(`/tasks/runs/${runId}/stop`);
  ElMessage.success("已发送单机停止指令");
  await loadTask();
}

function showCommand(row: any) {
  cmdPreview.value = buildEnginePreviewCommand(
    task.value?.engine_type || "adb_monkey",
    { ...row.effective_config, seed: row.seed_used },
    row.device_serial
  );
  cmdDialog.value = true;
}

function openLiveLog(row: any) {
  closeLogWs();
  activeLogSerial.value = row.device_serial;
  logLines.value = [];
  logDrawer.value = true;

  const token = localStorage.getItem(TOKEN_KEY) || "";
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const url = `${proto}://${window.location.host}/ws/runs/${row.id}/logs?token=${encodeURIComponent(token)}`;
  logWs = new WebSocket(url);
  logWs.onopen = () => {
    wsConnected.value = true;
  };
  logWs.onclose = () => {
    wsConnected.value = false;
  };
  logWs.onmessage = async (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "run.log_chunk" && Array.isArray(msg.payload?.lines)) {
        logLines.value.push(...msg.payload.lines);
        if (logLines.value.length > 2000) {
          logLines.value.splice(0, logLines.value.length - 2000);
        }
        await nextTick();
        if (logBoxRef.value) {
          logBoxRef.value.scrollTop = logBoxRef.value.scrollHeight;
        }
      } else if (msg.type === "run.issue") {
        logLines.value.push(`[ISSUE][${msg.payload.issue_type}] ${msg.payload.summary}`);
      } else if (msg.type === "run.status") {
        logLines.value.push(`[STATUS] -> ${msg.payload.status}`);
        loadTask();
      }
    } catch {
      // ignore malformed frame
    }
  };
}

function closeLogWs() {
  if (logWs) {
    logWs.close();
    logWs = null;
  }
  wsConnected.value = false;
}

onMounted(async () => {
  await loadTask();
  timer = window.setInterval(() => {
    if (task.value?.status === "RUNNING") {
      loadTask();
    }
  }, 3000);
});

onUnmounted(() => {
  if (timer) clearInterval(timer);
  closePerfDrawer();
  closeLogWs();
});
</script>

<style scoped>
.log-terminal {
  height: calc(100vh - 160px);
  overflow-y: auto;
  background: #0b1120;
  color: #e2e8f0;
  padding: 12px 14px;
  border-radius: 8px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
