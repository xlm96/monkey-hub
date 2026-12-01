<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">
          稳定性压测报告<template v-if="report"> · {{ report.task.name }}</template>
        </h2>
        <p v-if="report" class="page-subtitle">
          状态：<el-tag :type="statusTagType(report.task.status)" size="small">{{ report.task.status }}</el-tag>
          · 压测时长：<span class="mono">{{ formatDuration(report.task.duration_sec) }}</span>
          · 包名：<span class="mono">{{ report.task.package_name || "整机" }}</span>
        </p>
      </div>
      <div style="display: flex; gap: 10px; align-items: center">
        <el-button @click="goBack">
          <el-icon><ArrowLeft /></el-icon>
          <span>返回上一级</span>
        </el-button>
        <el-button type="primary" plain @click="$router.push(`/tasks/${taskId}`)">查看任务监控</el-button>
        <el-dropdown
          v-if="report"
          split-button
          type="primary"
          :disabled="downloading"
          @click="downloadReport('html')"
          @command="(cmd: 'html' | 'zip' | 'json') => downloadReport(cmd)"
        >
          <span style="display: inline-flex; align-items: center; gap: 5px">
            <el-icon><Download /></el-icon>
            <span>{{ downloading ? "导出中..." : "下载报告" }}</span>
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

    <div v-if="report">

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
          <el-button size="small" type="danger" plain @click="openAllFailures">查看失败原因</el-button>
        </div>
      </template>
    </el-alert>

    <el-row :gutter="16" style="margin-bottom: 18px">
      <el-col :span="4">
        <el-card shadow="never"><div class="kpi-l">参测设备</div><div class="kpi-v">{{ report.summary.total_devices }}</div></el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never"><div class="kpi-l">正常完成</div><div class="kpi-v" style="color: #16a34a">{{ report.summary.completed_devices }}</div></el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never"><div class="kpi-l">Java Crash</div><div class="kpi-v" style="color: #dc2626">{{ report.summary.total_crash }}</div></el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never"><div class="kpi-l">ANR</div><div class="kpi-v" style="color: #d97706">{{ report.summary.total_anr }}</div></el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never"><div class="kpi-l">Native Crash</div><div class="kpi-v" style="color: #9333ea">{{ report.summary.total_native_crash }}</div></el-card>
      </el-col>
      <el-col :span="4">
        <el-card shadow="never"><div class="kpi-l">指纹归并问题数</div><div class="kpi-v" style="color: #2563eb">{{ report.summary.unique_issue_count }}</div></el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" style="margin-bottom: 18px">
      <template #header>性能监控曲线与异常联动 (CPU / 内存 PSS / 温度 / 电量)</template>
      <PerfChartsPanel :runs="report.device_runs" />
    </el-card>

    <el-card shadow="never" style="margin-bottom: 18px">
      <template #header>聚合异常问题列表 (按堆栈 MD5 指纹自动去重)</template>
      <el-table :data="report.aggregated_issues" v-if="report.aggregated_issues.length > 0">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div style="padding: 10px 18px">
              <div style="font-weight: 600; margin-bottom: 6px">异常堆栈</div>
              <pre class="trace-box">{{ row.sample_stack_trace }}</pre>
              <div v-if="row.sample_screenshot_url" style="margin-top: 12px">
                <div style="font-weight: 600; margin-bottom: 6px">崩时现场截图</div>
                <img
                  :src="`${row.sample_screenshot_url}?token=${encodeURIComponent(token)}`"
                  alt="crash screenshot"
                  style="max-height: 360px; border-radius: 8px; border: 1px solid var(--border-subtle)"
                />
              </div>
              <div style="font-weight: 600; margin: 12px 0 6px">Logcat 上下文</div>
              <pre class="trace-box">{{ row.sample_log_excerpt }}</pre>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="issue_type" label="类型" width="130">
          <template #default="{ row }">
            <el-tag :type="row.issue_type === 'ANR' ? 'warning' : 'danger'" size="small">{{ row.issue_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="count" label="发生次数" width="100" />
        <el-table-column prop="summary" label="异常摘要" min-width="260" />
        <el-table-column label="影响设备" min-width="170">
          <template #default="{ row }">
            <el-tag v-for="s in row.affected_devices" :key="s" size="small" effect="plain" style="margin-right: 4px">{{ s }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="fingerprint" label="指纹" width="150">
          <template #default="{ row }"><span class="mono">{{ row.fingerprint }}</span></template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="本次压测未捕获到 Crash 或 ANR，表现稳定" />
    </el-card>

    <el-card shadow="never">
      <template #header>单设备执行明细与日志下载</template>
      <el-table :data="report.device_runs">
        <el-table-column prop="device_serial" label="设备 Serial" min-width="150">
          <template #default="{ row }"><span class="mono">{{ row.device_serial }}</span></template>
        </el-table-column>
        <el-table-column prop="device_model" label="机型" min-width="140" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tooltip v-if="row.error_msg" :content="firstErrorLine(row.error_msg)" placement="top">
              <el-tag :type="statusTagType(row.status)" size="small" style="cursor: pointer" @click="openRunFailure(row)">
                {{ row.status }}
              </el-tag>
            </el-tooltip>
            <el-tag v-else :type="statusTagType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="110">
          <template #default="{ row }">{{ formatDuration(row.duration_sec) }}</template>
        </el-table-column>
        <el-table-column label="复现 Seed" width="140">
          <template #default="{ row }">
            <span class="mono">{{ row.seed_used }}</span>
          </template>
        </el-table-column>
        <el-table-column label="Crash / ANR / Native" width="160">
          <template #default="{ row }">{{ row.crash_count }} / {{ row.anr_count }} / {{ row.native_crash_count }}</template>
        </el-table-column>
        <el-table-column label="平均CPU / 峰值PSS / 最高温" min-width="190">
          <template #default="{ row }">
            <span class="mono" style="font-size: 12px">
              {{ row.perf_summary?.avg_cpu_pct ?? "-" }}% /
              {{ row.perf_summary?.max_pss_mb ?? "-" }} MB /
              {{ row.perf_summary?.max_temp_c ?? "-" }} ℃
            </span>
          </template>
        </el-table-column>
        <el-table-column label="原始日志与诊断" width="235" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'FAILED' || row.error_msg"
              link
              type="danger"
              style="margin-right: 8px"
              @click="openRunFailure(row)"
            >
              失败原因
            </el-button>
            <a
              v-if="row.has_monkey_log"
              :href="`/api/files/runs/${row.run_id}/logs/monkey?token=${encodeURIComponent(token)}`"
              target="_blank"
              style="margin-right: 10px"
            >
              Monkey日志
            </a>
            <a
              v-if="row.has_logcat_log"
              :href="`/api/files/runs/${row.run_id}/logs/logcat?token=${encodeURIComponent(token)}`"
              target="_blank"
            >
              Logcat日志
            </a>
            <span v-if="!row.has_monkey_log && !row.has_logcat_log && !row.error_msg && row.status !== 'FAILED'" style="color: var(--text-muted)">暂无</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
    </div>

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
import { ElMessage } from "element-plus";
import { http, TOKEN_KEY } from "@/api/http";
import FailureReasonDialog, { type FailureReasonItem } from "@/components/FailureReasonDialog.vue";
import PerfChartsPanel from "@/components/PerfChartsPanel.vue";
import { formatDuration, statusTagType } from "@/types/monkey";

const route = useRoute();
const router = useRouter();
const taskId = route.params.id as string;
const token = localStorage.getItem(TOKEN_KEY) || "";
const report = ref<any>(null);
const downloading = ref(false);

const failureDialogVisible = ref(false);
const failureReasons = ref<FailureReasonItem[]>([]);

const failedRuns = computed(() =>
  (report.value?.device_runs || []).filter(
    (r: any) => r.status === "FAILED" || (r.error_msg && r.error_msg.trim())
  )
);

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

onMounted(async () => {
  const { data } = await http.get(`/tasks/${taskId}/report`);
  report.value = data;
});
</script>

<style scoped>
.kpi-l {
  font-size: 12.5px;
  color: var(--text-muted);
  margin-bottom: 6px;
}
.kpi-v {
  font-size: 24px;
  font-weight: 700;
}
.trace-box {
  background: #0f172a;
  color: #e2e8f0;
  padding: 10px 12px;
  border-radius: 6px;
  font-size: 12px;
  max-height: 280px;
  overflow: auto;
  margin: 0;
}
</style>
