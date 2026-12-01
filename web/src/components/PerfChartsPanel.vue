<template>
  <div>
    <div v-if="runs.length > 1" class="perf-toolbar">
      <span style="font-size: 13px; color: var(--text-muted)">查看设备性能曲线：</span>
      <el-select v-model="selectedRunId" style="width: 280px" size="small">
        <el-option
          v-for="r in runs"
          :key="r.run_id"
          :label="`${r.device_serial}${r.device_model ? ' · ' + r.device_model : ''}`"
          :value="r.run_id"
        />
      </el-select>
    </div>

    <div v-if="currentSummary" class="perf-kpi-grid">
      <div class="perf-kpi">
        <div class="perf-kpi-l">采样点数</div>
        <div class="perf-kpi-v">{{ currentSummary.sample_count ?? 0 }}</div>
      </div>
      <div class="perf-kpi">
        <div class="perf-kpi-l">平均 / 峰值 CPU</div>
        <div class="perf-kpi-v">
          {{ fmtVal(currentSummary.avg_cpu_pct, "%") }} / {{ fmtVal(currentSummary.max_cpu_pct, "%") }}
        </div>
      </div>
      <div class="perf-kpi">
        <div class="perf-kpi-l">平均 / 峰值 PSS</div>
        <div class="perf-kpi-v">
          {{ fmtVal(currentSummary.avg_pss_mb, " MB") }} / {{ fmtVal(currentSummary.max_pss_mb, " MB") }}
        </div>
      </div>
      <div class="perf-kpi">
        <div class="perf-kpi-l">最高电池温度</div>
        <div
          class="perf-kpi-v"
          :style="{ color: (currentSummary.max_temp_c ?? 0) >= 45 ? '#dc2626' : '' }"
        >
          {{ fmtVal(currentSummary.max_temp_c, " ℃") }}
        </div>
      </div>
      <div class="perf-kpi">
        <div class="perf-kpi-l">最低剩余电量</div>
        <div class="perf-kpi-v">{{ fmtVal(currentSummary.min_battery_pct, "%") }}</div>
      </div>
    </div>

    <el-empty
      v-if="series.length === 0"
      description="暂无性能采样数据（可能未开启性能监控或压测刚启动）"
      :image-size="70"
    />

    <div v-else class="charts-stack">
      <div class="chart-card">
        <div class="chart-title">内存占用趋势 (PSS / Native Heap / Dalvik Heap, MB)</div>
        <div ref="memChartEl" class="chart-canvas" />
      </div>
      <div class="chart-card">
        <div class="chart-title">CPU 使用率趋势 (%)</div>
        <div ref="cpuChartEl" class="chart-canvas" />
      </div>
      <div class="chart-card">
        <div class="chart-title">电池温度 (℃) 与 电量 (%)</div>
        <div ref="envChartEl" class="chart-canvas" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import * as echarts from "echarts";

export interface PerfSample {
  ts: string;
  cpu_pct: number | null;
  pss_mb: number | null;
  native_heap_mb: number | null;
  dalvik_heap_mb: number | null;
  temp_c: number | null;
  battery_pct: number | null;
}

export interface IssueMarker {
  ts: string;
  issue_type: string;
  summary: string;
}

export interface PerfRunEntry {
  run_id: string;
  device_serial: string;
  device_model?: string;
  perf_summary?: {
    sample_count: number;
    avg_cpu_pct: number | null;
    max_cpu_pct: number | null;
    avg_pss_mb: number | null;
    max_pss_mb: number | null;
    max_temp_c: number | null;
    min_battery_pct: number | null;
  };
  perf_series?: PerfSample[];
  issue_markers?: IssueMarker[];
}

const props = defineProps<{
  runs: PerfRunEntry[];
  activeRunId?: string;
}>();

const selectedRunId = ref<string>(props.activeRunId || props.runs[0]?.run_id || "");

watch(
  () => [props.activeRunId, props.runs] as const,
  ([nextActive, nextRuns]) => {
    if (nextActive) {
      selectedRunId.value = nextActive;
    } else if (nextRuns.length > 0 && !nextRuns.some((r) => r.run_id === selectedRunId.value)) {
      selectedRunId.value = nextRuns[0].run_id;
    }
  },
  { deep: true }
);

const currentRun = computed(() =>
  props.runs.find((r) => r.run_id === selectedRunId.value) || props.runs[0]
);
const currentSummary = computed(() => currentRun.value?.perf_summary || null);
const series = computed(() => currentRun.value?.perf_series || []);
const markers = computed(() => currentRun.value?.issue_markers || []);

const memChartEl = ref<HTMLElement | null>(null);
const cpuChartEl = ref<HTMLElement | null>(null);
const envChartEl = ref<HTMLElement | null>(null);

let memChart: echarts.ECharts | null = null;
let cpuChart: echarts.ECharts | null = null;
let envChart: echarts.ECharts | null = null;

function fmtVal(v: number | null | undefined, suffix: string): string {
  return v === null || v === undefined ? "-" : `${v}${suffix}`;
}

function fmtTimeLabel(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString([], { hour12: false });
}

function buildIssueMarkLines() {
  if (series.value.length === 0 || markers.value.length === 0) return [];
  const sampleTimes = series.value.map((s) => new Date(s.ts).getTime());
  const labels = series.value.map((s) => fmtTimeLabel(s.ts));

  return markers.value.map((mk) => {
    const targetMs = new Date(mk.ts).getTime();
    let bestIdx = 0;
    let bestDiff = Infinity;
    for (let i = 0; i < sampleTimes.length; i++) {
      const diff = Math.abs(sampleTimes[i] - targetMs);
      if (diff < bestDiff) {
        bestDiff = diff;
        bestIdx = i;
      }
    }
    const color = mk.issue_type === "ANR" ? "#d97706" : "#dc2626";
    return {
      xAxis: labels[bestIdx],
      name: mk.issue_type,
      lineStyle: { color, type: "dashed" as const, width: 1.5 },
      label: {
        formatter: mk.issue_type,
        color,
        fontSize: 11,
      },
    };
  });
}

function ensureChart(
  el: HTMLElement | null,
  existing: echarts.ECharts | null
): echarts.ECharts | null {
  if (!el) return null;
  if (existing && !existing.isDisposed()) return existing;
  return echarts.init(el);
}

async function renderCharts() {
  await nextTick();
  if (series.value.length === 0) {
    memChart?.dispose();
    cpuChart?.dispose();
    envChart?.dispose();
    memChart = null;
    cpuChart = null;
    envChart = null;
    return;
  }

  const xLabels = series.value.map((s) => fmtTimeLabel(s.ts));
  const markLines = buildIssueMarkLines();

  memChart = ensureChart(memChartEl.value, memChart);
  memChart?.setOption({
    tooltip: { trigger: "axis" },
    legend: { data: ["Total PSS", "Native Heap", "Dalvik Heap"], top: 0 },
    grid: { left: 52, right: 20, top: 34, bottom: 26 },
    xAxis: { type: "category", data: xLabels },
    yAxis: { type: "value", name: "MB" },
    series: [
      {
        name: "Total PSS",
        type: "line",
        smooth: true,
        data: series.value.map((s) => s.pss_mb),
        itemStyle: { color: "#2563eb" },
        areaStyle: { color: "rgba(37,99,235,0.08)" },
        markLine: markLines.length ? { symbol: "none", data: markLines } : undefined,
      },
      {
        name: "Native Heap",
        type: "line",
        smooth: true,
        data: series.value.map((s) => s.native_heap_mb),
        itemStyle: { color: "#0ea5e9" },
      },
      {
        name: "Dalvik Heap",
        type: "line",
        smooth: true,
        data: series.value.map((s) => s.dalvik_heap_mb),
        itemStyle: { color: "#10b981" },
      },
    ],
  });

  cpuChart = ensureChart(cpuChartEl.value, cpuChart);
  cpuChart?.setOption({
    tooltip: { trigger: "axis" },
    grid: { left: 52, right: 20, top: 24, bottom: 26 },
    xAxis: { type: "category", data: xLabels },
    yAxis: { type: "value", name: "%" },
    series: [
      {
        name: "CPU %",
        type: "line",
        smooth: true,
        data: series.value.map((s) => s.cpu_pct),
        itemStyle: { color: "#8b5cf6" },
        areaStyle: { color: "rgba(139,92,246,0.1)" },
        markLine: markLines.length ? { symbol: "none", data: markLines } : undefined,
      },
    ],
  });

  envChart = ensureChart(envChartEl.value, envChart);
  envChart?.setOption({
    tooltip: { trigger: "axis" },
    legend: { data: ["电池温度 (℃)", "剩余电量 (%)"], top: 0 },
    grid: { left: 52, right: 52, top: 34, bottom: 26 },
    xAxis: { type: "category", data: xLabels },
    yAxis: [
      { type: "value", name: "℃" },
      { type: "value", name: "%", min: 0, max: 100 },
    ],
    series: [
      {
        name: "电池温度 (℃)",
        type: "line",
        smooth: true,
        yAxisIndex: 0,
        data: series.value.map((s) => s.temp_c),
        itemStyle: { color: "#ef4444" },
      },
      {
        name: "剩余电量 (%)",
        type: "line",
        smooth: true,
        yAxisIndex: 1,
        data: series.value.map((s) => s.battery_pct),
        itemStyle: { color: "#16a34a" },
      },
    ],
  });
}

function handleResize() {
  memChart?.resize();
  cpuChart?.resize();
  envChart?.resize();
}

watch(
  [series, markers, selectedRunId],
  () => {
    renderCharts();
  },
  { deep: true }
);

onMounted(() => {
  renderCharts();
  window.addEventListener("resize", handleResize);
});

onUnmounted(() => {
  window.removeEventListener("resize", handleResize);
  memChart?.dispose();
  cpuChart?.dispose();
  envChart?.dispose();
});
</script>

<style scoped>
.perf-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.perf-kpi-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 10px;
  margin-bottom: 14px;
}
.perf-kpi {
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  padding: 10px 12px;
}
.perf-kpi-l {
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 4px;
}
.perf-kpi-v {
  font-size: 16px;
  font-weight: 700;
}
.charts-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.chart-card {
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  padding: 12px 14px;
  background: #ffffff;
}
.chart-title {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
  margin-bottom: 8px;
}
.chart-canvas {
  width: 100%;
  height: 220px;
}
@media (max-width: 900px) {
  .perf-kpi-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
