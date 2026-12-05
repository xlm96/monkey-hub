<template>
  <div class="mh-report">
    <div class="mh-report-head">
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
        <div class="mh-report-heading">
          <h2 class="mh-report-title">
            稳定性压测报告<template v-if="report"> · {{ report.task.name }}</template>
          </h2>
          <div v-if="report" class="mh-report-meta">
            <StatusStamp :status="report.task.status" size="lg" />
            <span class="mh-report-meta-item">
              压测时长 <span class="mono">{{ formatDuration(report.task.duration_sec) }}</span>
            </span>
            <span class="mh-report-meta-item">
              包名 <span class="mono">{{ report.task.package_name || "整机" }}</span>
            </span>
            <span class="mh-report-meta-item">
              引擎 <span class="mono">{{ report.task.engine_type }}</span>
            </span>
            <span class="mh-report-meta-item mono">{{ shortId(taskId) }}</span>
          </div>
        </div>
      </div>
      <div class="mh-page-actions">
        <button type="button" class="mh-btn" @click="$router.push(`/tasks/${taskId}`)">
          查看任务监控
        </button>
        <el-dropdown
          v-if="report"
          split-button
          type="primary"
          :disabled="downloading"
          @click="downloadReport('html')"
          @command="(cmd: 'html' | 'zip' | 'json') => downloadReport(cmd)"
        >
          <span class="mh-download-label">
            <svg viewBox="0 0 12 12" width="11" height="11" fill="none" aria-hidden="true">
              <path d="M6 2V7.5M6 7.5L3.8 5.3M6 7.5L8.2 5.3M2.5 9.5H9.5" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span>{{ downloading ? "导出中…" : "下载报告" }}</span>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="html">下载 HTML 报告 (.html)</el-dropdown-item>
              <el-dropdown-item command="zip">下载完整归档 (.zip，含日志与截图)</el-dropdown-item>
              <el-dropdown-item command="json">下载 JSON 数据 (.json)</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>

    <div v-if="report" class="mh-report-body">
      <div v-if="failedRuns.length > 0" class="mh-banner mh-report-banner">
        <span>
          共有 <strong class="mono">{{ failedRuns.length }}</strong> 台设备执行失败：{{ failedRuns[0].device_serial }} ·
          {{ firstErrorLine(failedRuns[0].error_msg) }}
        </span>
        <button type="button" class="mh-btn is-sm is-danger" @click="openAllFailures">查看失败原因</button>
      </div>

      <section class="mh-report-strip" aria-label="报告摘要">
        <div class="mh-report-cell">
          <div class="mh-report-k">参测设备</div>
          <div class="mh-report-v">{{ report.summary.total_devices }}</div>
        </div>
        <div class="mh-report-cell">
          <div class="mh-report-k">
            <span>正常完成</span>
            <span class="mono is-ok">{{ report.summary.completed_devices }} / {{ report.summary.total_devices }}</span>
          </div>
          <div class="mh-report-v is-ok">{{ report.summary.completed_devices }}</div>
        </div>
        <div class="mh-report-cell">
          <div class="mh-report-k">
            <span>Java Crash</span>
            <span class="mono is-crit">JAVA</span>
          </div>
          <div class="mh-report-v is-crit">{{ report.summary.total_crash }}</div>
        </div>
        <div class="mh-report-cell">
          <div class="mh-report-k">
            <span>ANR</span>
            <span class="mono is-warn">TIMEOUT</span>
          </div>
          <div class="mh-report-v is-warn">{{ report.summary.total_anr }}</div>
        </div>
        <div class="mh-report-cell">
          <div class="mh-report-k">
            <span>Native Crash</span>
            <span class="mono is-crit">NATIVE</span>
          </div>
          <div class="mh-report-v is-crit">{{ report.summary.total_native_crash }}</div>
        </div>
        <div class="mh-report-cell">
          <div class="mh-report-k">
            <span>指纹归并问题</span>
            <span class="mono">MD5 DEDUP</span>
          </div>
          <div class="mh-report-v is-dispatch">{{ report.summary.unique_issue_count }}</div>
        </div>
      </section>

      <section class="mh-panel">
        <div class="mh-panel-head">
          <span>聚合异常问题列表 · 按堆栈 MD5 指纹自动去重</span>
          <span class="mh-head-meta mono">{{ report.aggregated_issues.length }} FINGERPRINTS</span>
        </div>
        <el-table
          v-if="groupedIssues.length > 0"
          ref="issueTableRef"
          :data="groupedIssues"
          row-key="row_key"
        >
          <el-table-column type="expand">
            <template #default="{ row }">
              <div v-if="row.is_other_group" class="mh-other-issues-wrap">
                <el-table
                  ref="otherIssueTableRef"
                  :data="row.issues"
                  row-key="row_key"
                  :show-header="false"
                  class="mh-nested-issue-table"
                >
                  <el-table-column type="expand">
                    <template #default="{ row: child }">
                      <IssueExpandDetail :issue="child" :token="token" />
                    </template>
                  </el-table-column>
                  <el-table-column label="发生包名" min-width="200" show-overflow-tooltip>
                    <template #default="{ row: child }">
                      <button
                        type="button"
                        class="mh-pkg-link mono"
                        title="点击展开详细报错信息"
                        @click="toggleOtherIssueRow(child)"
                      >
                        ↳ {{ child.package_name || "未知包名" }}
                      </button>
                    </template>
                  </el-table-column>
                  <el-table-column label="类型" width="132">
                    <template #default="{ row: child }"><StatusStamp :status="child.issue_type" /></template>
                  </el-table-column>
                  <el-table-column label="发生次数" width="100">
                    <template #default="{ row: child }"><span class="mono">{{ child.count }}</span></template>
                  </el-table-column>
                  <el-table-column prop="summary" label="异常摘要" min-width="280" />
                  <el-table-column label="影响设备" min-width="190">
                    <template #default="{ row: child }">
                      <span class="mh-chip-list">
                        <span v-for="s in child.affected_devices" :key="s" class="mh-chip mono">{{ s }}</span>
                      </span>
                    </template>
                  </el-table-column>
                  <el-table-column label="首次 / 最近" width="168">
                    <template #default="{ row: child }">
                      <div class="mono mh-cell-sub">{{ formatTime(child.first_seen) }}</div>
                      <div class="mono mh-cell-sub">{{ formatTime(child.last_seen) }}</div>
                    </template>
                  </el-table-column>
                  <el-table-column label="指纹" width="132">
                    <template #default="{ row: child }">
                      <span class="mono mh-cell-sub" :title="child.fingerprint">{{ child.fingerprint }}</span>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
              <IssueExpandDetail v-else :issue="row" :token="token" />
            </template>
          </el-table-column>
          <el-table-column label="发生包名" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">
              <button
                v-if="row.is_other_group"
                type="button"
                class="mh-chip mono mh-other-chip-btn"
                title="点击展开查看其他应用包名"
                @click="toggleIssueRow(row)"
              >
                其他应用 · {{ row.package_count }} 个包名
              </button>
              <button
                v-else
                type="button"
                class="mh-pkg-link mono"
                title="点击展开详细报错信息"
                @click="toggleIssueRow(row)"
              >
                {{ row.package_name || report.task.package_name || "整机" }}
              </button>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="132">
            <template #default="{ row }">
              <StatusStamp v-if="row.is_other_group" label="汇总" variant="neutral" />
              <StatusStamp v-else :status="row.issue_type" />
            </template>
          </el-table-column>
          <el-table-column label="发生次数" width="100">
            <template #default="{ row }"><span class="mono">{{ row.count }}</span></template>
          </el-table-column>
          <el-table-column label="异常摘要" min-width="280">
            <template #default="{ row }">
              <span v-if="row.is_other_group" class="mh-cell-sub">
                共 {{ row.issues.length }} 个非目标应用异常，点击左侧展开对应包名
              </span>
              <span v-else>{{ row.summary }}</span>
            </template>
          </el-table-column>
          <el-table-column label="影响设备" min-width="190">
            <template #default="{ row }">
              <span class="mh-chip-list">
                <span v-for="s in row.affected_devices" :key="s" class="mh-chip mono">{{ s }}</span>
              </span>
            </template>
          </el-table-column>
          <el-table-column label="首次 / 最近" width="168">
            <template #default="{ row }">
              <div class="mono mh-cell-sub">{{ formatTime(row.first_seen) }}</div>
              <div class="mono mh-cell-sub">{{ formatTime(row.last_seen) }}</div>
            </template>
          </el-table-column>
          <el-table-column label="指纹" width="132">
            <template #default="{ row }">
              <span v-if="row.is_other_group" class="mono mh-cell-sub">
                {{ row.issues.length }} 个指纹
              </span>
              <span v-else class="mono mh-cell-sub" :title="row.fingerprint">{{ row.fingerprint }}</span>
            </template>
          </el-table-column>
        </el-table>
        <div v-else class="mh-empty">
          <div><strong>本次压测未捕获到 Crash 或 ANR</strong></div>
          <div>所有设备表现稳定，可导出报告存档。</div>
        </div>
      </section>

      <section class="mh-panel">
        <div class="mh-panel-head">
          <span>单设备执行明细与日志下载</span>
          <span class="mh-head-meta mono">{{ report.device_runs.length }} RUNS</span>
        </div>
        <el-table :data="report.device_runs">
          <el-table-column label="设备 Serial" min-width="160">
            <template #default="{ row }"><span class="mono">{{ row.device_serial }}</span></template>
          </el-table-column>
          <el-table-column label="机型 / 系统" min-width="160">
            <template #default="{ row }">
              <div class="mh-cell-strong">{{ row.device_model || "—" }}</div>
              <div class="mono mh-cell-sub">{{ row.android_version ? `Android ${row.android_version}` : "Android —" }}</div>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="112">
            <template #default="{ row }">
              <el-tooltip v-if="row.error_msg" :content="firstErrorLine(row.error_msg)" placement="top">
                <span class="mh-stamp-wrap" @click="openRunFailure(row)">
                  <StatusStamp :status="row.status" />
                </span>
              </el-tooltip>
              <StatusStamp v-else :status="row.status" />
            </template>
          </el-table-column>
          <el-table-column label="耗时" width="104">
            <template #default="{ row }">
              <span class="mono mh-cell-sub">{{ formatDuration(row.duration_sec) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="复现 Seed" width="116">
            <template #default="{ row }"><span class="mono mh-cell-sub">{{ row.seed_used ?? "—" }}</span></template>
          </el-table-column>
          <el-table-column label="Crash / ANR / Native" width="168">
            <template #default="{ row }">
              <span class="mh-chip-list">
                <span class="mh-stamp is-crit">{{ row.crash_count }}</span>
                <span class="mh-stamp is-warn">{{ row.anr_count }}</span>
                <span class="mh-stamp is-crit">{{ row.native_crash_count }}</span>
              </span>
            </template>
          </el-table-column>
          <el-table-column label="平均 CPU / 峰值 PSS / 最高温" min-width="200">
            <template #default="{ row }">
              <span class="mono mh-cell-sub">
                {{ row.perf_summary?.avg_cpu_pct ?? "—" }}% /
                {{ row.perf_summary?.max_pss_mb ?? "—" }} MB /
                {{ row.perf_summary?.max_temp_c ?? "—" }} ℃
              </span>
            </template>
          </el-table-column>
          <el-table-column label="原始日志与诊断" width="240" fixed="right">
            <template #default="{ row }">
              <span class="mh-row-actions">
                <button
                  v-if="row.status === 'FAILED' || row.error_msg"
                  type="button"
                  class="mh-btn is-sm is-ghost mh-danger-text"
                  @click="openRunFailure(row)"
                >
                  失败原因
                </button>
                <a
                  v-if="row.has_monkey_log"
                  :href="`/api/files/runs/${row.run_id}/logs/monkey?token=${encodeURIComponent(token)}`"
                  target="_blank"
                  class="mh-log-link"
                >
                  Monkey日志
                </a>
                <a
                  v-if="row.has_logcat_log"
                  :href="`/api/files/runs/${row.run_id}/logs/logcat?token=${encodeURIComponent(token)}`"
                  target="_blank"
                  class="mh-log-link"
                >
                  Logcat日志
                </a>
                <span
                  v-if="!row.has_monkey_log && !row.has_logcat_log && !row.error_msg && row.status !== 'FAILED'"
                  class="mh-muted"
                >
                  暂无
                </span>
              </span>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <section class="mh-panel">
        <div class="mh-panel-head">
          <span>性能监控曲线与异常联动 · CPU / PSS / 温度 / 电量</span>
          <span class="mh-head-meta">采样点与 Crash/ANR 时间轴联动</span>
        </div>
        <div class="mh-panel-body">
          <PerfChartsPanel :runs="report.device_runs" />
        </div>
      </section>
    </div>

    <div v-else class="mh-report-loading">正在加载测试报告…</div>

    <FailureReasonDialog
      v-model="failureDialogVisible"
      :task-name="report?.task?.name"
      :reasons="failureReasons"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage, type TableInstance } from "element-plus";
import { http, TOKEN_KEY } from "@/api/http";
import StatusStamp from "@/components/StatusStamp.vue";
import FailureReasonDialog, {
  type FailureReasonItem,
} from "@/components/FailureReasonDialog.vue";
import IssueExpandDetail from "@/components/IssueExpandDetail.vue";
import PerfChartsPanel from "@/components/PerfChartsPanel.vue";
import { useTaskAlertsStore } from "@/stores/taskAlerts";
import { formatDuration } from "@/types/monkey";

const route = useRoute();
const router = useRouter();
const taskAlerts = useTaskAlertsStore();
const taskId = route.params.id as string;
const token = localStorage.getItem(TOKEN_KEY) || "";
const report = ref<any>(null);
const downloading = ref(false);
const issueTableRef = ref<TableInstance>();
const otherIssueTableRef = ref<TableInstance>();

const failureDialogVisible = ref(false);
const failureReasons = ref<FailureReasonItem[]>([]);

const groupedIssues = computed(() => {
  const issues: any[] = report.value?.aggregated_issues || [];
  if (issues.length === 0) return [];
  const rawTarget = (report.value?.task?.package_name || "").trim();
  const targetPkgs = new Set(
    rawTarget
      .split(",")
      .map((s: string) => s.trim())
      .filter(Boolean)
  );
  const withKey = (item: any) => ({
    ...item,
    row_key: `${item.issue_type}:${item.fingerprint}`,
  });

  if (targetPkgs.size === 0) {
    return issues.map(withKey);
  }

  const targetRows: any[] = [];
  const otherRows: any[] = [];
  for (const item of issues) {
    const pkg = (item.package_name || "").trim();
    if (!pkg || targetPkgs.has(pkg)) {
      targetRows.push(withKey(item));
    } else {
      otherRows.push(withKey(item));
    }
  }

  if (otherRows.length === 0) {
    return targetRows;
  }

  const distinctPkgs = new Set(otherRows.map((i) => i.package_name).filter(Boolean));
  const totalCount = otherRows.reduce((sum, i) => sum + (i.count || 0), 0);
  const devices = Array.from(new Set(otherRows.flatMap((i) => i.affected_devices || [])));
  const firstSeen = otherRows.reduce(
    (min, i) => (!min || (i.first_seen && i.first_seen < min) ? i.first_seen : min),
    otherRows[0]?.first_seen || null
  );
  const lastSeen = otherRows.reduce(
    (max, i) => (!max || (i.last_seen && i.last_seen > max) ? i.last_seen : max),
    otherRows[0]?.last_seen || null
  );

  return [
    ...targetRows,
    {
      row_key: "__other_apps__",
      is_other_group: true,
      package_count: distinctPkgs.size || otherRows.length,
      count: totalCount,
      affected_devices: devices,
      first_seen: firstSeen,
      last_seen: lastSeen,
      issues: otherRows,
    },
  ];
});

function toggleIssueRow(row: any) {
  issueTableRef.value?.toggleRowExpansion(row);
}

function toggleOtherIssueRow(child: any) {
  otherIssueTableRef.value?.toggleRowExpansion(child);
}

const failedRuns = computed(() =>
  (report.value?.device_runs || []).filter(
    (r: any) => r.status === "FAILED" || (r.error_msg && r.error_msg.trim())
  )
);

function shortId(id: string) {
  return (id || "").slice(0, 8);
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
}

function firstErrorLine(msg?: string | null): string {
  const txt = (msg || "").trim();
  if (!txt) return "执行失败，未上报具体原因";
  return txt.split(/\r?\n/)[0];
}

function toFailureItem(r: any): FailureReasonItem {
  return {
    run_id: r.run_id,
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

function goBack() {
  if (window.history.state?.back) {
    router.back();
  } else {
    router.push("/tasks");
  }
}

function extractFilename(disposition: string | undefined, fallback: string): string {
  if (!disposition) return fallback;
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch {
      return fallback;
    }
  }
  const asciiMatch = /filename="?([^";]+)"?/i.exec(disposition);
  return asciiMatch?.[1] || fallback;
}

async function downloadReport(format: "html" | "zip" | "json" = "html") {
  downloading.value = true;
  try {
    const resp = await http.get(`/tasks/${taskId}/report/download`, {
      params: { format },
      responseType: "blob",
    });
    const fallbackName = `稳定性压测报告_${taskId}.${format}`;
    const filename = extractFilename(resp.headers["content-disposition"], fallbackName);
    const blobUrl = URL.createObjectURL(new Blob([resp.data]));
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(blobUrl);
    ElMessage.success(`报告已开始下载：${filename}`);
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "报告下载失败");
  } finally {
    downloading.value = false;
  }
}

function markReportSeen(data: any) {
  const summary = data?.summary || {};
  const runs: any[] = Array.isArray(data?.device_runs) ? data.device_runs : [];
  const issueCount =
    (summary.total_crash || 0) + (summary.total_anr || 0) + (summary.total_native_crash || 0);
  const hasFailure =
    (summary.failed_devices || 0) > 0 ||
    taskAlerts.hasTaskFailure({ status: data?.task?.status, runs });
  taskAlerts.markTaskSeen(taskId, issueCount, hasFailure);
}

onMounted(async () => {
  const { data } = await http.get(`/tasks/${taskId}/report`);
  report.value = data;
  markReportSeen(data);
});
</script>

<style scoped>
.mh-report {
  min-width: 0;
}

.mh-report-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.mh-report-heading {
  min-width: 0;
}

.mh-report-title {
  margin: 0;
  font-size: 27px;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.25;
  color: var(--ink);
}

.mh-report-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 8px;
  font-size: 15.5px;
  color: var(--ink-3);
}

.mh-report-meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.mh-report-meta-item .mono {
  color: var(--ink-2);
}

.mh-download-label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.mh-report-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mh-report-banner {
  margin-bottom: 0;
}

/* Unboxed six-column report strip */
.mh-report-strip {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 4px;
  overflow: hidden;
}

.mh-report-cell {
  padding: 9px 12px;
  border-right: 1px solid var(--rule);
  min-width: 0;
}

.mh-report-cell:last-child {
  border-right: none;
}

.mh-report-k {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  font-size: 15px;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-report-k .mono {
  font-size: 13px;
  letter-spacing: 0.03em;
}

.mh-report-k .is-ok {
  color: var(--ok);
}
.mh-report-k .is-warn {
  color: var(--warn);
}
.mh-report-k .is-crit {
  color: var(--crit);
}

.mh-report-v {
  margin-top: 6px;
  font-size: 31px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.1;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.mh-report-v.is-ok {
  color: var(--ok);
}
.mh-report-v.is-warn {
  color: var(--warn);
}
.mh-report-v.is-crit {
  color: var(--crit);
}
.mh-report-v.is-dispatch {
  color: var(--dispatch);
}

.mh-cell-strong {
  font-weight: 600;
  color: var(--ink);
}

.mh-cell-sub {
  font-size: 14.5px;
  color: var(--ink-3);
}

.mh-chip-list {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.mh-stamp-wrap {
  cursor: pointer;
}

.mh-row-actions {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.mh-danger-text {
  color: var(--crit) !important;
}

.mh-log-link {
  font-size: 15.5px;
  font-weight: 600;
  color: var(--dispatch);
  text-decoration: none;
}

.mh-log-link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.mh-other-issues-wrap {
  padding: 0;
  background: var(--surface-tint);
}

.mh-nested-issue-table :deep(.el-table__inner-wrapper::before) {
  display: none;
}

.mh-other-chip-btn {
  cursor: pointer;
}

.mh-pkg-link {
  padding: 0;
  border: 0;
  background: none;
  font-size: 14.5px;
  color: var(--dispatch);
  cursor: pointer;
  text-align: left;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.mh-pkg-link:hover {
  opacity: 0.85;
}

.mh-report-loading {
  padding: 30px 0;
  font-size: 15px;
  letter-spacing: 0.06em;
  color: var(--ink-3);
}

@media (max-width: 1100px) {
  .mh-report-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .mh-report-cell:nth-child(3n) {
    border-right: none;
  }
  .mh-report-cell:nth-child(-n + 3) {
    border-bottom: 1px solid var(--rule);
  }
}

@media (max-width: 640px) {
  .mh-report-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .mh-report-cell:nth-child(3n) {
    border-right: 1px solid var(--rule);
  }
  .mh-report-cell:nth-child(2n),
  .mh-report-cell:last-child {
    border-right: none;
  }
  .mh-report-cell:nth-child(-n + 4) {
    border-bottom: 1px solid var(--rule);
  }
}
</style>
