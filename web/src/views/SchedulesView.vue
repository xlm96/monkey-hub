<template>
  <div class="mh-schedules">
    <PageIntro
      description="基于 APScheduler 的持久化 Cron 定时压测计划，支持按标签或设备列表动态选取空闲设备，并在触发后回写最近任务状态。"
    >
      <button type="button" class="mh-btn" :disabled="loading" @click="loadAll">
        {{ loading ? "同步中…" : "刷新" }}
      </button>
      <button type="button" class="mh-btn is-primary" @click="openCreate">新建定时计划</button>
    </PageIntro>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span>定时压测计划 · CRON ({{ schedules.length }})</span>
        <span class="mh-head-meta mono">{{ enabledCount }} ENABLED</span>
      </div>

      <el-table :data="schedules" v-loading="loading">
        <el-table-column label="计划名称" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="mh-cell-strong">{{ row.name }}</div>
            <div v-if="row.description" class="mh-cell-sub">{{ row.description }}</div>
          </template>
        </el-table-column>
        <el-table-column label="Cron 表达式" width="160">
          <template #default="{ row }">
            <div class="mono mh-cron">{{ row.cron_expr }}</div>
            <div class="mh-cell-sub mono">{{ row.timezone }}</div>
          </template>
        </el-table-column>
        <el-table-column label="设备选取策略" min-width="200">
          <template #default="{ row }">
            <span class="mh-chip-list">
              <span v-if="row.target_selector?.mode === 'tags'" class="mh-chip mono">TAGS</span>
              <span v-else-if="row.target_selector?.mode === 'serials'" class="mh-chip mono">SERIALS</span>
              <span v-else class="mh-chip is-dispatch mono">ALL IDLE</span>
              <span class="mh-cell-sub">
                <template v-if="row.target_selector?.mode === 'tags'">
                  {{ (row.target_selector.tags || []).join(", ") || "—" }}
                </template>
                <template v-else-if="row.target_selector?.mode === 'serials'">
                  {{ (row.target_selector.serials || []).length }} 台指定设备
                </template>
                <template v-else>全部在线空闲设备</template>
              </span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="目标包名" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ row.default_config?.package_name || "整机" }}</span>
          </template>
        </el-table-column>
        <el-table-column label="启用" width="82">
          <template #default="{ row }">
            <el-switch :model-value="row.enabled" @change="toggleEnabled(row)" />
          </template>
        </el-table-column>
        <el-table-column label="下次触发" width="172">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">
              {{ row.next_run_at ? new Date(row.next_run_at).toLocaleString() : "—" }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="最近执行" min-width="190">
          <template #default="{ row }">
            <div v-if="row.last_task_id" class="mh-last-run">
              <StatusStamp v-if="row.last_task_status" :status="row.last_task_status" />
              <button
                type="button"
                class="mh-btn is-sm is-ghost"
                @click="$router.push(`/tasks/${row.last_task_id}`)"
              >
                查看任务
              </button>
            </div>
            <div v-if="row.last_error" class="mh-last-error">{{ row.last_error }}</div>
            <span v-if="!row.last_task_id && !row.last_error" class="mh-muted">尚未触发</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <span class="mh-row-actions">
              <button type="button" class="mh-btn is-sm is-ghost" @click="triggerNow(row)">立即触发</button>
              <button type="button" class="mh-btn is-sm is-ghost" @click="openEdit(row)">编辑</button>
              <button type="button" class="mh-btn is-sm is-ghost mh-danger-text" @click="removeSchedule(row)">
                删除
              </button>
            </span>
          </template>
        </el-table-column>
        <template #empty>
          <div class="mh-empty">
            <div><strong>暂无定时压测计划</strong></div>
            <div>创建 Cron 计划后，平台会在触发时自动挑选空闲设备。</div>
          </div>
        </template>
      </el-table>
    </section>

    <el-drawer
      v-model="drawerVisible"
      :title="editingId ? '编辑定时压测计划' : '新建定时压测计划'"
      size="840px"
    >
      <el-form label-position="top">
        <el-row :gutter="14">
          <el-col :xs="24" :md="10">
            <el-form-item label="计划名称" required>
              <el-input v-model="form.name" placeholder="例如：夜间 2 点主干回归稳态压测" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="Cron 表达式 (5 位: 分 时 日 月 周)" required>
              <el-input v-model="form.cron_expr" placeholder="0 2 * * *" class="mono">
                <template #append>
                  <el-select
                    placeholder="常用"
                    style="width: 92px"
                    @change="(v: string) => (form.cron_expr = v)"
                  >
                    <el-option label="每天02:00" value="0 2 * * *" />
                    <el-option label="工作日23:00" value="0 23 * * 1-5" />
                    <el-option label="每6小时" value="0 */6 * * *" />
                    <el-option label="每周日03:00" value="0 3 * * 0" />
                  </el-select>
                </template>
              </el-input>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="时区 & 开关">
              <div class="mh-inline-control">
                <el-input v-model="form.timezone" class="mh-flex-1" />
                <el-switch v-model="form.enabled" />
              </div>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="14">
          <el-col :xs="24" :md="12">
            <el-form-item label="目标设备选取模式">
              <el-radio-group v-model="form.target_selector.mode">
                <el-radio-button value="all_idle">全部在线空闲机</el-radio-button>
                <el-radio-button value="tags">按标签匹配</el-radio-button>
                <el-radio-button value="serials">指定设备列表</el-radio-button>
              </el-radio-group>
            </el-form-item>
          </el-col>
          <el-col v-if="form.target_selector.mode === 'tags'" :xs="24" :md="12">
            <el-form-item label="匹配设备标签 (逗号分隔，例如 nightly, 旗舰机)">
              <el-input v-model="tagsText" placeholder="nightly" />
            </el-form-item>
          </el-col>
          <el-col v-if="form.target_selector.mode === 'serials'" :xs="24" :md="12">
            <el-form-item label="选择指定设备">
              <el-select
                v-model="form.target_selector.serials"
                multiple
                filterable
                placeholder="勾选目标设备 SN"
                class="mh-w-full"
              >
                <el-option
                  v-for="d in devices"
                  :key="d.serial"
                  :label="`${d.serial} (${d.brand} ${d.model})`"
                  :value="d.serial"
                />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="14">
          <el-col :xs="24" :md="6">
            <el-form-item label="执行引擎">
              <el-select v-model="form.engine_type" class="mh-w-full">
                <el-option value="adb_monkey" label="原生 ADB Monkey" />
                <el-option value="fastbot" label="Fastbot_Android" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="快速加载参数模板">
              <el-select placeholder="选择模板覆盖参数" clearable class="mh-w-full" @change="applyTemplate">
                <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="自动安装 APK (可选)">
              <el-select v-model="form.apk_id" clearable placeholder="不安装" class="mh-w-full" @change="onApkChange">
                <el-option
                  v-for="a in apks"
                  :key="a.id"
                  :label="`${a.filename}${a.package_name ? ' (' + a.package_name + ')' : ''}`"
                  :value="a.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="邮件收件人覆盖 (可选)">
              <el-input v-model="recipientsText" placeholder="留空使用全局邮件告警收件人" />
            </el-form-item>
          </el-col>
        </el-row>

        <div class="mh-form-section">
          <span class="mh-form-section-index mono">PARAMS</span>
          <span>引擎压测参数</span>
        </div>
        <MonkeyConfigForm v-model="form.default_config" :engine-type="form.engine_type" />
      </el-form>

      <template #footer>
        <button type="button" class="mh-btn" @click="drawerVisible = false">取消</button>
        <button type="button" class="mh-btn is-primary" :disabled="saving" @click="saveSchedule">
          {{ saving ? "保存中…" : "保存定时计划" }}
        </button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
import StatusStamp from "@/components/StatusStamp.vue";
import MonkeyConfigForm from "@/components/MonkeyConfigForm.vue";
import {
  calcPctSum,
  createDefaultFastbotExtra,
  createDefaultMonkeyConfig,
  type EngineType,
  type MonkeyConfig,
} from "@/types/monkey";

const loading = ref(false);
const saving = ref(false);
const schedules = ref<any[]>([]);
const devices = ref<any[]>([]);
const templates = ref<any[]>([]);
const apks = ref<any[]>([]);

const drawerVisible = ref(false);
const editingId = ref<string | null>(null);
const tagsText = ref("");
const recipientsText = ref("");

const enabledCount = computed(() => schedules.value.filter((s) => s.enabled).length);

const form = reactive<{
  name: string;
  description: string;
  cron_expr: string;
  timezone: string;
  enabled: boolean;
  engine_type: EngineType;
  apk_id: string | null;
  target_selector: {
    mode: "all_idle" | "tags" | "serials";
    serials: string[];
    tags: string[];
  };
  default_config: MonkeyConfig;
}>({
  name: "",
  description: "",
  cron_expr: "0 2 * * *",
  timezone: "Asia/Shanghai",
  enabled: true,
  engine_type: "adb_monkey",
  apk_id: null,
  target_selector: { mode: "all_idle", serials: [], tags: [] },
  default_config: createDefaultMonkeyConfig(),
});

async function loadAll() {
  loading.value = true;
  try {
    const [sRes, dRes, tRes, aRes] = await Promise.all([
      http.get("/schedules"),
      http.get("/devices"),
      http.get("/templates"),
      http.get("/apks"),
    ]);
    schedules.value = sRes.data;
    devices.value = dRes.data;
    templates.value = tRes.data;
    apks.value = aRes.data;
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editingId.value = null;
  form.name = "";
  form.description = "";
  form.cron_expr = "0 2 * * *";
  form.timezone = "Asia/Shanghai";
  form.enabled = true;
  form.engine_type = "adb_monkey";
  form.apk_id = null;
  form.target_selector = { mode: "all_idle", serials: [], tags: [] };
  form.default_config = createDefaultMonkeyConfig();
  tagsText.value = "";
  recipientsText.value = "";
  drawerVisible.value = true;
}

function openEdit(row: any) {
  editingId.value = row.id;
  form.name = row.name;
  form.description = row.description || "";
  form.cron_expr = row.cron_expr;
  form.timezone = row.timezone || "Asia/Shanghai";
  form.enabled = row.enabled;
  form.engine_type = (row.engine_type || "adb_monkey") as EngineType;
  form.apk_id = row.apk_id || null;
  form.target_selector = {
    mode: row.target_selector?.mode || "all_idle",
    serials: [...(row.target_selector?.serials || [])],
    tags: [...(row.target_selector?.tags || [])],
  };
  form.default_config = {
    ...createDefaultMonkeyConfig(),
    ...(row.default_config || {}),
    engine_extra: {
      ...createDefaultFastbotExtra(),
      ...(row.default_config?.engine_extra || {}),
    },
  };
  tagsText.value = (row.target_selector?.tags || []).join(", ");
  recipientsText.value = (row.notify_config?.email_recipients || []).join(", ");
  drawerVisible.value = true;
}

function applyTemplate(tplId: string) {
  const tpl = templates.value.find((t) => t.id === tplId);
  if (tpl) {
    form.default_config = { ...createDefaultMonkeyConfig(), ...tpl.config };
    ElMessage.success(`已载入模板：${tpl.name}`);
  }
}

function onApkChange(apkId: string | null) {
  if (!apkId) return;
  const apk = apks.value.find((a) => a.id === apkId);
  if (apk?.package_name) {
    form.default_config.package_name = apk.package_name;
  }
}

async function saveSchedule() {
  if (!form.name.trim()) {
    ElMessage.warning("请填写计划名称");
    return;
  }
  if (!form.cron_expr.trim()) {
    ElMessage.warning("请填写 Cron 表达式");
    return;
  }
  if (calcPctSum(form.default_config) > 100) {
    ElMessage.error("事件百分比总和不能超过 100%");
    return;
  }

  const tags = tagsText.value
    .split(/[,，]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const recipients = recipientsText.value
    .split(/[,;\n]/)
    .map((s) => s.trim())
    .filter(Boolean);

  const payload = {
    name: form.name,
    description: form.description,
    cron_expr: form.cron_expr,
    timezone: form.timezone,
    enabled: form.enabled,
    engine_type: form.engine_type,
    apk_id: form.apk_id || null,
    target_selector: {
      mode: form.target_selector.mode,
      serials: form.target_selector.serials,
      tags,
    },
    default_config: form.default_config,
    notify_config: recipients.length > 0 ? { email_recipients: recipients } : null,
  };

  saving.value = true;
  try {
    if (editingId.value) {
      await http.put(`/schedules/${editingId.value}`, payload);
      ElMessage.success("定时计划已更新");
    } else {
      await http.post("/schedules", payload);
      ElMessage.success("定时计划已创建");
    }
    drawerVisible.value = false;
    await loadAll();
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "保存失败");
  } finally {
    saving.value = false;
  }
}

async function toggleEnabled(row: any) {
  await http.patch(`/schedules/${row.id}/toggle`);
  await loadAll();
}

async function triggerNow(row: any) {
  try {
    const { data } = await http.post(`/schedules/${row.id}/trigger`);
    ElMessage.success(`已触发执行，分配 ${data.device_count} 台设备`);
    await loadAll();
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "触发失败");
  }
}

async function removeSchedule(row: any) {
  await ElMessageBox.confirm(`确认删除定时计划「${row.name}」？`, "确认删除", {
    type: "warning",
  });
  await http.delete(`/schedules/${row.id}`);
  ElMessage.success("已删除");
  await loadAll();
}

onMounted(loadAll);
</script>

<style scoped>
.mh-schedules {
  min-width: 0;
}

.mh-cell-strong {
  font-weight: 600;
  color: var(--ink);
}

.mh-cell-sub {
  margin-top: 2px;
  font-size: 14.5px;
  color: var(--ink-3);
}

.mh-cron {
  font-size: 16.5px;
  color: var(--ink);
  letter-spacing: 0.02em;
}

.mh-chip-list {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.mh-last-run {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

.mh-last-error {
  margin-top: 3px;
  font-size: 15px;
  color: var(--crit);
  line-height: 1.5;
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

.mh-inline-control {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.mh-flex-1 {
  flex: 1;
  min-width: 0;
}

.mh-w-full {
  width: 100%;
}

.mh-form-section {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 14px 0 10px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
  font-size: 17px;
  font-weight: 700;
  color: var(--ink);
}

.mh-form-section-index {
  padding: 2px 6px;
  border: 1px solid var(--rule-strong);
  border-radius: 3px;
  background: var(--surface-tint);
  font-size: 13px;
  letter-spacing: 0.05em;
  color: var(--ink-3);
  font-weight: 500;
}
</style>
