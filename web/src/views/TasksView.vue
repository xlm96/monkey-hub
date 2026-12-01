<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">压测任务列表</h2>
        <p class="page-subtitle">查看所有历史与运行中的多机压测批次，支持按时间、设备 SN、包名与异常情况筛选</p>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="load" :loading="loading">刷新</el-button>
        <el-button type="primary" @click="$router.push('/tasks/create')">新建压测任务</el-button>
      </div>
    </div>

    <el-card shadow="never" style="margin-bottom: 16px">
      <div class="filter-bar">
        <div class="time-picker-wrap">
          <el-date-picker
            v-model="filters.timeRange"
            class="time-range-picker"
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
          style="width: 190px"
          @keyup.enter="load"
          @clear="load"
        />
        <el-input
          v-model="filters.packageName"
          placeholder="按应用包名筛选（支持模糊搜索）"
          clearable
          style="width: 220px"
          @keyup.enter="load"
          @clear="load"
        />
        <el-select
          v-model="filters.hasIssue"
          placeholder="有无异常"
          style="width: 150px"
          @change="load"
        >
          <el-option label="全部任务" value="all" />
          <el-option label="有异常" value="true" />
          <el-option label="无异常" value="false" />
        </el-select>
        <el-button type="primary" @click="load" :loading="loading">查询</el-button>
        <el-button @click="resetFilters">重置</el-button>
      </div>
    </el-card>

    <el-card shadow="never">
      <el-table :data="tasks" v-loading="loading">
        <el-table-column prop="name" label="任务名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <div style="display: flex; align-items: center; gap: 6px">
              <el-tag v-if="row.trigger_type === 'cron'" size="small" type="info" effect="plain">定时</el-tag>
              <span>{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="压测时长" min-width="160">
          <template #default="{ row }">
            <span class="mono">{{ formatDuration(row.duration_sec) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="package_name" label="包名" min-width="160" show-overflow-tooltip>
          <template #default="{ row }"><span class="mono">{{ row.package_name || "整机" }}</span></template>
        </el-table-column>
        <el-table-column label="设备序列号 (SN)" min-width="160">
          <template #default="{ row }">
            <template v-if="row.device_serials && row.device_serials.length > 0">
              <div class="sn-list">
                <el-tag
                  v-for="sn in row.device_serials.slice(0, 2)"
                  :key="sn"
                  size="small"
                  effect="plain"
                  class="mono"
                >
                  {{ sn }}
                </el-tag>
                <el-tooltip
                  v-if="row.device_serials.length > 2"
                  :content="row.device_serials.join(', ')"
                  placement="top"
                >
                  <el-tag size="small" type="info" effect="plain">
                    +{{ row.device_serials.length - 2 }}
                  </el-tag>
                </el-tooltip>
              </div>
            </template>
            <span v-else style="color: var(--text-muted)">-</span>
          </template>
        </el-table-column>
        <el-table-column prop="device_count" label="设备数" width="75" align="center" />
        <el-table-column label="异常统计" width="165">
          <template #default="{ row }">
            <template v-if="row.total_crash + row.total_anr + (row.total_native_crash || 0) === 0">
              <el-tag type="success" size="small" effect="plain">无异常</el-tag>
            </template>
            <template v-else>
              <el-tag v-if="row.total_crash > 0" type="danger" size="small" effect="plain" style="margin-right: 4px">
                Crash {{ row.total_crash }}
              </el-tag>
              <el-tag v-if="row.total_anr > 0" type="warning" size="small" effect="plain" style="margin-right: 4px">
                ANR {{ row.total_anr }}
              </el-tag>
              <el-tag v-if="row.total_native_crash > 0" type="danger" size="small" effect="dark">
                Native {{ row.total_native_crash }}
              </el-tag>
            </template>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="115">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_summary" :content="row.error_summary" placement="top">
              <el-tag :type="statusTagType(row.status)" size="small" style="cursor: pointer" @click="openFailureDialog(row)">
                {{ row.status }}
              </el-tag>
            </el-tooltip>
            <el-tag v-else :type="statusTagType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="215" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="$router.push(`/tasks/${row.id}`)">监控</el-button>
            <el-button link type="success" @click="$router.push(`/tasks/${row.id}/report`)">报告</el-button>
            <el-button
              v-if="row.status === 'FAILED' || row.status === 'PARTIAL_FAILED' || (row.failure_reasons && row.failure_reasons.length > 0)"
              link
              type="danger"
              @click="openFailureDialog(row)"
            >
              失败原因
            </el-button>
            <el-button
              v-if="row.status === 'RUNNING'"
              link
              type="danger"
              @click="stopTask(row.id)"
            >
              停止
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <FailureReasonDialog
      v-model="failureDialogVisible"
      :task-name="failureTaskName"
      :reasons="failureReasons"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";
import FailureReasonDialog, { type FailureReasonItem } from "@/components/FailureReasonDialog.vue";
import { formatDuration, statusTagType } from "@/types/monkey";

const loading = ref(false);
const tasks = ref<any[]>([]);

const failureDialogVisible = ref(false);
const failureTaskName = ref("");
const failureReasons = ref<FailureReasonItem[]>([]);

function openFailureDialog(row: any) {
  failureTaskName.value = row.name || "";
  failureReasons.value = row.failure_reasons || [];
  failureDialogVisible.value = true;
}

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

onMounted(async () => {
  await load();
  timer = window.setInterval(() => {
    if (tasks.value.some((t) => t.status === "RUNNING")) {
      load();
    }
  }, 5000);
});

onUnmounted(() => {
  if (timer) clearInterval(timer);
});
</script>

<style scoped>
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.time-picker-wrap {
  flex: 0 0 auto;
}
.time-picker-wrap :deep(.el-date-editor.el-input__wrapper) {
  flex-grow: 0;
  width: 220px;
  max-width: 220px;
  padding: 0 8px;
}
.time-picker-wrap :deep(.el-range-input) {
  width: 42%;
  font-size: 12.5px;
}
.time-picker-wrap :deep(.el-range-separator) {
  padding: 0 2px;
  flex: 0 0 auto;
}
.sn-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
}
</style>
