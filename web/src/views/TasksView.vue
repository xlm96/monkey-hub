<template>
  <div class="mh-tasks">
    <PageIntro
      description="查看所有历史与运行中的多机压测批次，支持按时间、设备 SN、包名与异常情况筛选；运行中的批次每 5 秒自动同步。"
    >
      <button type="button" class="mh-btn" :disabled="loading" @click="load">
        {{ loading ? "同步中…" : "刷新" }}
      </button>
      <button type="button" class="mh-btn is-primary" @click="$router.push('/tasks/create')">
        新建压测任务
      </button>
    </PageIntro>

    <section class="mh-panel mh-filter-panel">
      <div class="mh-filter-bar">
        <div class="mh-time-wrap">
          <el-date-picker
            v-model="filters.timeRange"
            type="datetimerange"
            format="MM-DD HH:mm"
            range-separator="至"
            start-placeholder="开始时间"
            end-placeholder="结束时间"
            :shortcuts="timeShortcuts"
            clearable
            @change="load"
          />
        </div>
        <el-input
          v-model="filters.deviceSerial"
          placeholder="按设备 SN 筛选"
          clearable
          class="mh-filter-sn"
          @keyup.enter="load"
          @clear="load"
        />
        <el-input
          v-model="filters.packageName"
          placeholder="按应用包名筛选（模糊）"
          clearable
          class="mh-filter-pkg"
          @keyup.enter="load"
          @clear="load"
        />
        <el-select v-model="filters.hasIssue" class="mh-filter-issue" @change="load">
          <el-option label="全部任务" value="all" />
          <el-option label="有异常" value="true" />
          <el-option label="无异常" value="false" />
        </el-select>
        <button type="button" class="mh-btn" :disabled="loading" @click="load">查询</button>
        <button type="button" class="mh-btn is-ghost" @click="resetFilters">重置</button>
      </div>
    </section>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span>压测任务 · RUNS ({{ tasks.length }})</span>
        <div v-if="selectedTasks.length > 0" class="mh-batch-actions">
          <span class="mh-batch-count mono">已选 {{ selectedTasks.length }} 项</span>
          <button type="button" class="mh-btn is-sm" @click="markSelectedRead">
            已读
          </button>
          <el-dropdown
            split-button
            size="small"
            :disabled="batchDownloading"
            @click="downloadSelectedReports('html')"
            @command="(cmd: 'html' | 'zip' | 'json') => downloadSelectedReports(cmd)"
          >
            <span>{{ batchDownloading ? "导出中…" : "下载" }}</span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="html">下载 HTML 报告 (.html)</el-dropdown-item>
                <el-dropdown-item command="zip">下载完整归档 (.zip)</el-dropdown-item>
                <el-dropdown-item command="json">下载 JSON 数据 (.json)</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <button
            type="button"
            class="mh-btn is-sm is-danger"
            :disabled="batchDeleting"
            @click="deleteSelectedTasks"
          >
            {{ batchDeleting ? "删除中…" : "删除" }}
          </button>
          <button type="button" class="mh-btn is-sm is-ghost" @click="clearSelection">
            取消
          </button>
        </div>
        <span v-else class="mh-head-meta mono">
          {{ runningCount }} RUNNING · {{ issueTaskCount }} WITH ISSUES
        </span>
      </div>

      <el-table
        ref="tableRef"
        :data="tasks"
        row-key="id"
        v-loading="loading"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="46" :reserve-selection="true" />
        <el-table-column label="任务名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="mh-task-cell">
              <span
                v-if="taskAlerts.hasUnreadIssue(row)"
                class="mh-task-alert-dot"
                :title="taskAlertTitle(row)"
                aria-label="存在未查看异常"
              />
              <span v-if="row.trigger_type === 'cron'" class="mh-chip mono">CRON</span>
              <button type="button" class="mh-task-link" @click="openReport(row)">
                {{ row.name }}
              </button>
            </div>
            <div class="mh-cell-sub mono">{{ shortId(row.id) }} · {{ row.engine_type }}</div>
          </template>
        </el-table-column>
        <el-table-column label="所属用户" width="112" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ row.created_by || "—" }}</span>
          </template>
        </el-table-column>
        <el-table-column label="压测包名" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ row.package_name || "整机" }}</span>
          </template>
        </el-table-column>
        <el-table-column label="设备序列号 (SN)" min-width="175">
          <template #default="{ row }">
            <span v-if="row.device_serials && row.device_serials.length" class="mh-chip-list">
              <span
                v-for="sn in row.device_serials.slice(0, 2)"
                :key="sn"
                class="mh-chip mono"
                :title="sn"
              >
                {{ sn }}
              </span>
              <el-tooltip
                v-if="row.device_serials.length > 2"
                :content="row.device_serials.join(', ')"
                placement="top"
              >
                <span class="mh-chip mono">+{{ row.device_serials.length - 2 }}</span>
              </el-tooltip>
            </span>
            <span v-else class="mh-muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="压测时长" width="104">
          <template #default="{ row }">
            <span class="mono mh-dur">{{ formatDuration(row.duration_sec) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="156">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ new Date(row.created_at).toLocaleString() }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="device_count" label="设备" width="64" align="center">
          <template #default="{ row }"><span class="mono">{{ row.device_count }}</span></template>
        </el-table-column>
        <el-table-column label="状态 / 异常" width="200">
          <template #default="{ row }">
            <div class="mh-status-stack">
              <el-tooltip v-if="row.error_summary" :content="row.error_summary" placement="top">
                <span class="mh-stamp-wrap" @click="openFailureDialog(row)">
                  <StatusStamp :status="row.status" />
                </span>
              </el-tooltip>
              <StatusStamp v-else :status="row.status" />
              <span v-if="row.total_crash > 0" class="mh-stamp is-crit">CRASH {{ row.total_crash }}</span>
              <span v-if="row.total_anr > 0" class="mh-stamp is-warn">ANR {{ row.total_anr }}</span>
              <span v-if="row.total_native_crash > 0" class="mh-stamp is-crit">
                NATIVE {{ row.total_native_crash }}
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="206" fixed="right">
          <template #default="{ row }">
            <span class="mh-row-actions">
              <button type="button" class="mh-btn is-sm is-ghost" @click="openMonitor(row)">
                监控
              </button>
              <button type="button" class="mh-btn is-sm is-ghost" @click="openReport(row)">
                报告
              </button>
              <button
                v-if="hasFailure(row)"
                type="button"
                class="mh-btn is-sm is-ghost mh-danger-text"
                @click="openFailureDialog(row)"
              >
                失败原因
              </button>
              <button
                v-if="row.status === 'RUNNING'"
                type="button"
                class="mh-btn is-sm is-ghost mh-danger-text"
                @click="stopTask(row.id)"
              >
                停止
              </button>
            </span>
          </template>
        </el-table-column>
        <template #empty>
          <div class="mh-empty">
            <div><strong>暂无匹配的压测任务</strong></div>
            <div>调整筛选条件，或新建一次多机压测。</div>
          </div>
        </template>
      </el-table>
    </section>

    <FailureReasonDialog
      v-model="failureDialogVisible"
      :task-name="failureTaskName"
      :reasons="failureReasons"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, ElMessageBox, type TableInstance } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
import StatusStamp from "@/components/StatusStamp.vue";
import FailureReasonDialog, {
  type FailureReasonItem,
} from "@/components/FailureReasonDialog.vue";
import { useTaskAlertsStore } from "@/stores/taskAlerts";
import { formatDuration } from "@/types/monkey";

const router = useRouter();
const taskAlerts = useTaskAlertsStore();
const loading = ref(false);
const tasks = ref<any[]>([]);
const tableRef = ref<TableInstance>();
const selectedTasks = ref<any[]>([]);
const batchDownloading = ref(false);
const batchDeleting = ref(false);

const failureDialogVisible = ref(false);
const failureTaskName = ref("");
const failureReasons = ref<FailureReasonItem[]>([]);

const runningCount = computed(() => tasks.value.filter((t) => t.status === "RUNNING").length);
const issueTaskCount = computed(
  () =>
    tasks.value.filter(
      (t) => (t.total_crash || 0) + (t.total_anr || 0) + (t.total_native_crash || 0) > 0
    ).length
);

const filters = reactive<{
  timeRange: [Date, Date] | null;
  deviceSerial: string;
  packageName: string;
  hasIssue: "all" | "true" | "false";
}>({
  timeRange: null,
  deviceSerial: "",
  packageName: "",
  hasIssue: "all",
});

const timeShortcuts = [
  {
    text: "今天",
    value: () => {
      const start = new Date();
      start.setHours(0, 0, 0, 0);
      return [start, new Date()];
    },
  },
  {
    text: "最近 24 小时",
    value: () => {
      const end = new Date();
      const start = new Date(end.getTime() - 24 * 3600 * 1000);
      return [start, end];
    },
  },
  {
    text: "最近 7 天",
    value: () => {
      const end = new Date();
      const start = new Date(end.getTime() - 7 * 24 * 3600 * 1000);
      return [start, end];
    },
  },
  {
    text: "最近 30 天",
    value: () => {
      const end = new Date();
      const start = new Date(end.getTime() - 30 * 24 * 3600 * 1000);
      return [start, end];
    },
  },
];

function shortId(id: string) {
  return (id || "").slice(0, 8);
}

function hasFailure(row: any) {
  return (
    row.status === "FAILED" ||
    row.status === "PARTIAL_FAILED" ||
    (row.failure_reasons && row.failure_reasons.length > 0)
  );
}

function openFailureDialog(row: any) {
  failureTaskName.value = row.name || "";
  failureReasons.value = row.failure_reasons || [];
  failureDialogVisible.value = true;
}

function taskAlertTitle(row: any) {
  return `存在 ${taskAlerts.getUnreadIssueCount(row)} 条未查看异常，点击任务名称查看报告`;
}

function markRowSeen(row: any) {
  taskAlerts.markTaskSeenFromTask(row);
}

function openReport(row: any) {
  markRowSeen(row);
  router.push(`/tasks/${row.id}/report`);
}

function openMonitor(row: any) {
  markRowSeen(row);
  router.push(`/tasks/${row.id}`);
}

function onSelectionChange(rows: any[]) {
  selectedTasks.value = rows;
}

function clearSelection() {
  tableRef.value?.clearSelection();
  selectedTasks.value = [];
}

function markSelectedRead() {
  if (selectedTasks.value.length === 0) return;
  let unreadHit = 0;
  for (const row of selectedTasks.value) {
    if (taskAlerts.hasUnreadIssue(row)) {
      unreadHit += 1;
    }
    taskAlerts.markTaskSeenFromTask(row);
  }
  clearSelection();
  ElMessage.success(
    unreadHit > 0 ? `已将 ${unreadHit} 个异常任务标记为已读` : "所选任务已标记为已读"
  );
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

async function downloadSelectedReports(format: "html" | "zip" | "json" = "html") {
  if (selectedTasks.value.length === 0 || batchDownloading.value) return;
  batchDownloading.value = true;
  try {
    const taskIds = selectedTasks.value.map((t) => t.id);
    const resp =
      taskIds.length === 1
        ? await http.get(`/tasks/${taskIds[0]}/report/download`, {
            params: { format },
            responseType: "blob",
          })
        : await http.post(
            "/tasks/batch-download",
            { task_ids: taskIds, format },
            { responseType: "blob" }
          );
    const fallbackName =
      taskIds.length === 1
        ? `稳定性压测报告_${taskIds[0]}.${format}`
        : `稳定性压测报告批量导出.zip`;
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
    ElMessage.error(err?.response?.data?.detail || "批量下载报告失败");
  } finally {
    batchDownloading.value = false;
  }
}

async function deleteSelectedTasks() {
  if (selectedTasks.value.length === 0 || batchDeleting.value) return;
  const running = selectedTasks.value.filter((t) => t.status === "RUNNING");
  if (running.length > 0) {
    ElMessage.warning(`所选任务中包含 ${running.length} 个运行中的任务，请先停止后再删除`);
    return;
  }
  const count = selectedTasks.value.length;
  try {
    await ElMessageBox.confirm(
      `确定删除已选中的 ${count} 个压测任务吗？删除后将同时清理关联的日志与截图，且不可恢复。`,
      "确认删除",
      {
        type: "warning",
        confirmButtonText: "确认删除",
        cancelButtonText: "取消",
        confirmButtonClass: "el-button--danger",
      }
    );
  } catch {
    return;
  }

  batchDeleting.value = true;
  try {
    const taskIds = selectedTasks.value.map((t) => t.id);
    const { data } = await http.post("/tasks/batch-delete", { task_ids: taskIds });
    taskAlerts.removeTasks(data?.deleted_ids || taskIds);
    clearSelection();
    await load();
    ElMessage.success(`已删除 ${data?.deleted_count ?? count} 个压测任务`);
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "删除压测任务失败");
  } finally {
    batchDeleting.value = false;
  }
}

/** 只有无任何筛选条件时拿到的才是完整任务列表，才能用于同步侧边栏未读统计。 */
function hasNoFilters() {
  return (
    filters.timeRange === null &&
    !filters.deviceSerial.trim() &&
    !filters.packageName.trim() &&
    filters.hasIssue === "all"
  );
}

async function load() {
  loading.value = true;
  try {
    const params: Record<string, string> = {};
    if (filters.deviceSerial.trim()) {
      params.device_serial = filters.deviceSerial.trim();
    }
    if (filters.packageName.trim()) {
      params.package_name = filters.packageName.trim();
    }
    if (filters.hasIssue === "true" || filters.hasIssue === "false") {
      params.has_issue = filters.hasIssue;
    }
    if (filters.timeRange && filters.timeRange.length === 2) {
      params.start_time = filters.timeRange[0].toISOString();
      params.end_time = filters.timeRange[1].toISOString();
    }
    const { data } = await http.get("/tasks", { params });
    tasks.value = data;
    // 完整列表与侧边栏共享同一份异常任务快照，保持红点与未读数实时一致。
    if (hasNoFilters() && Array.isArray(data)) {
      taskAlerts.syncTasks(data);
    }
  } finally {
    loading.value = false;
  }
}

function resetFilters() {
  filters.timeRange = null;
  filters.deviceSerial = "";
  filters.packageName = "";
  filters.hasIssue = "all";
  load();
}

async function stopTask(id: string) {
  await http.post(`/tasks/${id}/stop`);
  ElMessage.success("已发送停止指令");
  await load();
}

let timer: number | undefined;
let disposed = false;

onMounted(async () => {
  await load();
  if (disposed) return;
  timer = window.setInterval(() => {
    if (tasks.value.some((t) => t.status === "RUNNING")) {
      load();
    }
  }, 5000);
});

onUnmounted(() => {
  disposed = true;
  if (timer) clearInterval(timer);
});
</script>

<style scoped>
.mh-tasks {
  min-width: 0;
}

.mh-filter-panel {
  margin-bottom: 12px;
  padding: 10px 12px;
  background: var(--surface);
}

.mh-filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.mh-time-wrap :deep(.el-date-editor.el-input__wrapper) {
  width: 340px;
  flex-grow: 0;
  padding: 0 10px;
}

.mh-time-wrap :deep(.el-range-input) {
  width: 42%;
  font-size: 17px;
}

.mh-time-wrap :deep(.el-range-separator) {
  padding: 0 3px;
  flex: 0 0 auto;
  font-size: 15.5px;
}

.mh-filter-sn {
  width: 240px;
}

.mh-filter-pkg {
  width: 290px;
}

.mh-filter-issue {
  width: 190px;
}

.mh-task-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.mh-task-alert-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 999px;
  background: #e0524c;
}

.mh-task-link {
  min-width: 0;
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  font-weight: 600;
  color: var(--ink);
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  transition: color 140ms var(--ease-out);
}

.mh-task-link:hover {
  color: var(--dispatch);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.mh-task-link:focus-visible {
  outline: 2px solid var(--dispatch);
  outline-offset: 2px;
  border-radius: 2px;
}

.mh-cell-sub {
  margin-top: 2px;
  font-size: 14.5px;
  color: var(--ink-3);
}

.mh-dur {
  font-size: 16px;
  color: var(--ink-2);
  white-space: nowrap;
}

.mh-chip-list {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.mh-status-stack {
  display: flex;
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
  gap: 2px;
  flex-wrap: wrap;
}

.mh-danger-text {
  color: var(--crit) !important;
}

.mh-batch-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.mh-batch-count {
  font-size: 14.5px;
  color: var(--ink-2);
  margin-right: 2px;
}

@media (max-width: 760px) {
  .mh-time-wrap :deep(.el-date-editor.el-input__wrapper) {
    width: 200px;
  }
  .mh-filter-sn,
  .mh-filter-pkg {
    width: 100%;
  }
}
</style>
