<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">平台总览</h2>
        <p class="page-subtitle">实时查看宿主机节点、USB 真机池与稳定性压测任务</p>
      </div>
      <el-button type="primary" @click="$router.push('/tasks/create')">
        <el-icon><Plus /></el-icon>
        <span>新建多机压测任务</span>
      </el-button>
    </div>

    <el-row :gutter="16" style="margin-bottom: 18px">
      <el-col :span="6">
        <el-card shadow="never">
          <div class="kpi-label">在线宿主机节点</div>
          <div class="kpi-value">{{ summary.agents.online }} <span class="kpi-sub">/ {{ summary.agents.total }}</span></div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never">
          <div class="kpi-label">可用 / 压测中真机</div>
          <div class="kpi-value">
            <span style="color: #16a34a">{{ summary.devices.idle }}</span>
            <span class="kpi-sub"> 空闲 · {{ summary.devices.busy }} 压测中 / {{ summary.devices.total }}</span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never">
          <div class="kpi-label">运行中 / 总任务数</div>
          <div class="kpi-value">
            <span style="color: #2563eb">{{ summary.tasks.running }}</span>
            <span class="kpi-sub"> / {{ summary.tasks.total }}</span>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="never">
          <div class="kpi-label">累计捕获 Crash / ANR</div>
          <div class="kpi-value" style="color: #dc2626">{{ summary.issues.total }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never">
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>最近压测任务</span>
          <el-button link type="primary" @click="$router.push('/tasks')">查看全部</el-button>
        </div>
      </template>

      <el-table :data="summary.recent_tasks" v-loading="loading">
        <el-table-column prop="name" label="任务名称" min-width="160" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="压测时长" min-width="160">
          <template #default="{ row }">
            <span class="mono">{{ formatDuration(row.duration_sec) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="package_name" label="包名" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono">{{ row.package_name || "整机" }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="engine_type" label="引擎" width="120" />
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
        <el-table-column label="操作" width="205" fixed="right">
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
import { onMounted, reactive, ref } from "vue";
import { http } from "@/api/http";
import FailureReasonDialog, { type FailureReasonItem } from "@/components/FailureReasonDialog.vue";
import { formatDuration, statusTagType } from "@/types/monkey";

const loading = ref(false);
const failureDialogVisible = ref(false);
const failureTaskName = ref("");
const failureReasons = ref<FailureReasonItem[]>([]);

function openFailureDialog(row: any) {
  failureTaskName.value = row.name || "";
  failureReasons.value = row.failure_reasons || [];
  failureDialogVisible.value = true;
}
const summary = reactive({
  agents: { online: 0, total: 0 },
  devices: { idle: 0, busy: 0, total: 0 },
  tasks: { running: 0, total: 0 },
  issues: { total: 0 },
  recent_tasks: [] as any[],
});

async function load() {
  loading.value = true;
  try {
    const { data } = await http.get("/dashboard/summary");
    Object.assign(summary, data);
  } finally {
    loading.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.kpi-label {
  font-size: 13px;
  color: var(--text-muted);
  margin-bottom: 8px;
}
.kpi-value {
  font-size: 26px;
  font-weight: 700;
}
.kpi-sub {
  font-size: 13px;
  font-weight: 400;
  color: var(--text-muted);
}
</style>
