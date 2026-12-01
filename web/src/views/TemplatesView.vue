<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">参数模板库</h2>
        <p class="page-subtitle">预设常用稳定性压测参数模板，创建任务时一键引用并支持单机微调</p>
      </div>
      <el-button type="primary" @click="openCreate">新建参数模板</el-button>
    </div>

    <el-card shadow="never">
      <el-table :data="templates" v-loading="loading">
        <el-table-column prop="name" label="模板名称" min-width="180" />
        <el-table-column prop="engine_type" label="引擎" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="row.engine_type === 'fastbot' ? 'success' : 'info'" effect="plain">
              {{ row.engine_type }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="220" />
        <el-table-column label="停止条件" width="170">
          <template #default="{ row }">
            <span v-if="row.config.stop_mode === 'duration'">时长 {{ row.config.duration_sec }}s</span>
            <span v-else-if="row.config.stop_mode === 'events'">事件 {{ row.config.event_count }}</span>
            <span v-else>{{ row.config.duration_sec }}s / {{ row.config.event_count }} 事件</span>
          </template>
        </el-table-column>
        <el-table-column label="Throttle" width="110">
          <template #default="{ row }">{{ row.config.throttle_ms }} ms</template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑参数模板' : '新建参数模板'" width="860px" top="4vh">
      <el-form label-position="top">
        <el-row :gutter="16">
          <el-col :span="10">
            <el-form-item label="模板名称" required>
              <el-input v-model="form.name" placeholder="例如：夜间 4 小时稳态压测" />
            </el-form-item>
          </el-col>
          <el-col :span="6">
            <el-form-item label="适用引擎">
              <el-select v-model="form.engine_type" style="width: 100%">
                <el-option value="adb_monkey" label="adb_monkey" />
                <el-option value="fastbot" label="fastbot" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="说明">
              <el-input v-model="form.description" placeholder="适用场景说明" />
            </el-form-item>
          </el-col>
        </el-row>
        <MonkeyConfigForm v-model="form.config" :engine-type="form.engine_type" />
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存模板</el-button>
      </template>
    </el-dialog>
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
  type EngineType,
  type MonkeyConfig,
} from "@/types/monkey";

const loading = ref(false);
const saving = ref(false);
const templates = ref<any[]>([]);
const dialogVisible = ref(false);
const editingId = ref<string | null>(null);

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
