<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">定时压测调度</h2>
        <p class="page-subtitle">基于 APScheduler 的持久化 Cron 定时压测计划，支持按标签/设备列表动态选取空闲设备</p>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="loadAll" :loading="loading">刷新</el-button>
        <el-button type="primary" @click="openCreate">新建定时计划</el-button>
      </div>
    </div>

    <el-card shadow="never">
      <el-table :data="schedules" v-loading="loading">
        <el-table-column prop="name" label="计划名称" min-width="180" show-overflow-tooltip />
        <el-table-column label="Cron 表达式" width="165">
          <template #default="{ row }">
            <div class="mono">{{ row.cron_expr }}</div>
            <div style="font-size: 11.5px; color: var(--text-muted)">{{ row.timezone }}</div>
          </template>
        </el-table-column>
        <el-table-column label="设备选取策略" min-width="190">
          <template #default="{ row }">
            <template v-if="row.target_selector?.mode === 'tags'">
              <el-tag size="small" type="info" effect="plain">标签匹配</el-tag>
              <span style="margin-left: 6px; font-size: 12.5px">
                {{ (row.target_selector.tags || []).join(", ") || "-" }}
              </span>
            </template>
            <template v-else-if="row.target_selector?.mode === 'serials'">
              <el-tag size="small" type="info" effect="plain">指定设备</el-tag>
              <span class="mono" style="margin-left: 6px; font-size: 12px">
                {{ (row.target_selector.serials || []).length }} 台
              </span>
            </template>
            <template v-else>
              <el-tag size="small" type="success" effect="plain">全部在线空闲设备</el-tag>
            </template>
          </template>
        </el-table-column>
        <el-table-column label="目标包名" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mono">{{ row.default_config?.package_name || "整机" }}</span>
          </template>
        </el-table-column>
        <el-table-column label="启用" width="85">
          <template #default="{ row }">
            <el-switch :model-value="row.enabled" @change="toggleEnabled(row)" />
          </template>
        </el-table-column>
        <el-table-column label="下次触发" width="175">
          <template #default="{ row }">
            {{ row.next_run_at ? new Date(row.next_run_at).toLocaleString() : "-" }}
          </template>
        </el-table-column>
        <el-table-column label="最近执行" min-width="180">
          <template #default="{ row }">
            <div v-if="row.last_task_id" style="display: flex; align-items: center; gap: 6px">
              <el-tag v-if="row.last_task_status" :type="statusTagType(row.last_task_status)" size="small">
                {{ row.last_task_status }}
              </el-tag>
              <el-button link type="primary" size="small" @click="$router.push(`/tasks/${row.last_task_id}`)">
                查看任务
              </el-button>
            </div>
            <div v-if="row.last_error" style="font-size: 12px; color: #dc2626">
              {{ row.last_error }}
            </div>
            <span v-if="!row.last_task_id && !row.last_error" style="color: var(--text-muted)">尚未触发</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="210" fixed="right">
          <template #default="{ row }">
            <el-button link type="success" @click="triggerNow(row)">立即触发</el-button>
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="removeSchedule(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer
      v-model="drawerVisible"
      :title="editingId ? '编辑定时压测计划' : '新建定时压测计划'"
      size="840px"
    >
      <el-form label-position="top">
        <el-row :gutter="16">
          <el-col :span="10">
            <el-form-item label="计划名称" required>
              <el-input v-model="form.name" placeholder="例如：夜间 2 点主干回归稳态压测" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="Cron 表达式 (5位: 分 时 日 月 周)" required>
              <el-input v-model="form.cron_expr" placeholder="0 2 * * *" class="mono">
                <template #append>
                  <el-select
                    placeholder="常用"
                    style="width: 90px"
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
          <el-col :span="6">
            <el-form-item label="时区 & 开关">
              <div style="display: flex; gap: 10px; align-items: center">
                <el-input v-model="form.timezone" style="flex: 1" />
                <el-switch v-model="form.enabled" />
              </div>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="目标设备选取模式">
              <el-radio-group v-model="form.target_selector.mode">
                <el-radio-button value="all_idle">全部在线空闲机</el-radio-button>
                <el-radio-button value="tags">按标签匹配</el-radio-button>
                <el-radio-button value="serials">指定设备列表</el-radio-button>
              </el-radio-group>
            </el-form-item>
          </el-col>
          <el-col :span="12" v-if="form.target_selector.mode === 'tags'">
            <el-form-item label="匹配设备标签 (逗号分隔，例如 nightly, 旗舰机)">
              <el-input v-model="tagsText" placeholder="nightly" />
            </el-form-item>
          </el-col>
          <el-col :span="12" v-if="form.target_selector.mode === 'serials'">
            <el-form-item label="选择指定设备">
              <el-select
                v-model="form.target_selector.serials"
                multiple
                filterable
                placeholder="勾选目标设备 SN"
                style="width: 100%"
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

        <el-row :gutter="16">
          <el-col :span="6">
            <el-form-item label="执行引擎">
              <el-select v-model="form.engine_type" style="width: 100%">
                <el-option value="adb_monkey" label="原生 ADB Monkey" />
                <el-option value="fastbot" label="Fastbot_Android" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="6">
            <el-form-item label="快速加载参数模板">
              <el-select placeholder="选择模板覆盖参数" clearable style="width: 100%" @change="applyTemplate">
                <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="6">
            <el-form-item label="自动安装 APK (可选)">
              <el-select v-model="form.apk_id" clearable placeholder="不安装" style="width: 100%" @change="onApkChange">
                <el-option
                  v-for="a in apks"
                  :key="a.id"
                  :label="`${a.filename}${a.package_name ? ' (' + a.package_name + ')' : ''}`"
                  :value="a.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="6">
            <el-form-item label="邮件收件人覆盖 (可选)">
              <el-input v-model="recipientsText" placeholder="留空使用全局邮件告警收件人" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-divider content-position="left">引擎压测参数</el-divider>
        <MonkeyConfigForm v-model="form.default_config" :engine-type="form.engine_type" />
      </el-form>

      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveSchedule">保存定时计划</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import MonkeyConfigForm from "@/components/MonkeyConfigForm.vue";
import {
  calcPctSum,
  createDefaultFastbotExtra,
  createDefaultMonkeyConfig,
  statusTagType,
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
