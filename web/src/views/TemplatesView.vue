<template>
  <div class="mh-templates">
    <PageIntro
      description="预设常用稳定性压测参数模板，创建任务时一键引用并支持单机微调；模板配置与任务、定时计划共用同一参数模型。"
    >
      <button type="button" class="mh-btn is-primary" @click="openCreate">新建参数模板</button>
    </PageIntro>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span>参数模板库 · TEMPLATES ({{ templates.length }})</span>
        <span class="mh-head-meta mono">{{ fastbotCount }} FASTBOT · {{ templates.length - fastbotCount }} ADB_MONKEY</span>
      </div>

      <el-table :data="templates" v-loading="loading">
        <el-table-column label="模板名称" min-width="190">
          <template #default="{ row }">
            <div class="mh-cell-strong">{{ row.name }}</div>
          </template>
        </el-table-column>
        <el-table-column label="引擎" width="132">
          <template #default="{ row }">
            <span class="mh-chip mono" :class="{ 'is-dispatch': row.engine_type === 'fastbot' }">
              {{ row.engine_type }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="240">
          <template #default="{ row }">
            <span class="mh-cell-sub">{{ row.description || "—" }}</span>
          </template>
        </el-table-column>
        <el-table-column label="停止条件" width="180">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">
              <template v-if="row.config.stop_mode === 'duration'">时长 {{ row.config.duration_sec }}s</template>
              <template v-else-if="row.config.stop_mode === 'events'">事件 {{ row.config.event_count }}</template>
              <template v-else>{{ row.config.duration_sec }}s / {{ row.config.event_count }} 事件</template>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="Throttle" width="110">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ row.config.throttle_ms }} ms</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <span class="mh-row-actions">
              <button type="button" class="mh-btn is-sm is-ghost" @click="openEdit(row)">编辑</button>
              <button type="button" class="mh-btn is-sm is-ghost mh-danger-text" @click="remove(row)">
                删除
              </button>
            </span>
          </template>
        </el-table-column>
        <template #empty>
          <div class="mh-empty">
            <div><strong>暂无参数模板</strong></div>
            <div>创建模板后，可在新建任务与定时计划中一键载入。</div>
          </div>
        </template>
      </el-table>
    </section>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑参数模板' : '新建参数模板'"
      width="880px"
      top="4vh"
    >
      <el-form label-position="top">
        <el-row :gutter="14">
          <el-col :xs="24" :md="10">
            <el-form-item label="模板名称" required>
              <el-input v-model="form.name" placeholder="例如：夜间 4 小时稳态压测" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="适用引擎">
              <el-select v-model="form.engine_type" class="mh-w-full">
                <el-option value="adb_monkey" label="adb_monkey" />
                <el-option value="fastbot" label="fastbot" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="8">
            <el-form-item label="说明">
              <el-input v-model="form.description" placeholder="适用场景说明" />
            </el-form-item>
          </el-col>
        </el-row>
        <MonkeyConfigForm v-model="form.config" :engine-type="form.engine_type" />
      </el-form>
      <template #footer>
        <button type="button" class="mh-btn" @click="dialogVisible = false">取消</button>
        <button type="button" class="mh-btn is-primary" :disabled="saving" @click="save">
          {{ saving ? "保存中…" : "保存模板" }}
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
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
const templates = ref<any[]>([]);
const dialogVisible = ref(false);
const editingId = ref<string | null>(null);

const fastbotCount = computed(
  () => templates.value.filter((t) => t.engine_type === "fastbot").length
);

const form = reactive<{
  name: string;
  description: string;
  engine_type: EngineType;
  config: MonkeyConfig;
}>({
  name: "",
  description: "",
  engine_type: "adb_monkey",
  config: createDefaultMonkeyConfig(),
});

async function load() {
  loading.value = true;
  try {
    const { data } = await http.get("/templates");
    templates.value = data;
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editingId.value = null;
  form.name = "";
  form.description = "";
  form.engine_type = "adb_monkey";
  form.config = createDefaultMonkeyConfig();
  dialogVisible.value = true;
}

function openEdit(row: any) {
  editingId.value = row.id;
  form.name = row.name;
  form.description = row.description || "";
  form.engine_type = (row.engine_type || "adb_monkey") as EngineType;
  form.config = {
    ...createDefaultMonkeyConfig(),
    ...row.config,
    engine_extra: {
      ...createDefaultFastbotExtra(),
      ...(row.config?.engine_extra || {}),
    },
  };
  dialogVisible.value = true;
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning("请填写模板名称");
    return;
  }
  if (calcPctSum(form.config) > 100) {
    ElMessage.error("事件百分比总和不能超过 100%");
    return;
  }
  saving.value = true;
  try {
    const payload = {
      name: form.name,
      description: form.description,
      engine_type: form.engine_type,
      config: form.config,
    };
    if (editingId.value) {
      await http.put(`/templates/${editingId.value}`, payload);
      ElMessage.success("模板已更新");
    } else {
      await http.post("/templates", payload);
      ElMessage.success("模板已创建");
    }
    dialogVisible.value = false;
    await load();
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "保存失败");
  } finally {
    saving.value = false;
  }
}

async function remove(row: any) {
  await ElMessageBox.confirm(`确认删除模板 "${row.name}"？`, "确认删除", { type: "warning" });
  await http.delete(`/templates/${row.id}`);
  ElMessage.success("已删除");
  await load();
}

onMounted(load);
</script>

<style scoped>
.mh-templates {
  min-width: 0;
}

.mh-cell-strong {
  font-weight: 600;
  color: var(--ink);
}

.mh-cell-sub {
  font-size: 10px;
  color: var(--ink-3);
}

.mh-row-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.mh-danger-text {
  color: var(--crit) !important;
}

.mh-w-full {
  width: 100%;
}
</style>
