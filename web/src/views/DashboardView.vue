<template>
  <div class="mh-dashboard">
    <PageIntro
      description="宿主—真机拓扑调度带联动右侧即时排障面板；点击任意节点或任务行，直接查看关联任务、性能采样与 Crash/ANR 现场。"
    >
      <span class="mh-sync mono" :title="lastSync ? `最近同步 ${lastSync}` : '尚未同步'">
        SYNC {{ lastSync || "—" }}
      </span>
      <button type="button" class="mh-btn is-sm" :disabled="loading" @click="loadCore">
        <svg viewBox="0 0 12 12" width="11" height="11" fill="none" aria-hidden="true">
          <path d="M9.7 4.3A4 4 0 1 0 10 7.2" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          <path d="M10.2 2.2V4.6H7.8" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        <span>{{ loading ? "同步中…" : "刷新" }}</span>
      </button>
    </PageIntro>

    <div v-if="loadError" class="mh-banner mh-load-error">
      <span>无法读取中心服务数据：{{ loadError }}</span>
      <button type="button" class="mh-btn is-sm" @click="loadCore">重试</button>
    </div>

    <section class="mh-console" aria-label="集群调度控制台">
      <!-- 1. Unboxed 4-column telemetry strip -->
      <div class="mh-telemetry">
        <div class="mh-metric-cell">
          <div class="mh-metric-k">
            <span>宿主机在线</span>
            <span class="mono" :class="offlineAgents > 0 ? 'is-crit' : 'is-ok'">
              {{ offlineAgents > 0 ? `${offlineAgents} 离线` : "全部在线" }}
            </span>
          </div>
          <div class="mh-metric-v">
            <NumberFlow :value="summary.agents.online" />
            <span class="mh-metric-unit">/ {{ summary.agents.total }} 节点正常</span>
          </div>
        </div>

        <div class="mh-metric-cell">
          <div class="mh-metric-k">
            <span>USB 真机</span>
            <span class="mono is-dispatch">{{ summary.devices.busy }} 压测中</span>
          </div>
          <div class="mh-metric-v">
            <NumberFlow :value="summary.devices.idle" />
            <span class="mh-metric-unit">可用 · 共 {{ summary.devices.total }} 台</span>
          </div>
        </div>

        <div class="mh-metric-cell">
          <div class="mh-metric-k">
            <span>运行任务</span>
            <span class="mono">双引擎</span>
          </div>
          <div class="mh-metric-v">
            <NumberFlow :value="summary.tasks.running" />
            <span class="mh-metric-unit">进行中 / {{ summary.tasks.total }}</span>
          </div>
        </div>

        <div class="mh-metric-cell">
          <div class="mh-metric-k">
            <span>累计异常</span>
            <span class="mono" :class="recentIssueTaskCount > 0 ? 'is-crit' : ''">
              {{ recentIssueTaskCount }} 批次异常
            </span>
          </div>
          <div class="mh-metric-v" :class="{ 'is-crit': summary.issues.total > 0 }">
            <NumberFlow :value="summary.issues.total" />
            <span class="mh-metric-unit">条事件</span>
          </div>
          <div v-if="onsetTasks.length" class="mh-onset-track" aria-label="最近批次异常分布">
            <button
              v-for="seg in onsetSegments"
              :key="seg.id"
              type="button"
              class="mh-onset-seg"
              :class="`is-${seg.variant}`"
              :title="seg.title"
              :aria-label="seg.title"
              @click="selectTask(seg.task)"
            />
          </div>
          <div v-else class="mh-onset-empty mono">暂无批次</div>
        </div>
      </div>

      <!-- 2. Signature move: Host-to-Device Transit Dispatch Line -->
      <section class="mh-dispatch-band" aria-label="宿主真机拓扑调度带">
        <div class="mh-band-head">
          <div class="mh-band-title">
            <span>宿主—真机拓扑调度带</span>
            <span class="mh-band-hint">点击节点联动排障 · 顶部图标切换日间/夜间</span>
          </div>
          <div class="mh-legend" aria-hidden="true">
            <span class="mh-leg-item"><span class="mh-dot is-sm is-dispatch pulse" />压测</span>
            <span class="mh-leg-item"><span class="mh-dot is-sm is-ok" />空闲</span>
            <span class="mh-leg-item"><span class="mh-dot is-sm is-crit" />异常</span>
            <span class="mh-leg-item"><span class="mh-dot is-sm is-offline" />离线</span>
          </div>
        </div>

        <div v-if="agentLines.length" v-auto-animate class="mh-dispatch-lines">
          <div
            v-for="line in agentLines"
            :key="line.agent.id"
            class="mh-host-line"
            :class="{
              'is-host-offline': line.agent.status !== 'ONLINE',
              'is-empty': line.devices.length === 0,
            }"
          >
            <button
              type="button"
              class="mh-host-tag"
              :title="`${line.agent.name} · ${line.agent.status} · ${line.devices.length} 台设备`"
              @click="selectHost(line)"
            >
              <span
                class="mh-dot"
                :class="line.agent.status === 'ONLINE' ? 'is-ok' : 'is-offline'"
              />
              <span class="mono mh-host-name">{{ line.agent.name }}</span>
            </button>

            <div class="mh-track">
              <template v-if="line.devices.length">
                <button
                  v-for="device in line.devices"
                  :key="device.serial"
                  type="button"
                  class="mh-node"
                  :class="nodeClass(device)"
                  :title="nodeTitle(device)"
                  @click="selectDevice(device.serial)"
                >
                  <span class="mh-dot" :class="nodeDotClass(device)" />
                  <span class="mh-node-name">{{ deviceName(device) }}</span>
                  <span class="mh-node-code mono">{{ nodeCode(device) }}</span>
                </button>
              </template>
              <span v-else class="mh-track-empty">暂无 USB 设备</span>
            </div>
          </div>
        </div>

        <div v-else class="mh-empty mh-band-empty">
          <div class="mh-empty-mark">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect x="4" y="2" width="8" height="12" rx="1.4" stroke="currentColor" stroke-width="1.3" />
              <path d="M7 11.5H9" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            </svg>
          </div>
          <div><strong>尚无宿主机 Agent 接入</strong></div>
          <div>在插有 Android 测试机的电脑上唤起 Agent，即可在此生成宿主—真机调度线。</div>
          <button type="button" class="mh-btn is-sm" @click="$router.push('/devices')">
            前往设备与节点池
          </button>
        </div>
      </section>

      <!-- 3. Split working area: recent tasks + Live Triage Inspector -->
      <section class="mh-split">
        <div class="mh-table-pane">
          <div class="mh-pane-bar">
            <span>活跃与近期压测</span>
            <div class="mh-seg" role="group" aria-label="任务筛选">
              <button
                v-for="f in filters"
                :key="f.value"
                type="button"
                class="mh-seg-btn"
                :class="{ 'is-active': taskFilter === f.value }"
                @click="taskFilter = f.value"
              >
                {{ f.label }}
              </button>
            </div>
          </div>

          <div class="mh-task-scroll">
            <div class="mh-task-list" role="table" aria-label="活跃与近期压测">
              <div class="mh-task-head" role="row">
                <div class="mh-task-th" role="columnheader">任务 / 设备</div>
                <div class="mh-task-th" role="columnheader">耗时</div>
                <div class="mh-task-th" role="columnheader">状态</div>
              </div>
              <div v-auto-animate class="mh-task-rows" role="rowgroup">
                <div
                  v-for="task in filteredTasks"
                  :key="task.id"
                  class="mh-task-row"
                  :class="{ 'is-active': selectedTaskId === task.id }"
                  :title="task.error_summary || task.name"
                  role="row"
                  @click="selectTask(task)"
                >
                  <div class="mh-task-td" role="cell">
                    <div class="mh-task-name">{{ task.name }}</div>
                    <div class="mh-task-sub mono">
                      {{ shortId(task.id) }} · {{ task.engine_type }} · {{ task.package_name || "整机" }}
                    </div>
                  </div>
                  <div class="mh-task-td mono mh-task-dur" role="cell">{{ formatDuration(task.duration_sec) }}</div>
                  <div class="mh-task-td" role="cell">
                    <StatusStamp
                      :status="taskStamp(task).status"
                      :label="taskStamp(task).label"
                      :variant="taskStamp(task).variant"
                    />
                  </div>
                </div>
                <div v-if="filteredTasks.length === 0" key="empty" class="mh-row-empty" role="row">
                  <div class="mh-empty">
                    <div><strong>{{ tasks.length ? "该筛选下暂无任务" : "暂无压测任务" }}</strong></div>
                    <div class="mh-muted">
                      {{ tasks.length ? "切换到「全部」查看近期批次。" : "下发一次多机压测后，任务会实时出现在这里。" }}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <aside class="mh-inspector" aria-label="即时排障面板">
          <div class="mh-pane-bar">
            <span>即时排障面板</span>
            <span class="mono mh-stream-state" :class="streamStateClass">
              <span class="mh-dot is-sm" :class="streamStateClass" />
              {{ streamStateLabel }}
            </span>
          </div>

          <transition name="mh-swap" mode="out-in">
            <div :key="`${selectedTaskId || 'none'}:${selectedSerial || 'none'}`" class="mh-insp-body">
              <div class="mh-insp-head">
                <div class="mh-insp-heading">
                  <div class="mh-insp-title">
                    {{ selectedDevice ? `${deviceName(selectedDevice)} · ${selectedDevice.serial}` : selectedSerial || "未选择设备" }}
                  </div>
                  <div class="mh-insp-sub mono">
                    {{ inspectorMeta }}
                  </div>
                  <div v-if="selectedTask" class="mh-insp-task">
                    任务 · <span>{{ selectedTask.name }}</span>
                  </div>
                </div>
                <StatusStamp
                  :status="inspectorStamp.status"
                  :label="inspectorStamp.label"
                  :variant="inspectorStamp.variant"
                  size="lg"
                />
              </div>

              <div class="mh-kv-grid">
                <div class="mh-kv">
                  <div class="mh-kv-l">峰值 CPU</div>
                  <div class="mh-kv-v">{{ inspectorCpu }}</div>
                </div>
                <div class="mh-kv">
                  <div class="mh-kv-l">峰值 PSS</div>
                  <div class="mh-kv-v">{{ inspectorPss }}</div>
                </div>
                <div class="mh-kv">
                  <div class="mh-kv-l">电量 / 温度</div>
                  <div class="mh-kv-v">{{ inspectorBat }}</div>
                </div>
              </div>

              <div class="mh-trace mh-insp-trace">
                <div
                  v-for="(line, idx) in inspectorTrace"
                  :key="idx"
                  :class="line.tone ? `is-${line.tone}` : ''"
                >
                  {{ line.text }}
                </div>
              </div>

              <button
                v-if="selectedRunFailure"
                type="button"
                class="mh-insp-fail-link"
                @click="openFailureDialog"
              >
                查看完整失败原因 →
              </button>

              <div class="mh-insp-actions">
                <button
                  type="button"
                  class="mh-btn is-primary"
                  :disabled="!canOpenScreen"
                  :title="canOpenScreen ? '打开 scrcpy 实时投屏' : '设备离线或不可投屏'"
                  @click="openScreen"
                >
                  实时投屏
                </button>
                <button
                  type="button"
                  class="mh-btn"
                  :disabled="!canOpenLogs"
                  :title="canOpenLogs ? '打开该设备的实时日志流' : '需要关联运行实例'"
                  @click="openLogs"
                >
                  实时日志
                </button>
                <button
                  type="button"
                  class="mh-btn"
                  :disabled="!selectedTask"
                  :title="selectedTask ? '打开稳定性压测报告' : '暂无关联任务'"
                  @click="openReport"
                >
                  报告
                </button>
              </div>
            </div>
          </transition>
        </aside>
      </section>
    </section>

    <FailureReasonDialog
      v-model="failureDialogVisible"
      :task-name="failureTaskName"
      :reasons="failureReasons"
    />

    <ScreenPreviewDrawer
      v-model="screenDrawer"
      :serial="screenSerial"
      :device-label="screenLabel"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { http } from "@/api/http";
import NumberFlow from "@number-flow/vue";
import PageIntro from "@/components/PageIntro.vue";
import StatusStamp from "@/components/StatusStamp.vue";
import FailureReasonDialog, {
  type FailureReasonItem,
} from "@/components/FailureReasonDialog.vue";
import ScreenPreviewDrawer from "@/components/ScreenPreviewDrawer.vue";
import { formatDuration } from "@/types/monkey";

interface AgentRecord {
  id: string;
  name: string;
  host_ip?: string;
  os_info?: string;
  status: string;
}

interface DeviceRecord {
  serial: string;
  agent_id: string;
  agent_name: string;
  agent_status: string;
  brand: string;
  model: string;
  android_version: string;
  resolution: string;
  status: string;
  tags: string[];
}

interface TaskRecord {
  id: string;
  name: string;
  trigger_type: string;
  package_name: string | null;
  engine_type: string;
  status: string;
  created_at: string;
  duration_sec: number;
  device_count: number;
  device_serials: string[];
  total_crash: number;
  total_anr: number;
  total_native_crash: number;
  has_issue: boolean;
  error_summary: string | null;
  failure_reasons: FailureReasonItem[];
}

type TaskFilter = "all" | "crit" | "run";
type TraceTone = "err" | "ok" | "warn" | "dim";

const router = useRouter();

const loading = ref(false);
const loadError = ref("");
const lastSync = ref("");
const scrcpyReady = ref<boolean | null>(null);

const summary = reactive({
  agents: { online: 0, total: 0 },
  devices: { idle: 0, busy: 0, total: 0 },
  tasks: { running: 0, total: 0 },
  issues: { total: 0 },
});

const agents = ref<AgentRecord[]>([]);
const devices = ref<DeviceRecord[]>([]);
const tasks = ref<TaskRecord[]>([]);
const taskDetails = reactive<Record<string, any>>({});
const detailFetchedAt = new Map<string, number>();

const taskFilter = ref<TaskFilter>("all");
const filters: { value: TaskFilter; label: string }[] = [
  { value: "all", label: "全部" },
  { value: "crit", label: "仅异常" },
  { value: "run", label: "运行中" },
];

const selectedSerial = ref<string | null>(null);
const selectedTaskId = ref<string | null>(null);
const perfCache = new Map<string, any>();
const reportCache = new Map<string, any[]>();
const perf = ref<any | null>(null);
const issuePreview = ref<any[]>([]);
const autoSelected = ref(false);
let inspectorSeq = 0;

const failureDialogVisible = ref(false);
const failureTaskName = ref("");
const failureReasons = ref<FailureReasonItem[]>([]);

const screenDrawer = ref(false);
const screenSerial = ref("");
const screenLabel = ref("");

const LIVE_STATUS = new Set(["RUNNING", "PREPARING", "DISPATCHING", "PENDING"]);

const offlineAgents = computed(() => Math.max(0, summary.agents.total - summary.agents.online));

const agentLines = computed(() => {
  const sorted = [...agents.value].sort((a, b) => {
    if (a.status === b.status) return a.name.localeCompare(b.name);
    return a.status === "ONLINE" ? -1 : 1;
  });
  return sorted.map((agent) => ({
    agent,
    devices: devices.value.filter((d) => d.agent_id === agent.id),
  }));
});

const onsetTasks = computed(() => tasks.value.slice(0, 12).reverse());

const onsetSegments = computed(() =>
  onsetTasks.value.map((task) => {
    const crash = task.total_crash + (task.total_native_crash || 0);
    const anr = task.total_anr || 0;
    const variant = crash > 0 ? "crit" : anr > 0 ? "warn" : "ok";
    return {
      id: task.id,
      task,
      variant,
      title: `${task.name} · Crash ${crash} · ANR ${anr}`,
    };
  })
);

const recentIssueTaskCount = computed(
  () => tasks.value.filter((t) => t.total_crash + t.total_anr + (t.total_native_crash || 0) > 0).length
);

const filteredTasks = computed(() => {
  if (taskFilter.value === "crit") {
    return tasks.value.filter(
      (t) => t.status === "FAILED" || t.total_crash + t.total_anr + (t.total_native_crash || 0) > 0
    );
  }
  if (taskFilter.value === "run") {
    return tasks.value.filter((t) => t.status === "RUNNING" || LIVE_STATUS.has(t.status));
  }
  return tasks.value;
});

const selectedDevice = computed(
  () => devices.value.find((d) => d.serial === selectedSerial.value) || null
);

const selectedTask = computed(
  () => tasks.value.find((t) => t.id === selectedTaskId.value) || null
);

const selectedRun = computed(() => {
  const detail = selectedTaskId.value ? taskDetails[selectedTaskId.value] : null;
  if (!detail?.runs?.length) return null;
  return (
    detail.runs.find((r: any) => r.device_serial === selectedSerial.value) ||
    detail.runs[0]
  );
});

const selectedRunFailure = computed<FailureReasonItem | null>(() => {
  const task = selectedTask.value;
  if (!task || !selectedSerial.value) return null;
  return (
    (task.failure_reasons || []).find((f) => f.device_serial === selectedSerial.value) ||
    null
  );
});

const perfSummary = computed(() => perf.value?.perf_summary || null);

const inspectorCpu = computed(() =>
  perfSummary.value?.max_cpu_pct == null ? "—" : `${perfSummary.value.max_cpu_pct}%`
);

const inspectorPss = computed(() =>
  perfSummary.value?.max_pss_mb == null ? "—" : `${perfSummary.value.max_pss_mb} MB`
);

const inspectorBat = computed(() => {
  const p = perfSummary.value;
  if (!p || (p.min_battery_pct == null && p.max_temp_c == null)) return "—";
  return `${p.min_battery_pct ?? "—"}% · ${p.max_temp_c ?? "—"}°C`;
});

const inspectorMeta = computed(() => {
  const device = selectedDevice.value;
  const run = selectedRun.value;
  const parts: string[] = [];
  if (device) {
    parts.push(device.android_version ? `Android ${device.android_version}` : "Android —");
    parts.push(device.agent_name || device.agent_id);
  } else if (selectedSerial.value) {
    parts.push("历史设备");
  }
  if (run) parts.push(`Seed ${run.seed_used ?? "—"}`);
  return parts.join(" · ") || "等待选择调度节点";
});

const inspectorStamp = computed<{
  status: string;
  label?: string;
  variant?: "ok" | "dispatch" | "warn" | "crit" | "offline" | "neutral";
}>(() => {
  const run = selectedRun.value;
  const device = selectedDevice.value;

  if (selectedRunFailure.value) {
    return { status: "FAILED", label: selectedRunFailure.value.status || "FAILED" };
  }
  if (run) {
    const crash = (run.crash_count || 0) + (run.native_crash_count || 0);
    const anr = run.anr_count || 0;
    if (crash > 0) return { status: "CRASH", label: `CRASH ×${crash}`, variant: "crit" };
    if (anr > 0) return { status: "ANR", label: `ANR ×${anr}`, variant: "warn" };
    return { status: run.status || "UNKNOWN" };
  }
  if (device) {
    if (isOffline(device)) return { status: "OFFLINE", variant: "offline" };
    return { status: device.status || "UNKNOWN" };
  }
  return { status: "UNKNOWN", label: "NO SIGNAL", variant: "neutral" };
});

const inspectorTrace = computed<{ text: string; tone?: TraceTone }[]>(() => {
  const lines: { text: string; tone?: TraceTone }[] = [];
  const failure = selectedRunFailure.value;

  if (failure) {
    const text = (failure.error_msg || "执行失败，未上报具体原因").trim();
    text.split(/\r?\n/).slice(0, 2).forEach((line, idx) => {
      lines.push({ text: line, tone: idx === 0 ? "err" : undefined });
    });
    lines.push({
      text: `${failure.has_monkey_log ? "Monkey 日志" : ""}${failure.has_monkey_log && failure.has_logcat_log ? " · " : ""}${failure.has_logcat_log ? "Logcat 日志" : ""}可下载 · 完整堆栈见报告`,
      tone: "dim",
    });
    return lines;
  }

  const issue = issuePreview.value[0];
  if (issue) {
    lines.push({
      text: `${issue.issue_type}${issue.fingerprint ? ` (MD5: ${issue.fingerprint})` : ""}`,
      tone: "err",
    });
    (issue.sample_stack_trace || "")
      .split(/\r?\n/)
      .filter(Boolean)
      .slice(0, 2)
      .forEach((line: string) => lines.push({ text: line }));
    lines.push({
      text: `${issue.count} 次 · 影响 ${(issue.affected_devices || []).length} 台设备 · 首次 ${formatTime(issue.first_seen)}`,
      tone: "dim",
    });
    return lines;
  }

  const run = selectedRun.value;
  if (run) {
    const cfg = run.effective_config || {};
    const engine = selectedTask.value?.engine_type || "adb_monkey";
    lines.push({
      text: `[${engine}] ${cfg.package_name || "整机"} · throttle ${cfg.throttle_ms ?? "—"}ms`,
      tone: run.status === "FAILED" ? "err" : "ok",
    });
    lines.push({
      text: `已执行 ${formatDuration(run.duration_sec)} · 状态 ${run.status} · Crash ${run.crash_count || 0} / ANR ${run.anr_count || 0}`,
    });
    lines.push({
      text:
        perfSummary.value?.sample_count > 0
          ? `${perfSummary.value.sample_count} 个性能采样点 · 最新采样可打开性能曲线查看`
          : "未采集性能曲线或任务刚启动，暂无可视化采样",
      tone: "dim",
    });
    return lines;
  }

  const device = selectedDevice.value;
  if (device) {
    const offline = isOffline(device);
    lines.push({
      text: `ADB ${offline ? "断开" : "正常"} · ${device.resolution || "分辨率未知"} · ${device.status}`,
      tone: offline ? "warn" : "ok",
    });
    lines.push({
      text: device.tags?.length ? `标签：${device.tags.join(" · ")}` : "尚未设置设备标签",
    });
    lines.push({
      text: offline
        ? "设备离线：检查 USB 线缆或重新 adb connect；宿主机在线时重连自动恢复。"
        : "该设备暂无关联压测任务，可直接纳入下一次多机压测。",
      tone: "dim",
    });
    return lines;
  }

  lines.push({ text: "在调度带中选择宿主机或真机节点，开始排障。", tone: "dim" });
  return lines;
});

const canOpenScreen = computed(
  () =>
    Boolean(selectedDevice.value) &&
    !isOffline(selectedDevice.value!) &&
    ["IDLE", "BUSY"].includes(selectedDevice.value!.status)
);

const canOpenLogs = computed(() => Boolean(selectedTask.value && selectedRun.value));

const streamStateLabel = computed(() => {
  if (scrcpyReady.value === null) return "投屏按需";
  return scrcpyReady.value ? "scrcpy 就绪" : "scrcpy 未配置";
});

const streamStateClass = computed(() => {
  if (scrcpyReady.value === null) return "is-offline";
  return scrcpyReady.value ? "is-ok" : "is-warn";
});

function shortId(id: string) {
  return (id || "").slice(0, 8);
}

function isOffline(device: DeviceRecord) {
  return device.status === "OFFLINE" || device.agent_status === "OFFLINE";
}

function deviceName(device: DeviceRecord) {
  return `${device.brand || ""} ${device.model || ""}`.trim() || device.serial;
}

function latestRunFor(serial: string): { task: TaskRecord; run: any } | null {
  for (const task of tasks.value) {
    if (!(task.device_serials || []).includes(serial)) continue;
    const detail = taskDetails[task.id];
    const run = detail?.runs?.find((r: any) => r.device_serial === serial) || null;
    return { task, run };
  }
  return null;
}

function nodeIssue(device: DeviceRecord) {
  const found = latestRunFor(device.serial);
  if (!found?.run) return null;
  const crash = (found.run.crash_count || 0) + (found.run.native_crash_count || 0);
  const anr = found.run.anr_count || 0;
  if (crash > 0) return { variant: "crit" as const, label: `${crash} CRASH` };
  if (anr > 0) return { variant: "warn" as const, label: `${anr} ANR` };
  return null;
}

function nodeCode(device: DeviceRecord) {
  const issue = nodeIssue(device);
  if (issue) return issue.label;
  if (isOffline(device)) return "OFFLINE";
  const found = latestRunFor(device.serial);
  if (device.status === "BUSY") {
    if (found?.task?.engine_type === "fastbot") return "FASTBOT";
    if (found?.task?.engine_type === "adb_monkey") return "MONKEY";
    return "BUSY";
  }
  return device.status || "UNKNOWN";
}

function nodeClass(device: DeviceRecord) {
  const issue = nodeIssue(device);
  return {
    "is-selected": selectedSerial.value === device.serial,
    "is-crit": issue?.variant === "crit",
    "is-warn": issue?.variant === "warn",
    "is-offline": isOffline(device),
    "is-run": !issue && !isOffline(device) && (device.status === "BUSY" || device.status === "RUNNING"),
  };
}

function nodeDotClass(device: DeviceRecord) {
  const issue = nodeIssue(device);
  if (issue) return issue.variant === "crit" ? "is-crit" : "is-warn";
  if (isOffline(device)) return "is-offline";
  if (device.status === "BUSY" || device.status === "RUNNING") return "is-dispatch pulse";
  return "is-ok";
}

function nodeTitle(device: DeviceRecord) {
  const found = latestRunFor(device.serial);
  return [
    deviceName(device),
    device.serial,
    `Android ${device.android_version || "—"}`,
    device.agent_name || device.agent_id,
    device.status,
    found?.task ? `任务 ${found.task.name}` : "暂无关联任务",
  ].join(" · ");
}

function taskStamp(task: TaskRecord): {
  status: string;
  label?: string;
  variant?: "ok" | "dispatch" | "warn" | "crit" | "offline" | "neutral";
} {
  if (task.status === "FAILED") return { status: "FAILED" };
  const crash = (task.total_crash || 0) + (task.total_native_crash || 0);
  const anr = task.total_anr || 0;
  if (crash > 0) return { status: "CRASH", label: `CRASH ×${crash}`, variant: "crit" };
  if (anr > 0) return { status: "ANR", label: `ANR ×${anr}`, variant: "warn" };
  return { status: task.status };
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
}

function selectHost(line: { agent: AgentRecord; devices: DeviceRecord[] }) {
  if (line.devices.length > 0) {
    selectDevice(line.devices[0].serial);
  }
}

function selectDevice(serial: string) {
  if (!devices.value.some((d) => d.serial === serial)) return;
  selectedSerial.value = serial;
  const linked = tasks.value.find((t) => (t.device_serials || []).includes(serial));
  selectedTaskId.value = linked?.id || null;
  if (linked) {
    void loadInspector(linked.id, serial);
  } else {
    inspectorSeq += 1;
    perf.value = null;
    issuePreview.value = [];
  }
}

function selectTask(task: TaskRecord) {
  selectedTaskId.value = task.id;
  const serials = task.device_serials || [];
  const serial =
    selectedSerial.value && serials.includes(selectedSerial.value)
      ? selectedSerial.value
      : serials.find((s) => devices.value.some((d) => d.serial === s)) || serials[0] || null;
  selectedSerial.value = serial;
  void loadInspector(task.id, serial);
}

async function loadInspector(taskId: string | null, serial: string | null, forceMetrics = false) {
  const seq = ++inspectorSeq;
  if (!taskId) {
    perf.value = null;
    issuePreview.value = [];
    return;
  }
  try {
    let detail = taskDetails[taskId];
    if (!detail) {
      const { data } = await http.get(`/tasks/${taskId}`);
      taskDetails[taskId] = data;
      detailFetchedAt.set(taskId, Date.now());
      detail = data;
    }
    const run =
      detail?.runs?.find((r: any) => r.device_serial === serial) || detail?.runs?.[0] || null;
    if (seq !== inspectorSeq) return;
    if (!run) {
      perf.value = null;
      issuePreview.value = [];
      return;
    }

    const key = `${taskId}:${run.id}`;
    if (forceMetrics || !perfCache.has(key)) {
      try {
        const { data } = await http.get(`/tasks/${taskId}/runs/${run.id}/metrics`);
        perfCache.set(key, data);
      } catch {
        // leave uncached so a later poll or click can retry
      }
    }
    if (seq !== inspectorSeq) return;
    perf.value = perfCache.get(key) ?? null;

    const issueCount =
      (run.crash_count || 0) + (run.anr_count || 0) + (run.native_crash_count || 0);
    if (issueCount > 0) {
      if (forceMetrics || !reportCache.has(taskId)) {
        try {
          const { data } = await http.get(`/tasks/${taskId}/report`);
          reportCache.set(taskId, data.aggregated_issues || []);
        } catch {
          // leave uncached on transient failure
        }
      }
      if (seq !== inspectorSeq) return;
      issuePreview.value = (reportCache.get(taskId) || []).filter((issue: any) =>
        (issue.affected_devices || []).includes(run.device_serial)
      );
    } else {
      issuePreview.value = [];
    }
  } catch {
    if (seq === inspectorSeq) {
      perf.value = null;
      issuePreview.value = [];
    }
  }
}

async function refreshTaskDetails() {
  const requests = tasks.value.map(async (task) => {
    const prev = taskDetails[task.id];
    const fetchedAt = detailFetchedAt.get(task.id) || 0;
    const stale =
      !prev ||
      prev.status !== task.status ||
      LIVE_STATUS.has(task.status) ||
      Date.now() - fetchedAt > 60_000;
    if (!stale) return;
    try {
      const { data } = await http.get(`/tasks/${task.id}`);
      taskDetails[task.id] = data;
      detailFetchedAt.set(task.id, Date.now());
    } catch {
      // keep the previous detail
    }
  });
  await Promise.allSettled(requests);
}

function reconcileSelection() {
  if (selectedTaskId.value && !tasks.value.some((t) => t.id === selectedTaskId.value)) {
    selectedTaskId.value = null;
  }
  const activeTask = selectedTaskId.value
    ? tasks.value.find((t) => t.id === selectedTaskId.value) || null
    : null;
  const serialInDevices = selectedSerial.value
    ? devices.value.some((d) => d.serial === selectedSerial.value)
    : false;
  const serialInActiveTask = selectedSerial.value
    ? (activeTask?.device_serials || []).includes(selectedSerial.value)
    : false;

  if (selectedSerial.value && !serialInDevices && !serialInActiveTask) {
    selectedSerial.value = null;
    if (!activeTask) selectedTaskId.value = null;
  }
  if (!selectedSerial.value && !selectedTaskId.value && devices.value.length > 0 && !autoSelected.value) {
    const firstWithIssue = devices.value.find((d) => nodeIssue(d)) || devices.value[0];
    autoSelected.value = true;
    selectDevice(firstWithIssue.serial);
  }
}

let coreInFlight = false;

async function loadCore() {
  if (coreInFlight) return;
  coreInFlight = true;
  loading.value = true;
  try {
    const [summaryRes, agentsRes, devicesRes, tasksRes] = await Promise.all([
      http.get("/dashboard/summary"),
      http.get("/agents"),
      http.get("/devices"),
      http.get("/tasks"),
    ]);
    Object.assign(summary, summaryRes.data);
    agents.value = agentsRes.data || [];
    devices.value = devicesRes.data || [];
    tasks.value = (tasksRes.data || []).slice(0, 8);

    await refreshTaskDetails();
    reconcileSelection();

    if (
      selectedTaskId.value &&
      selectedSerial.value &&
      selectedTask.value &&
      LIVE_STATUS.has(selectedTask.value.status)
    ) {
      void loadInspector(selectedTaskId.value, selectedSerial.value, true);
    }

    loadError.value = "";
    lastSync.value = new Date().toLocaleTimeString([], { hour12: false });
  } catch (err: any) {
    loadError.value = err?.response?.data?.detail || err?.message || "网络错误";
  } finally {
    loading.value = false;
    coreInFlight = false;
  }
}

async function loadScrcpyStatus() {
  try {
    const { data } = await http.get("/engines/scrcpy/status");
    scrcpyReady.value = Boolean(data?.ready);
  } catch {
    scrcpyReady.value = false;
  }
}

function openFailureDialog() {
  if (!selectedTask.value) return;
  failureTaskName.value = selectedTask.value.name || "";
  failureReasons.value = selectedTask.value.failure_reasons || [];
  failureDialogVisible.value = true;
}

function openScreen() {
  if (!selectedDevice.value || !canOpenScreen.value) return;
  screenSerial.value = selectedDevice.value.serial;
  screenLabel.value = deviceName(selectedDevice.value);
  screenDrawer.value = true;
}

function openLogs() {
  if (!selectedTask.value || !selectedRun.value) return;
  router.push({
    path: `/tasks/${selectedTask.value.id}`,
    query: { run: selectedRun.value.id, panel: "logs" },
  });
}

function openReport() {
  if (!selectedTask.value) return;
  router.push(`/tasks/${selectedTask.value.id}/report`);
}

let pollTimer: number | undefined;

onMounted(() => {
  void loadCore();
  void loadScrcpyStatus();
  pollTimer = window.setInterval(() => {
    if (document.visibilityState === "visible") {
      void loadCore();
    }
  }, 10000);
});

onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer);
});
</script>

<style scoped>
.mh-dashboard {
  min-width: 0;
}

.mh-sync {
  font-size: 16.5px;
  letter-spacing: 0.03em;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-load-error {
  margin-bottom: 12px;
}

.mh-console {
  border: 1px solid var(--rule-strong);
  border-radius: 4px;
  overflow: hidden;
  background: var(--surface);
}

/* Telemetry strip */
.mh-telemetry {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  background: var(--surface);
  border-bottom: 1px solid var(--rule);
}

.mh-metric-cell {
  padding: 10px 12px;
  border-right: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 4px;
  min-width: 0;
}

.mh-metric-cell:last-child {
  border-right: none;
}

.mh-metric-k {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  font-size: 15.5px;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-metric-k .mono {
  font-size: 14px;
  color: var(--ink-3);
}

.mh-metric-k .is-ok {
  color: var(--ok);
}
.mh-metric-k .is-dispatch {
  color: var(--dispatch);
}
.mh-metric-k .is-crit {
  color: var(--crit);
}

.mh-metric-v {
  display: flex;
  align-items: baseline;
  gap: 5px;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.1;
  color: var(--ink);
  white-space: nowrap;
}

.mh-metric-v.is-crit {
  color: var(--crit);
}

.mh-metric-v :deep(number-flow-vue) {
  font: inherit;
  letter-spacing: inherit;
  color: inherit;
  font-variant-numeric: tabular-nums;
}

.mh-metric-unit {
  font-size: 15.5px;
  font-weight: 500;
  letter-spacing: 0;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-onset-track {
  display: flex;
  align-items: center;
  gap: 2.5px;
  height: 9px;
  margin-top: 1px;
}

.mh-onset-seg {
  flex: 1;
  height: 5px;
  padding: 0;
  border: 0;
  border-radius: 1px;
  background: var(--seg-idle);
  cursor: pointer;
  transition: height 140ms var(--ease-out), opacity 140ms var(--ease-out);
}

.mh-onset-seg:hover {
  opacity: 0.78;
}

.mh-onset-seg.is-ok {
  background: var(--seg-ok);
}
.mh-onset-seg.is-warn {
  background: var(--seg-warn);
}
.mh-onset-seg.is-crit {
  background: var(--seg-crit);
  height: 9px;
}

.mh-onset-empty {
  height: 12px;
  display: flex;
  align-items: center;
  font-size: 13px;
  letter-spacing: 0.04em;
  color: var(--ink-3);
}

/* Dispatch band */
.mh-dispatch-band {
  padding: 11px 14px 12px;
  background: var(--surface-tint);
  border-bottom: 1px solid var(--rule);
}

.mh-band-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 9px;
}

.mh-band-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 17px;
  font-weight: 700;
  color: var(--ink);
}

.mh-band-hint {
  font-size: 15px;
  font-weight: 400;
  color: var(--ink-3);
}

.mh-legend {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 15px;
  color: var(--ink-2);
  white-space: nowrap;
}

.mh-leg-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.mh-dispatch-lines {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.mh-host-line {
  display: grid;
  grid-template-columns: 165px minmax(0, 1fr);
  align-items: center;
  gap: 10px;
}

.mh-host-tag {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border-radius: 4px;
  border: 1px solid var(--rule-strong);
  background: var(--surface);
  color: var(--ink);
  font-family: inherit;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  min-width: 0;
  transition: border-color 140ms var(--ease-out), background 140ms var(--ease-out);
}

.mh-host-tag:hover {
  border-color: var(--ink-2);
  background: var(--btn-hover);
}

.mh-host-name {
  font-size: 14.5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mh-host-line.is-host-offline .mh-host-tag {
  background: var(--offline-soft);
  border-color: var(--rule);
  color: var(--offline);
}

.mh-track {
  position: relative;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding-left: 6px;
  min-width: 0;
  min-height: 26px;
}

.mh-track::before {
  content: "";
  position: absolute;
  left: 0;
  right: 10px;
  top: 50%;
  height: 1.5px;
  background: var(--rule-strong);
  z-index: 0;
}

.mh-host-line.is-empty .mh-track::before {
  display: none;
}

.mh-node {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border-radius: 4px;
  border: 1px solid var(--rule-strong);
  background: var(--surface);
  color: var(--ink);
  font-family: inherit;
  font-size: 15.5px;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 150ms var(--ease-out), background 150ms var(--ease-out),
    box-shadow 150ms var(--ease-out);
}

.mh-node:hover {
  border-color: var(--ink-2);
}

.mh-node-name {
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-node-code {
  font-size: 13.5px;
  color: var(--ink-3);
}

.mh-node.is-selected {
  border-color: var(--dispatch);
  background: var(--dispatch-soft);
  box-shadow: 0 0 0 2px var(--dispatch-ring);
}

.mh-node.is-crit {
  border-color: var(--crit-rule);
  background: var(--crit-soft);
}

.mh-node.is-crit .mh-node-code {
  color: var(--crit);
  font-weight: 700;
}

.mh-node.is-crit.is-selected {
  border-color: var(--crit);
  box-shadow: 0 0 0 2px var(--crit-ring);
}

.mh-node.is-warn {
  border-color: var(--warn-rule);
}

.mh-node.is-warn .mh-node-code {
  color: var(--warn);
  font-weight: 700;
}

.mh-node.is-offline {
  background: var(--offline-soft);
  border-color: var(--rule);
  color: var(--offline);
}

.mh-node.is-offline .mh-node-code {
  color: var(--offline);
}

.mh-track-empty {
  position: relative;
  z-index: 1;
  padding: 3px 8px;
  background: var(--surface-tint);
  font-size: 13px;
  letter-spacing: 0.04em;
  color: var(--ink-3);
}

.mh-band-empty {
  padding: 16px;
}

.mh-band-empty .mh-btn {
  margin-top: 4px;
}

/* Split working area */
.mh-split {
  display: grid;
  grid-template-columns: minmax(0, 1.12fr) minmax(320px, 0.95fr);
  grid-template-rows: minmax(0, 1fr);
  background: var(--surface);
  height: clamp(500px, calc(100vh - 330px), 680px);
  overflow: hidden;
}

.mh-table-pane {
  border-right: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  overflow: hidden;
}

.mh-pane-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 14px;
  background: var(--surface-tint);
  border-bottom: 1px solid var(--rule);
  font-size: 16.5px;
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
}

.mh-stream-state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 14.5px;
  font-weight: 500;
  color: var(--ink-3);
}

.mh-stream-state.is-ok {
  color: var(--ok);
}
.mh-stream-state.is-warn {
  color: var(--warn);
}
.mh-stream-state.is-offline {
  color: var(--offline);
}

.mh-task-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
}

.mh-task-list {
  width: 100%;
  font-size: 17px;
}

.mh-task-head,
.mh-task-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 120px 148px;
  align-items: center;
}

.mh-task-head {
  position: sticky;
  top: 0;
  z-index: 2;
  border-bottom: 1px solid var(--rule);
  background: var(--surface);
}

.mh-task-th {
  padding: 8px 12px;
  text-align: left;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-task-rows {
  position: relative;
}

.mh-task-row {
  cursor: pointer;
  border-bottom: 1px solid var(--row-sep);
  transition: background 120ms var(--ease-out);
}

.mh-task-row:hover {
  background: var(--row-hover);
}

.mh-task-row.is-active {
  background: var(--row-active);
}

.mh-task-row:last-child {
  border-bottom: none;
}

.mh-task-td {
  padding: 7px 10px;
  color: var(--ink);
  min-width: 0;
}

.mh-row-empty {
  padding: 12px 10px;
}

.mh-task-name {
  font-weight: 600;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-task-sub {
  margin-top: 2px;
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-task-dur {
  font-size: 15.5px;
  color: var(--ink-2);
  white-space: nowrap;
}

/* Inspector */
.mh-inspector {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  background: var(--surface);
}

.mh-insp-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 11px 12px 12px;
  min-width: 0;
}

.mh-insp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--row-sep);
}

.mh-insp-heading {
  min-width: 0;
}

.mh-insp-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--ink);
  line-height: 1.3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-insp-sub {
  margin-top: 3px;
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-insp-task {
  margin-top: 5px;
  font-size: 15px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-insp-task span {
  color: var(--ink-2);
  font-weight: 600;
}

.mh-insp-trace {
  flex: 1;
  min-height: 72px;
  overflow-y: auto;
}

.mh-insp-fail-link {
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--crit);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.04em;
  cursor: pointer;
}

.mh-insp-fail-link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.mh-insp-actions {
  display: grid;
  grid-template-columns: 1.35fr 1fr 0.85fr;
  gap: 6px;
  margin-top: auto;
}

.mh-insp-actions .mh-btn {
  padding: 0 8px;
  font-size: 15.5px;
}

@media (max-width: 1080px) {
  .mh-split {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto;
    height: auto;
    overflow: visible;
  }
  .mh-table-pane {
    border-right: none;
    border-bottom: 1px solid var(--rule);
    height: auto;
  }
  .mh-task-scroll {
    flex: none;
    height: 300px;
  }
  .mh-inspector {
    height: auto;
    min-height: 320px;
  }
}

@media (max-width: 820px) {
  .mh-telemetry {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .mh-metric-cell:nth-child(2) {
    border-right: none;
  }
  .mh-metric-cell:nth-child(-n + 2) {
    border-bottom: 1px solid var(--rule);
  }
  .mh-legend {
    display: none;
  }
  .mh-host-line {
    grid-template-columns: 104px minmax(0, 1fr);
  }
}
</style>
