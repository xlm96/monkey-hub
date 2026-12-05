<template>
  <div class="mh-perf">
    <div v-if="runs.length > 1" class="mh-perf-toolbar">
      <span class="mh-perf-toolbar-label">查看设备性能曲线</span>
      <el-select v-model="selectedRunId" class="mh-perf-select" size="small">
        <el-option
          v-for="r in runs"
          :key="r.run_id"
          :label="`${r.device_serial}${r.device_model ? ' · ' + r.device_model : ''}`"
          :value="r.run_id"
        />
      </el-select>
    </div>

    <div v-if="currentSummary" class="mh-perf-kpis">
      <div class="mh-perf-kpi">
        <div class="mh-perf-kpi-l">采样点数</div>
        <div class="mh-perf-kpi-v">{{ currentSummary.sample_count ?? 0 }}</div>
      </div>
      <div class="mh-perf-kpi">
        <div class="mh-perf-kpi-l">平均 / 峰值 CPU</div>
        <div class="mh-perf-kpi-v">
          {{ fmtVal(currentSummary.avg_cpu_pct, "%") }} / {{ fmtVal(currentSummary.max_cpu_pct, "%") }}
        </div>
      </div>
      <div class="mh-perf-kpi">
        <div class="mh-perf-kpi-l">平均 / 峰值 PSS</div>
        <div class="mh-perf-kpi-v">
          {{ fmtVal(currentSummary.avg_pss_mb, " MB") }} / {{ fmtVal(currentSummary.max_pss_mb, " MB") }}
        </div>
      </div>
      <div class="mh-perf-kpi">
        <div class="mh-perf-kpi-l">最高电池温度</div>
        <div class="mh-perf-kpi-v" :class="{ 'is-crit': (currentSummary.max_temp_c ?? 0) >= 45 }">
          {{ fmtVal(currentSummary.max_temp_c, " ℃") }}
        </div>
      </div>
      <div class="mh-perf-kpi">
        <div class="mh-perf-kpi-l">最低剩余电量</div>
        <div class="mh-perf-kpi-v">{{ fmtVal(currentSummary.min_battery_pct, "%") }}</div>
      </div>
    </div>

    <div v-if="series.length === 0" class="mh-empty">
      <div class="mh-empty-mark">
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M2 12L5.5 7.5L8.5 10L14 3.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </div>
      <div><strong>暂无性能采样数据</strong></div>
      <div>可能未开启性能监控，或压测刚刚启动尚未产生采样。</div>
    </div>

    <div v-else class="mh-charts-stack">
      <div class="mh-chart-card">
        <div class="mh-chart-title">
          <span>内存占用趋势</span>
          <span class="mono">PSS / NATIVE HEAP / DALVIK HEAP · MB</span>
        </div>
        <div ref="memChartEl" class="mh-chart-canvas" />
      </div>
      <div class="mh-chart-card">
        <div class="mh-chart-title">
          <span>CPU 使用率趋势</span>
          <span class="mono">%</span>
        </div>
        <div ref="cpuChartEl" class="mh-chart-canvas" />
      </div>
      <div class="mh-chart-card">
        <div class="mh-chart-title">
          <span>电池温度与电量</span>
          <span class="mono">℃ / %</span>
        </div>
        <div ref="envChartEl" class="mh-chart-canvas" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useThemeStore } from "@/stores/theme";

echarts.use([
  LineChart,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
  CanvasRenderer,
]);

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

const theme = useThemeStore();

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

const currentRun = computed(
  () => props.runs.find((r) => r.run_id === selectedRunId.value) || props.runs[0]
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
let resizeObserver: ResizeObserver | null = null;

interface Palette {
  surface: string;
  ink: string;
  ink2: string;
  ink3: string;
  rule: string;
  ruleStrong: string;
  dispatch: string;
  ok: string;
  warn: string;
  crit: string;
  font: string;
}

function readToken(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function readPalette(): Palette {
  return {
    surface: readToken("--surface") || "#ffffff",
    ink: readToken("--ink") || "#141a1d",
    ink2: readToken("--ink-2") || "#3a454b",
    ink3: readToken("--ink-3") || "#525c60",
    rule: readToken("--rule") || "#dcd7ca",
    ruleStrong: readToken("--rule-strong") || "#bdb6a5",
    dispatch: readToken("--dispatch") || "#16518a",
    ok: readToken("--ok") || "#076642",
    warn: readToken("--warn") || "#8f5200",
    crit: readToken("--crit") || "#b42520",
    font:
      readToken("--font-sans") ||
      "IBM Plex Sans, -apple-system, BlinkMacSystemFont, PingFang SC, Microsoft YaHei, sans-serif",
  };
}

/** #RRGGBB -> rgba() so canvas colors stay parseable. */
function withAlpha(hex: string, alpha: number): string {
  const value = hex.replace("#", "").trim();
  if (value.length !== 6) return hex;
  const r = parseInt(value.slice(0, 2), 16);
  const g = parseInt(value.slice(2, 4), 16);
  const b = parseInt(value.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function fmtVal(v: number | null | undefined, suffix: string): string {
  return v === null || v === undefined ? "—" : `${v}${suffix}`;
}

function fmtTimeLabel(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleTimeString([], { hour12: false });
}

function buildIssueMarkLines(p: Palette) {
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
    const color = mk.issue_type === "ANR" ? p.warn : p.crit;
    return {
      xAxis: labels[bestIdx],
      name: mk.issue_type,
      lineStyle: { color, type: "dashed" as const, width: 1 },
      label: {
        formatter: mk.issue_type,
        color,
        fontSize: 9,
      },
    };
  });
}

function baseOption(p: Palette, xLabels: string[]): any {
  const reduced =
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return {
    animation: !reduced,
    animationDuration: 300,
    animationDurationUpdate: 240,
    animationEasing: "cubicOut",
    animationEasingUpdate: "cubicOut",
    backgroundColor: "transparent",
    textStyle: {
      fontFamily: p.font,
      color: p.ink2,
      fontSize: 10,
    },
    tooltip: {
      trigger: "axis" as const,
      backgroundColor: p.surface,
      borderColor: p.ruleStrong,
      borderWidth: 1,
      padding: [7, 9],
      textStyle: { color: p.ink, fontSize: 10, fontFamily: p.font },
      extraCssText: "box-shadow: 0 8px 20px rgba(0,0,0,0.14); border-radius: 4px;",
      axisPointer: {
        type: "line" as const,
        lineStyle: { color: p.ruleStrong, width: 1 },
      },
    },
    grid: { left: 48, right: 18, top: 30, bottom: 24 },
    xAxis: {
      type: "category" as const,
      data: xLabels,
      boundaryGap: false,
      axisLine: { lineStyle: { color: p.ruleStrong } },
      axisTick: { show: false },
      axisLabel: { color: p.ink3, fontSize: 9, hideOverlap: true },
    },
  };
}

function yAxis(p: Palette, name: string, extra: Record<string, any> = {}) {
  return {
    type: "value" as const,
    name,
    nameTextStyle: { color: p.ink3, fontSize: 9, align: "right" },
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: { color: p.ink3, fontSize: 9 },
    splitLine: { lineStyle: { color: p.rule, width: 1 } },
    ...extra,
  };
}

function legend(p: Palette, data: string[]) {
  return {
    data,
    top: 0,
    itemWidth: 12,
    itemHeight: 3,
    itemGap: 14,
    textStyle: { color: p.ink2, fontSize: 9.5, fontFamily: p.font },
    inactiveColor: p.ruleStrong,
  };
}

function chartOption(
  which: "mem" | "cpu" | "env",
  p: Palette,
  xLabels: string[],
  markLines: any[]
): any {
  const base = baseOption(p, xLabels);
  if (which === "mem") {
    return {
      ...base,
      legend: legend(p, ["Total PSS", "Native Heap", "Dalvik Heap"]),
      yAxis: yAxis(p, "MB"),
      series: [
        {
          name: "Total PSS",
          type: "line",
          smooth: true,
          symbol: "none",
          data: series.value.map((s) => s.pss_mb),
          lineStyle: { color: p.dispatch, width: 1.6 },
          itemStyle: { color: p.dispatch },
          areaStyle: { color: withAlpha(p.dispatch, 0.08) },
          markLine: markLines.length ? { symbol: "none", silent: true, data: markLines } : undefined,
        },
        {
          name: "Native Heap",
          type: "line",
          smooth: true,
          symbol: "none",
          data: series.value.map((s) => s.native_heap_mb),
          lineStyle: { color: p.ok, width: 1.2 },
          itemStyle: { color: p.ok },
        },
        {
          name: "Dalvik Heap",
          type: "line",
          smooth: true,
          symbol: "none",
          data: series.value.map((s) => s.dalvik_heap_mb),
          lineStyle: { color: p.warn, width: 1.2 },
          itemStyle: { color: p.warn },
        },
      ],
    };
  }
  if (which === "cpu") {
    return {
      ...base,
      yAxis: yAxis(p, "%", { max: 100 }),
      series: [
        {
          name: "CPU %",
          type: "line",
          smooth: true,
          symbol: "none",
          data: series.value.map((s) => s.cpu_pct),
          lineStyle: { color: p.dispatch, width: 1.6 },
          itemStyle: { color: p.dispatch },
          areaStyle: { color: withAlpha(p.dispatch, 0.09) },
          markLine: markLines.length ? { symbol: "none", silent: true, data: markLines } : undefined,
        },
      ],
    };
  }
  return {
    ...base,
    legend: legend(p, ["电池温度 (℃)", "剩余电量 (%)"]),
    grid: { left: 48, right: 46, top: 30, bottom: 24 },
    yAxis: [
      yAxis(p, "℃"),
      yAxis(p, "%", { min: 0, max: 100, splitLine: { show: false } }),
    ],
    series: [
      {
        name: "电池温度 (℃)",
        type: "line",
        smooth: true,
        symbol: "none",
        yAxisIndex: 0,
        data: series.value.map((s) => s.temp_c),
        lineStyle: { color: p.crit, width: 1.5 },
        itemStyle: { color: p.crit },
      },
      {
        name: "剩余电量 (%)",
        type: "line",
        smooth: true,
        symbol: "none",
        yAxisIndex: 1,
        data: series.value.map((s) => s.battery_pct),
        lineStyle: { color: p.ok, width: 1.4 },
        itemStyle: { color: p.ok },
      },
    ],
  };
}

let disposed = false;

function ensureChart(
  el: HTMLElement | null,
  existing: echarts.ECharts | null
): echarts.ECharts | null {
  if (!el) return null;
  if (existing && !existing.isDisposed()) {
    if (existing.getDom() === el) return existing;
    existing.dispose();
  }
  return echarts.init(el, undefined, { renderer: "canvas" });
}

function syncResizeObserver() {
  if (!resizeObserver) return;
  resizeObserver.disconnect();
  [memChartEl.value, cpuChartEl.value, envChartEl.value].forEach((el) => {
    if (el) resizeObserver?.observe(el);
  });
}

async function renderCharts() {
  await nextTick();
  if (disposed) return;
  if (series.value.length === 0) {
    resizeObserver?.disconnect();
    memChart?.dispose();
    cpuChart?.dispose();
    envChart?.dispose();
    memChart = null;
    cpuChart = null;
    envChart = null;
    return;
  }

  const palette = readPalette();
  const xLabels = series.value.map((s) => fmtTimeLabel(s.ts));
  const markLines = buildIssueMarkLines(palette);

  memChart = ensureChart(memChartEl.value, memChart);
  memChart?.setOption(chartOption("mem", palette, xLabels, markLines), true);

  cpuChart = ensureChart(cpuChartEl.value, cpuChart);
  cpuChart?.setOption(chartOption("cpu", palette, xLabels, markLines), true);

  envChart = ensureChart(envChartEl.value, envChart);
  envChart?.setOption(chartOption("env", palette, xLabels, markLines), true);

  syncResizeObserver();

  memChart?.resize();
  cpuChart?.resize();
  envChart?.resize();
}

function handleResize() {
  memChart?.resize();
  cpuChart?.resize();
  envChart?.resize();
}

watch(
  [series, markers, selectedRunId],
  () => {
    void renderCharts();
  },
  { deep: true }
);

// Day ↔ Night: re-read tokens and repaint axes, tooltips, series.
watch(
  () => theme.mode,
  () => {
    void renderCharts();
  }
);

onMounted(() => {
  window.addEventListener("resize", handleResize);
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(() => handleResize());
  }
  void renderCharts();
});

onUnmounted(() => {
  disposed = true;
  window.removeEventListener("resize", handleResize);
  resizeObserver?.disconnect();
  memChart?.dispose();
  cpuChart?.dispose();
  envChart?.dispose();
});
</script>

<style scoped>
.mh-perf {
  min-width: 0;
}

.mh-perf-toolbar {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-bottom: 12px;
}

.mh-perf-toolbar-label {
  font-size: 16.5px;
  color: var(--ink-3);
}

.mh-perf-select {
  width: 340px;
}

/* Unboxed hairline KPI strip */
.mh-perf-kpis {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  border: 1px solid var(--rule);
  border-radius: 4px;
  overflow: hidden;
  margin-bottom: 12px;
  background: var(--surface);
}

.mh-perf-kpi {
  padding: 8px 10px;
  border-right: 1px solid var(--rule);
  background: var(--surface-tint);
  min-width: 0;
}

.mh-perf-kpi:last-child {
  border-right: none;
}

.mh-perf-kpi-l {
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-perf-kpi-v {
  margin-top: 4px;
  font-family: var(--font-mono);
  font-size: 17px;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-perf-kpi-v.is-crit {
  color: var(--crit);
}

.mh-charts-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.mh-chart-card {
  border: 1px solid var(--rule);
  border-radius: 4px;
  background: var(--surface);
  overflow: hidden;
}

.mh-chart-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 14px;
  border-bottom: 1px solid var(--row-sep);
  background: var(--surface-tint);
  font-size: 15.5px;
  font-weight: 600;
  color: var(--ink);
}

.mh-chart-title .mono {
  font-size: 13px;
  letter-spacing: 0.03em;
  color: var(--ink-3);
  font-weight: 400;
  white-space: nowrap;
}

.mh-chart-canvas {
  width: 100%;
  height: 220px;
}

@media (max-width: 900px) {
  .mh-perf-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .mh-perf-kpi {
    border-bottom: 1px solid var(--rule);
  }
  .mh-perf-kpi:nth-child(2n) {
    border-right: none;
  }
  .mh-perf-kpi:last-child {
    border-bottom: none;
  }
}
</style>
