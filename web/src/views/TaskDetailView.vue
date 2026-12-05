<template>
  <div v-if="task" class="mh-detail">
    <div class="mh-detail-head">
      <div class="mh-head-left">
        <button
          type="button"
          class="mh-btn mh-back-btn"
          title="返回上一级"
          aria-label="返回上一级"
          @click="goBack"
        >
          <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true">
            <path d="M9.8 3.2L5 8L9.8 12.8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
        <div class="mh-detail-heading">
          <h2 class="mh-detail-title">{{ task.name }}</h2>
          <div class="mh-detail-meta">
            <StatusStamp :status="task.status" size="lg" />
            <span class="mh-detail-meta-item">
              压测时长 <span class="mono">{{ formatDuration(task.duration_sec) }}</span>
            </span>
            <span class="mh-detail-meta-item">
              引擎 <span class="mono">{{ task.engine_type }}</span>
            </span>
            <span class="mh-detail-meta-item">创建人 {{ task.created_by }}</span>
            <span class="mh-detail-meta-item mono">{{ shortId(task.id) }}</span>
          </div>
        </div>
      </div>
      <div class="mh-page-actions">
        <button type="button" class="mh-btn" :disabled="refreshing" @click="refreshAll">
          {{ refreshing ? "刷新中…" : "刷新" }}
        </button>
        <button
          v-if="task.status === 'RUNNING'"
          type="button"
          class="mh-btn is-danger"
          @click="stopWholeTask"
        >
          停止全部设备
        </button>
        <button type="button" class="mh-btn is-primary" @click="$router.push(`/tasks/${task.id}/report`)">
          查看测试报告
        </button>
      </div>
    </div>

    <div v-if="failedRuns.length > 0" class="mh-banner mh-detail-banner">
      <span>
        共有 <strong class="mono">{{ failedRuns.length }}</strong> 台设备执行失败：{{ failedRuns[0].device_serial }} ·
        {{ firstErrorLine(failedRuns[0].error_msg) }}
      </span>
      <button type="button" class="mh-btn is-sm is-danger" @click="openAllFailures">
        查看全部失败原因
      </button>
    </div>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span>各设备执行实例 · DEVICE RUNS ({{ task.runs.length }})</span>
        <span class="mh-head-meta mono">
          {{ runningRuns }} RUNNING · {{ failedRuns.length }} FAILED
        </span>
      </div>

      <el-table :data="task.runs">
        <el-table-column label="设备 Serial / 节点" min-width="168">
          <template #default="{ row }">
            <div class="mono">{{ row.device_serial }}</div>
            <div class="mono mh-cell-sub">{{ row.agent_id }}</div>
          </template>
        </el-table-column>
        <el-table-column label="运行状态" width="110">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_msg" :content="firstErrorLine(row.error_msg)" placement="top">
              <span class="mh-stamp-wrap" @click="openRunFailure(row)">
                <StatusStamp :status="row.status" />
              </span>
            </el-tooltip>
            <StatusStamp v-else :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column label="实际时长" width="100">
          <template #default="{ row }">
            <span class="mono mh-dur">{{ formatDuration(row.duration_sec) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="Seed" width="100">
          <template #default="{ row }"><span class="mono mh-cell-sub">{{ row.seed_used ?? "—" }}</span></template>
        </el-table-column>
        <el-table-column label="参数快照" min-width="210">
          <template #default="{ row }">
            <span class="mono mh-snapshot" :title="`${row.effective_config.package_name || '整机'} · throttle ${row.effective_config.throttle_ms}ms`">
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
        <el-table-column label="Crash / ANR" width="118">
          <template #default="{ row }">
            <span class="mh-chip-list">
              <span class="mh-stamp is-crit">C {{ row.crash_count }}</span>
              <span class="mh-stamp is-warn">A {{ row.anr_count }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="310" fixed="right">
          <template #default="{ row }">
            <span class="mh-row-actions">
              <button type="button" class="mh-btn is-sm is-ghost" @click="openScreenPreview(row)">实时画面</button>
              <button type="button" class="mh-btn is-sm is-ghost" @click="openLiveLog(row)">实时日志</button>
              <button type="button" class="mh-btn is-sm is-ghost" @click="openPerfDrawer(row)">性能曲线</button>
              <button type="button" class="mh-btn is-sm is-ghost" @click="showCommand(row)">命令</button>
              <button
                v-if="row.status === 'FAILED' || row.error_msg"
                type="button"
                class="mh-btn is-sm is-ghost mh-danger-text"
                @click="openRunFailure(row)"
              >
                失败原因
              </button>
              <button
                v-if="['PENDING', 'DISPATCHING', 'PREPARING', 'RUNNING'].includes(row.status)"
                type="button"
                class="mh-btn is-sm is-ghost mh-danger-text"
                @click="stopSingleRun(row.id)"
              >
                停止
              </button>
            </span>
          </template>
        </el-table-column>
      </el-table>
    </section>

    <el-drawer
      v-model="logDrawer"
      :title="`实时日志流 · ${activeLogSerial}`"
      size="780px"
      class="mh-log-drawer"
      @closed="closeLogWs"
    >
      <div class="mh-log-toolbar">
        <span class="mh-stamp" :class="wsConnected ? 'is-ok' : 'is-offline'">
          <span class="mh-dot is-sm" :class="wsConnected ? 'is-ok pulse' : 'is-offline'" />
          {{ wsConnected ? "WebSocket 已订阅 (按需推流)" : "未连接" }}
        </span>
        <button type="button" class="mh-btn is-sm" @click="logLines = []">清空屏幕</button>
      </div>
      <div ref="logBoxRef" class="mh-log-terminal">
        <div v-for="(line, idx) in logLines" :key="idx">{{ line }}</div>
        <div v-if="logLines.length === 0" class="mh-log-waiting">
          等待宿主机 Agent 推送日志…
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="cmdDialog" title="设备生效命令预览" width="720px">
      <div class="cmd-preview-box">{{ cmdPreview }}</div>
    </el-dialog>

    <el-drawer
      v-model="perfDrawer"
      :title="`实时性能监控 · ${activePerfSerial}`"
      size="880px"
      @closed="closePerfDrawer"
    >
      <div class="mh-perf-toolbar">
        <button type="button" class="mh-btn is-sm" :disabled="perfLoading" @click="loadPerfMetrics">
          {{ perfLoading ? "加载中…" : "刷新曲线" }}
        </button>
      </div>
      <PerfChartsPanel v-if="perfRunEntry" :runs="[perfRunEntry]" :active-run-id="perfRunEntry.run_id" />
    </el-drawer>

    <FailureReasonDialog
      v-model="failureDialogVisible"
      :task-name="task.name"
      :reasons="failureReasons"
    />

    <ScreenPreviewDrawer v-model="screenDrawer" :serial="screenSerial" :device-label="screenSerial" />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { http, TOKEN_KEY } from "@/api/http";
import StatusStamp from "@/components/StatusStamp.vue";
import FailureReasonDialog, {
  type FailureReasonItem,
} from "@/components/FailureReasonDialog.vue";
import PerfChartsPanel, {
  type PerfRunEntry,
} from "@/components/PerfChartsPanel.vue";
import ScreenPreviewDrawer from "@/components/ScreenPreviewDrawer.vue";
import { useTaskAlertsStore } from "@/stores/taskAlerts";
import { buildEnginePreviewCommand, formatDuration } from "@/types/monkey";

const route = useRoute();
const router = useRouter();
const taskAlerts = useTaskAlertsStore();
const taskId = route.params.id as string;

const task = ref<any>(null);
const refreshing = ref(false);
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

const runningRuns = computed(
  () => (task.value?.runs || []).filter((r: any) => r.status === "RUNNING").length
);

const failedRuns = computed(() =>
  (task.value?.runs || []).filter(
    (r: any) => r.status === "FAILED" || (r.error_msg && r.error_msg.trim())
  )
);

function shortId(id: string) {
  return (id || "").slice(0, 8);
}

function goBack() {
  if (window.history.state?.back) {
    router.back();
  } else {
    router.push("/tasks");
  }
}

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

function openScreenPreview(row: any) {
  screenSerial.value = row.device_serial;
  screenDrawer.value = true;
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
    const { data } = await http.get(`/tasks/${taskId}/runs/${activePerfRunId.value}/metrics`);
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

let disposed = false;
let perfSeq = 0;

async function openPerfDrawer(row: any) {
  closePerfDrawer();
  const mySeq = perfSeq;
  activePerfRunId.value = row.id;
  activePerfSerial.value = row.device_serial;
  perfDrawer.value = true;
  await loadPerfMetrics();
  if (disposed || mySeq !== perfSeq || !perfDrawer.value) return;
  perfTimer = window.setInterval(() => {
    if (perfDrawer.value && task.value?.status === "RUNNING") {
      loadPerfMetrics();
    }
  }, 5000);
}

function closePerfDrawer() {
  perfSeq += 1;
  if (perfTimer) {
    clearInterval(perfTimer);
    perfTimer = undefined;
  }
}

async function loadTask() {
  const { data } = await http.get(`/tasks/${taskId}`);
  task.value = data;
  taskAlerts.markTaskSeenFromTask(data);
}

async function refreshAll() {
  refreshing.value = true;
  try {
    await loadTask();
  } finally {
    refreshing.value = false;
  }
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
  const ws = new WebSocket(url);
  logWs = ws;
  ws.onopen = () => {
    if (disposed || logWs !== ws) return;
    wsConnected.value = true;
  };
  ws.onclose = () => {
    if (logWs !== ws) return;
    wsConnected.value = false;
  };
  ws.onmessage = async (ev) => {
    if (disposed || logWs !== ws) return;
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

function applyRouteIntent() {
  const runId = typeof route.query.run === "string" ? route.query.run : "";
  const panel = typeof route.query.panel === "string" ? route.query.panel : "";
  if (!runId || !task.value?.runs?.length) return;
  const run =
    task.value.runs.find((r: any) => r.id === runId) ||
    task.value.runs.find((r: any) => r.device_serial === runId);
  if (!run) return;
  if (panel === "logs") {
    openLiveLog(run);
  }
}

onMounted(async () => {
  await loadTask();
  if (disposed) return;
  applyRouteIntent();
  timer = window.setInterval(() => {
    if (task.value?.status === "RUNNING") {
      loadTask();
    }
  }, 3000);
});

onUnmounted(() => {
  disposed = true;
  if (timer) clearInterval(timer);
  closePerfDrawer();
  closeLogWs();
});
</script>

<style scoped>
.mh-detail {
  min-width: 0;
}

.mh-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.mh-detail-heading {
  min-width: 0;
}

.mh-detail-title {
  margin: 0;
  font-size: 27px;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.25;
  color: var(--ink);
}

.mh-detail-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 8px;
  font-size: 15.5px;
  color: var(--ink-3);
}

.mh-detail-meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.mh-detail-meta-item .mono {
  color: var(--ink-2);
}

.mh-detail-banner {
  margin-bottom: 12px;
}

.mh-cell-sub {
  font-size: 15.5px;
  color: var(--ink-3);
}

.mh-dur {
  font-size: 15.5px;
  color: var(--ink-2);
}

.mh-snapshot {
  font-size: 15px;
  color: var(--ink-2);
}

.mh-chip-list {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.mh-stamp-wrap {
  cursor: pointer;
}

.mh-row-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex-wrap: wrap;
}

.mh-danger-text {
  color: var(--crit) !important;
}

/* Live log drawer */
.mh-log-drawer :deep(.el-drawer__body) {
  display: flex;
  flex-direction: column;
  padding: 12px 16px 16px;
}

.mh-log-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 9px;
}

.mh-log-terminal {
  flex: 1;
  min-height: 0;
  height: calc(100vh - 170px);
  overflow-y: auto;
  background: var(--trace-bg);
  color: var(--trace-fg);
  border: 1px solid var(--trace-border);
  border-radius: 4px;
  padding: 12px 14px;
  font-family: var(--font-mono);
  font-size: 15.5px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  font-variant-numeric: tabular-nums;
}

.mh-log-waiting {
  color: var(--trace-dim);
}

.mh-perf-toolbar {
  display: flex;
  justify-content: flex-end;
  margin-bottom: 10px;
}
</style>
