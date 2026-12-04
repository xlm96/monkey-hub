<template>
  <div class="mh-config-form">
    <!-- Fastbot Mode -->
    <template v-if="engineType === 'fastbot'">
      <el-row :gutter="14">
        <el-col :xs="24" :md="12">
          <el-form-item label="目标应用包名 (-p, Fastbot 必填)" required>
            <el-input
              v-model="model.package_name"
              placeholder="例如 com.example.app（Fastbot 必须指定目标包名）"
              clearable
            >
              <template v-if="availablePackages.length > 0" #append>
                <el-select
                  placeholder="从设备选择"
                  style="width: 140px"
                  @change="(v: string) => (model.package_name = v)"
                >
                  <el-option v-for="p in availablePackages" :key="p" :label="p" :value="p" />
                </el-select>
              </template>
            </el-input>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="12" :md="6">
          <el-form-item label="遍历策略 (--agent)">
            <el-select v-model="fastbotExtra.agent_mode" class="mh-w-full">
              <el-option value="reuseq" label="reuseq (推荐 · 模型驱动)" />
              <el-option value="monkeyq" label="monkeyq (随机+树遍历)" />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="12" :md="6">
          <el-form-item label="日志级别 (-v)">
            <el-select v-model="model.verbosity" class="mh-w-full">
              <el-option :value="1" label="Level 1 (-v)" />
              <el-option :value="2" label="Level 2 (-v -v)" />
              <el-option :value="3" label="Level 3 (-v -v -v)" />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>

      <el-row :gutter="14">
        <el-col :xs="24" :sm="8">
          <el-form-item :label="`压测时长 (秒 · 约 ${Math.max(1, Math.ceil((model.duration_sec || 60) / 60))} 分钟)`">
            <el-input-number v-model="model.duration_sec" :min="10" :max="604800" :step="60" class="mh-w-full" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="8">
          <el-form-item label="事件间隔 (--throttle ms, 建议 300~800)">
            <el-input-number v-model="model.throttle_ms" :min="0" :max="60000" :step="50" class="mh-w-full" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="8">
          <el-form-item label="异常与覆盖率采集">
            <div class="mh-check-inline">
              <el-checkbox v-model="fastbotExtra.bugreport">--bugreport</el-checkbox>
              <el-checkbox v-model="fastbotExtra.coverage">--coverage</el-checkbox>
            </div>
          </el-form-item>
        </el-col>
      </el-row>

      <el-collapse class="mh-advanced-collapse">
        <el-collapse-item
          title="高级规则配置 · Activity 黑白名单 / 控件屏蔽 / XPath 脚本 / max.config"
          name="fastbot-rules"
        >
          <el-row :gutter="14">
            <el-col :xs="24" :md="8">
              <el-form-item label="Activity 过滤模式 (黑白名单互斥)">
                <el-radio-group v-model="actFilterMode" size="small" @change="onActFilterChange">
                  <el-radio-button value="none">不限制</el-radio-button>
                  <el-radio-button value="whitelist">白名单</el-radio-button>
                  <el-radio-button value="blacklist">黑名单</el-radio-button>
                </el-radio-group>
              </el-form-item>
            </el-col>
            <el-col v-if="actFilterMode !== 'none'" :xs="24" :md="16">
              <el-form-item
                :label="actFilterMode === 'whitelist' ? 'Activity 白名单 (每行一个完整 Activity 名)' : 'Activity 黑名单 (每行一个完整 Activity 名)'"
              >
                <el-input
                  v-model="actListText"
                  type="textarea"
                  :rows="3"
                  class="mono"
                  placeholder="com.example.app.MainActivity&#10;com.example.app.DetailActivity"
                  @input="onActFilterChange"
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="14">
            <el-col :xs="24" :md="12">
              <el-form-item label="控件黑名单 (max.widget.black, JSON 格式)">
                <el-input
                  v-model="fastbotExtra.widget_blacklist"
                  type="textarea"
                  :rows="3"
                  class="mono"
                  placeholder='[{"activity":"com.example.SettingActivity","xpath":"//*[@text=\"退出登录\"]"}]'
                />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="高优 XPath 动作脚本 (max.xpath.actions, JSON 格式)">
                <el-input
                  v-model="fastbotExtra.xpath_actions"
                  type="textarea"
                  :rows="3"
                  class="mono"
                  placeholder='[{"prob":1,"activity":"com.example.LoginActivity","actions":[{"xpath":"//*[@text=\"跳过\"]","action":"CLICK","throttle":500}]}]'
                />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="14">
            <el-col :xs="24" :md="12">
              <el-form-item label="全局参数文件 (max.config, key=value 每行一项)">
                <el-input
                  v-model="fastbotExtra.max_config"
                  type="textarea"
                  :rows="3"
                  class="mono"
                  placeholder="max.randomPickFromStringList = true&#10;max.takeScreenshot = false"
                />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="设备端输出目录 (--output-directory, 留空自动生成)">
                <el-input
                  v-model="fastbotExtra.output_directory"
                  class="mono"
                  placeholder="留空默认 /sdcard/monkeyhub_fastbot_<run_id>"
                />
              </el-form-item>
            </el-col>
          </el-row>
        </el-collapse-item>
      </el-collapse>
    </template>

    <!-- Native ADB Monkey Mode -->
    <template v-else>
      <el-row :gutter="14">
        <el-col :xs="24" :md="12">
          <el-form-item label="目标应用包名 (-p)">
            <el-input
              v-model="model.package_name"
              placeholder="如 com.example.app，多个逗号分隔，留空则整机压测"
              clearable
            >
              <template v-if="availablePackages.length > 0" #append>
                <el-select
                  placeholder="从设备选择"
                  style="width: 140px"
                  @change="(v: string) => (model.package_name = v)"
                >
                  <el-option v-for="p in availablePackages" :key="p" :label="p" :value="p" />
                </el-select>
              </template>
            </el-input>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="12">
          <el-form-item label="停止条件模式">
            <el-radio-group v-model="model.stop_mode">
              <el-radio-button value="duration">按压测时长</el-radio-button>
              <el-radio-button value="events">按事件总数</el-radio-button>
              <el-radio-button value="both">两者先到即停</el-radio-button>
            </el-radio-group>
          </el-form-item>
        </el-col>
      </el-row>

      <el-row :gutter="14">
        <el-col v-if="model.stop_mode !== 'events'" :xs="24" :sm="8">
          <el-form-item label="压测时长 (秒)">
            <el-input-number v-model="model.duration_sec" :min="10" :max="604800" :step="60" class="mh-w-full" />
          </el-form-item>
        </el-col>
        <el-col v-if="model.stop_mode !== 'duration'" :xs="24" :sm="8">
          <el-form-item label="事件总数">
            <el-input-number v-model="model.event_count" :min="1" :max="2000000000" :step="5000" class="mh-w-full" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="8">
          <el-form-item label="事件间隔 (--throttle ms)">
            <el-input-number v-model="model.throttle_ms" :min="0" :max="60000" :step="50" class="mh-w-full" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :sm="8">
          <el-form-item label="随机种子 (-s, 留空自动生成)">
            <el-input-number
              v-model="model.seed"
              :min="0"
              :max="2147483647"
              placeholder="自动生成"
              class="mh-w-full"
            />
          </el-form-item>
        </el-col>
      </el-row>

      <div class="mh-config-section">
        <span>事件权重百分比</span>
        <span class="mh-stamp" :class="pctSum <= 100 ? 'is-ok' : 'is-crit'">
          当前总和 {{ pctSum }}% / 100%
        </span>
      </div>

      <div class="mh-pct-grid">
        <el-form-item v-for="item in pctItems" :key="item.key" :label="item.label">
          <el-input-number
            v-model="model[item.key]"
            :min="0"
            :max="100"
            size="small"
            controls-position="right"
            class="mh-w-full"
          />
        </el-form-item>
      </div>

      <div class="mh-config-section">
        <span>容错与日志参数</span>
        <span class="mh-chip mono">MONKEY FLAGS</span>
      </div>
      <el-row :gutter="14">
        <el-col :xs="24" :md="18">
          <div class="mh-check-grid">
            <el-checkbox v-model="model.ignore_crashes">忽略 Crash 继续 (--ignore-crashes)</el-checkbox>
            <el-checkbox v-model="model.ignore_timeouts">忽略 ANR 继续 (--ignore-timeouts)</el-checkbox>
            <el-checkbox v-model="model.ignore_security_exceptions">忽略安全异常</el-checkbox>
            <el-checkbox v-model="model.monitor_native_crashes">监控 Native Crash</el-checkbox>
            <el-checkbox v-model="model.randomize_throttle">随机延迟间隔</el-checkbox>
            <el-checkbox v-model="model.kill_process_after_error">出错杀进程</el-checkbox>
          </div>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="日志级别 (-v)">
            <el-select v-model="model.verbosity" class="mh-w-full">
              <el-option :value="1" label="Level 1 (-v)" />
              <el-option :value="2" label="Level 2 (-v -v)" />
              <el-option :value="3" label="Level 3 (-v -v -v)" />
            </el-select>
          </el-form-item>
        </el-col>
      </el-row>
    </template>

    <el-row :gutter="14">
      <el-col :xs="24" :md="14">
        <el-form-item label="附加透传参数 (可选)">
          <el-input v-model="model.extra_args" placeholder="例如 --dbg-no-events" />
        </el-form-item>
      </el-col>
      <el-col :xs="24" :sm="10" :md="5">
        <el-form-item label="性能指标监控">
          <el-switch
            v-model="model.enable_perf_monitor"
            active-text="采集曲线"
            inactive-text="关闭"
          />
        </el-form-item>
      </el-col>
      <el-col v-if="model.enable_perf_monitor" :xs="24" :sm="8" :md="5">
        <el-form-item label="采样间隔 (秒)">
          <el-input-number
            v-model="model.perf_interval_sec"
            :min="5"
            :max="60"
            :step="5"
            class="mh-w-full"
          />
        </el-form-item>
      </el-col>
    </el-row>

    <div class="mh-command">
      <div class="mh-command-head">
        <span>命令预览</span>
        <span class="mono">ADB · {{ engineType }}</span>
      </div>
      <div class="cmd-preview-box">{{ previewCmd }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  buildEnginePreviewCommand,
  calcPctSum,
  createDefaultFastbotExtra,
  type EngineType,
  type FastbotOptions,
  type MonkeyConfig,
} from "@/types/monkey";

const model = defineModel<MonkeyConfig>({ required: true });

const props = withDefaults(
  defineProps<{
    engineType?: EngineType | string;
    availablePackages?: string[];
    previewSerial?: string;
  }>(),
  {
    engineType: "adb_monkey",
    availablePackages: () => [],
    previewSerial: "<serial>",
  }
);

const actFilterMode = ref<"none" | "whitelist" | "blacklist">("none");
const actListText = ref("");

function ensureExtraFields(cfg: MonkeyConfig) {
  const defaults = createDefaultFastbotExtra();
  if (!cfg.engine_extra || typeof cfg.engine_extra !== "object") {
    cfg.engine_extra = { ...defaults };
  } else {
    for (const [k, v] of Object.entries(defaults)) {
      if (cfg.engine_extra[k] === undefined) {
        cfg.engine_extra[k] = Array.isArray(v) ? [...v] : v;
      }
    }
  }
  const wl = Array.isArray(cfg.engine_extra.act_whitelist)
    ? cfg.engine_extra.act_whitelist
    : [];
  const bl = Array.isArray(cfg.engine_extra.act_blacklist)
    ? cfg.engine_extra.act_blacklist
    : [];
  if (wl.length > 0) {
    actFilterMode.value = "whitelist";
    actListText.value = wl.join("\n");
  } else if (bl.length > 0) {
    actFilterMode.value = "blacklist";
    actListText.value = bl.join("\n");
  } else {
    actFilterMode.value = "none";
    actListText.value = "";
  }
}

watch(
  () => model.value,
  (cfg) => {
    if (cfg) ensureExtraFields(cfg);
  },
  { immediate: true }
);

const fastbotExtra = computed<FastbotOptions>(
  () => (model.value.engine_extra ?? createDefaultFastbotExtra()) as FastbotOptions
);

function onActFilterChange() {
  if (!model.value.engine_extra) {
    model.value.engine_extra = createDefaultFastbotExtra();
  }
  const lines = actListText.value
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean);
  model.value.engine_extra.act_whitelist = actFilterMode.value === "whitelist" ? lines : [];
  model.value.engine_extra.act_blacklist = actFilterMode.value === "blacklist" ? lines : [];
}

const pctItems: {
  key: keyof Pick<
    MonkeyConfig,
    | "pct_touch"
    | "pct_motion"
    | "pct_pinchzoom"
    | "pct_trackball"
    | "pct_nav"
    | "pct_majornav"
    | "pct_syskeys"
    | "pct_appswitch"
    | "pct_anyevent"
  >;
  label: string;
}[] = [
  { key: "pct_touch", label: "触摸 touch" },
  { key: "pct_motion", label: "滑动 motion" },
  { key: "pct_pinchzoom", label: "缩放 zoom" },
  { key: "pct_appswitch", label: "切页 appswitch" },
  { key: "pct_nav", label: "导航 nav" },
  { key: "pct_majornav", label: "主导航 major" },
  { key: "pct_syskeys", label: "系统键 sys" },
  { key: "pct_trackball", label: "轨迹球" },
  { key: "pct_anyevent", label: "其他 any" },
];

const pctSum = computed(() => calcPctSum(model.value));
const previewCmd = computed(() =>
  buildEnginePreviewCommand(props.engineType, model.value, props.previewSerial)
);
</script>

<style scoped>
.mh-config-form {
  min-width: 0;
}

.mh-w-full {
  width: 100%;
}

.mh-check-inline {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 30px;
}

.mh-check-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 12px;
  align-items: center;
  min-height: 30px;
}

.mh-advanced-collapse {
  margin-bottom: 10px;
}

.mh-config-section {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 14px 0 9px;
  padding-top: 11px;
  border-top: 1px solid var(--rule);
  font-size: 11.5px;
  font-weight: 700;
  color: var(--ink);
}

.mh-pct-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 12px;
}

.mh-command {
  margin-top: 4px;
}

.mh-command-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 5px;
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--ink-3);
  text-transform: uppercase;
}

.mh-command-head .mono {
  font-weight: 400;
  letter-spacing: 0.03em;
}

@media (max-width: 900px) {
  .mh-check-grid,
  .mh-pct-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 560px) {
  .mh-check-grid,
  .mh-pct-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
