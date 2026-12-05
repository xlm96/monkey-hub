import { defineStore } from "pinia";
import { computed, reactive, ref } from "vue";

/** localStorage 中记录每个任务「已查看异常快照」的键。 */
export const TASK_ALERT_STORAGE_KEY = "monkeyhub-seen-task-issues";
/** 最多保留的已读任务条数，避免记录无限增长。 */
export const TASK_ALERT_MAX_ENTRIES = 200;

/**
 * 已读签名：记录用户查看任务时该任务的异常数量与失败标记。
 * 只存布尔值会导致运行中的任务新增 Crash 后无法再次提醒；
 * 存数量可让「异常数增长」重新触发红点。
 */
export interface TaskIssueSignature {
  issueCount: number;
  hasFailure: boolean;
}

export interface TaskIssueRun {
  status?: string | null;
  error_msg?: string | null;
  crash_count?: number | null;
  anr_count?: number | null;
  native_crash_count?: number | null;
}

/** 兼容任务列表行（含 total_* 与失败字段）、任务详情（含 runs）等数据形状。 */
export interface TaskIssueSource {
  id?: string | null;
  status?: string | null;
  total_crash?: number | null;
  total_anr?: number | null;
  total_native_crash?: number | null;
  failure_reasons?: unknown[] | null;
  error_summary?: string | null;
  runs?: TaskIssueRun[] | null;
}

type SeenMap = Record<string, TaskIssueSignature>;

function toCount(value: unknown): number {
  const num = Number(value);
  return Number.isFinite(num) && num > 0 ? Math.floor(num) : 0;
}

function readSeenMap(): SeenMap {
  try {
    const raw = localStorage.getItem(TASK_ALERT_STORAGE_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const map: SeenMap = {};
    for (const [taskId, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (!taskId || !value || typeof value !== "object") continue;
      const record = value as Record<string, unknown>;
      map[taskId] = {
        issueCount: toCount(record.issueCount),
        hasFailure: record.hasFailure === true,
      };
    }
    return map;
  } catch {
    return {};
  }
}

function persistSeenMap(map: SeenMap) {
  try {
    localStorage.setItem(TASK_ALERT_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // localStorage 不可用（隐私模式 / 配额受限）时仅保留内存状态
  }
}

/** 任务异常总数：优先使用列表接口的 total_*，详情接口无汇总时改为累加 runs。 */
export function getTaskIssueCount(task: TaskIssueSource | null | undefined): number {
  if (!task) return 0;
  const hasTotals =
    task.total_crash != null || task.total_anr != null || task.total_native_crash != null;
  if (hasTotals) {
    return toCount(task.total_crash) + toCount(task.total_anr) + toCount(task.total_native_crash);
  }
  if (Array.isArray(task.runs)) {
    return task.runs.reduce(
      (sum, run) =>
        sum + toCount(run.crash_count) + toCount(run.anr_count) + toCount(run.native_crash_count),
      0
    );
  }
  return 0;
}

/** 任务是否存在失败异常（任务级失败、失败原因 / 错误摘要，或任务详情中的失败 run）。 */
export function hasTaskFailure(task: TaskIssueSource | null | undefined): boolean {
  if (!task) return false;
  if (task.status === "FAILED" || task.status === "PARTIAL_FAILED") return true;
  if (Array.isArray(task.failure_reasons) && task.failure_reasons.length > 0) return true;
  if (task.error_summary) return true;
  if (Array.isArray(task.runs)) {
    return task.runs.some(
      (run) => run.status === "FAILED" || Boolean(run.error_msg && run.error_msg.trim())
    );
  }
  return false;
}

export const useTaskAlertsStore = defineStore("taskAlerts", () => {
  const seen = reactive<SeenMap>(readSeenMap());

  /**
   * 当前所有存在异常（Crash / ANR / Native Crash 或失败）的任务快照。
   * 由任务列表页与全局布局在拉取完整任务列表后写入，侧边栏据此统计未读异常报告数。
   */
  const issueTasks = ref<TaskIssueSource[]>([]);

  /** 只保留判断未读异常所需字段，避免把整行任务数据长期留在内存中。 */
  function toIssueSnapshot(task: TaskIssueSource): TaskIssueSource {
    return {
      id: task.id,
      status: task.status,
      total_crash: task.total_crash,
      total_anr: task.total_anr,
      total_native_crash: task.total_native_crash,
      failure_reasons: task.failure_reasons,
      error_summary: task.error_summary,
    };
  }

  /** 用完整任务列表刷新异常任务快照（无异常的任务不会保留）。 */
  function syncTasks(tasks: TaskIssueSource[]) {
    const next: TaskIssueSource[] = [];
    const ids = new Set<string>();
    for (const task of tasks) {
      if (!task?.id || ids.has(task.id)) continue;
      if (getTaskIssueCount(task) === 0 && !hasTaskFailure(task)) continue;
      ids.add(task.id);
      next.push(toIssueSnapshot(task));
    }
    issueTasks.value = next;
  }

  /** 当前任务是否有未查看的异常（数量增长或新增失败）。 */
  function hasUnreadIssue(task: TaskIssueSource | null | undefined): boolean {
    if (!task || !task.id) return false;
    const issueCount = getTaskIssueCount(task);
    const failure = hasTaskFailure(task);
    if (issueCount === 0 && !failure) return false;
    const record = seen[task.id];
    return issueCount > (record?.issueCount ?? 0) || (failure && !record?.hasFailure);
  }

  /** 未查看异常数，用于红点悬停提示。 */
  function getUnreadIssueCount(task: TaskIssueSource | null | undefined): number {
    if (!task || !task.id) return 0;
    const issueCount = getTaskIssueCount(task);
    const record = seen[task.id];
    const unreadIssues = Math.max(0, issueCount - (record?.issueCount ?? 0));
    const unreadFailure = hasTaskFailure(task) && !record?.hasFailure ? 1 : 0;
    return unreadIssues + unreadFailure;
  }

  /**
   * 未读异常任务数：存在异常且尚未查看（或查看后异常数又增长/新增失败）的任务数量。
   * 已读状态变化（seen）与任务快照刷新（issueTasks）都会驱动侧边栏红点与徽标更新。
   */
  const unreadTaskCount = computed(
    () => issueTasks.value.filter((task) => hasUnreadIssue(task)).length
  );

  /**
   * 记录任务已读签名并持久化。
   * 同时把该键移到 Map 末尾，超过上限时从最久未更新的条目开始淘汰。
   */
  function markTaskSeen(
    taskId: string | null | undefined,
    issueCount: number,
    hasFailure: boolean
  ) {
    if (!taskId) return;
    const nextCount = toCount(issueCount);
    const nextFailure = Boolean(hasFailure);
    const prev = seen[taskId];
    // 查看无异常且从未记录过的任务无需写入，避免挤占 LRU 配额导致历史异常红点重新出现。
    if (!prev && nextCount === 0 && !nextFailure) return;
    // 与已有记录单调合并，保证已读值不会因数据波动而回退。
    const merged: TaskIssueSignature = {
      issueCount: Math.max(prev?.issueCount ?? 0, nextCount),
      hasFailure: Boolean(prev?.hasFailure || nextFailure),
    };
    if (
      prev &&
      prev.issueCount === merged.issueCount &&
      prev.hasFailure === merged.hasFailure
    ) {
      return;
    }
    delete seen[taskId];
    seen[taskId] = merged;
    const ids = Object.keys(seen);
    const overflow = ids.length - TASK_ALERT_MAX_ENTRIES;
    for (let i = 0; i < overflow; i += 1) {
      delete seen[ids[i]];
    }
    persistSeenMap({ ...seen });
  }

  /** 从任务对象读取签名并标记已读。 */
  function markTaskSeenFromTask(task: TaskIssueSource | null | undefined) {
    if (!task?.id) return;
    markTaskSeen(task.id, getTaskIssueCount(task), hasTaskFailure(task));
  }

  /** 任务被删除后清理本地已读记录与快照。 */
  function removeTasks(taskIds: string[]) {
    const idSet = new Set(taskIds.filter(Boolean));
    if (idSet.size === 0) return;
    let changed = false;
    for (const id of idSet) {
      if (seen[id]) {
        delete seen[id];
        changed = true;
      }
    }
    if (changed) {
      persistSeenMap({ ...seen });
    }
    issueTasks.value = issueTasks.value.filter((t) => !t.id || !idSet.has(t.id));
  }

  return {
    seen,
    issueTasks,
    unreadTaskCount,
    syncTasks,
    getTaskIssueCount,
    hasTaskFailure,
    hasUnreadIssue,
    getUnreadIssueCount,
    markTaskSeen,
    markTaskSeenFromTask,
    removeTasks,
  };
});
