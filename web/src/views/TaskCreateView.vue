<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">新建多机稳定性压测任务</h2>
        <p class="page-subtitle">配置全局默认参数后，可为任意单台设备独立覆写压测时长、事件数、频率或随机种子</p>
      </div>
      <el-button type="primary" size="large" :loading="submitting" @click="submitTask">
        立即下发压测 ({{ selectedDevices.length }} 台设备)
      </el-button>
    </div>

    <el-card shadow="never" style="margin-bottom: 18px">
      <template #header>1. 基础信息与模板加载</template>
      <el-form label-position="top">
        <el-row :gutter="16">
          <el-col :span="10">
            <el-form-item label="任务名称" required>
              <el-input v-model="taskName" placeholder="例如：版本 v2.3.0 夜间多机稳态压测" />
            </el-form-item>
          </el-col>
          <el-col :span="7">
            <el-form-item label="执行引擎 (可插拔架构)">
              <el-select v-model="engineType" style="width: 100%" @change="onEngineChange">
                <el-option value="adb_monkey" label="原生 ADB Monkey (已就绪)" />
                <el-option value="fastbot" label="Fastbot_Android 智能遍历 (已就绪)" />
                <el-option value="maxim" label="Maxim 智能遍历 (预留)" disabled />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="7">
            <el-form-item label="快速加载参数模板">
              <el-select v-model="selectedTemplateId" placeholder="选择模板覆盖下方默认参数" clearable style="width: 100%" @change="applyTemplate">
                <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="自动安装 APK (可选，支持解析包名与 MD5 缓存复用)">
              <div style="display: flex; gap: 8px; width: 100%; align-items: center">
                <el-select
                  v-model="selectedApkId"
                  placeholder="不安装（直接压测已装应用）或选择已上传 APK"
                  clearable
                  style="flex: 1"
                  @change="onApkChange"
                >
                  <el-option
                    v-for="a in apks"
                    :key="a.id"
                    :label="`${a.filename}${a.package_name ? ' (' + a.package_name + ')' : ''}`"
                    :value="a.id"
                  />
                </el-select>
                <el-upload
                  :show-file-list="false"
                  accept=".apk"
                  :http-request="handleApkUpload"
                >
                  <el-button :loading="apkUploading">上传 APK</el-button>
                </el-upload>
              </div>
              <div v-if="selectedApk" style="font-size: 12px; color: var(--text-muted); margin-top: 4px">
                包名: <span class="mono">{{ selectedApk.package_name || "未解析到" }}</span> ·
                版本: {{ selectedApk.version_name || "-" }} ·
                MD5: <span class="mono">{{ selectedApk.md5.slice(0, 12) }}...</span>
              </div>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="邮件告警收件人覆盖 (可选，留空使用全局告警配置)">
              <el-input
                v-model="alertRecipientsText"
                placeholder="多个邮箱用逗号分隔，例如 qa@company.com, dev@company.com"
              />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <FastbotBundleCard v-if="engineType === 'fastbot'" style="margin-top: 8px" />
    </el-card>

    <el-card shadow="never" style="margin-bottom: 18px">
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>2. 全局默认参数配置</span>
          <el-button
            v-if="selectedDevices.length > 0"
            size="small"
            plain
            :loading="pkgLoading"
            @click="fetchPackagesFromFirstSelected"
          >
            从已选首台设备拉取应用包名
          </el-button>
        </div>
      </template>
      <el-form label-position="top">
        <MonkeyConfigForm
          v-model="defaultConfig"
          :engine-type="engineType"
          :available-packages="availablePackages"
        />
      </el-form>
    </el-card>

    <el-card shadow="never">
      <template #header>
        <div style="display: flex; justify-content: space-between; align-items: center">
          <span>3. 选择目标设备 & 单机差异化配置 ({{ selectedDevices.length }} / {{ idleDevices.length }} 空闲可选)</span>
          <el-button size="small" @click="loadDevices">刷新设备</el-button>
        </div>
      </template>

      <el-table
        ref="tableRef"
        :data="devices"
        row-key="serial"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="50" :selectable="(row: any) => row.status === 'IDLE'" />
        <el-table-column prop="serial" label="设备 Serial" min-width="155">
          <template #default="{ row }"><span class="mono">{{ row.serial }}</span></template>
        </el-table-column>
        <el-table-column label="机型 / 系统" min-width="170">
          <template #default="{ row }">
            <div>{{ `${row.brand} ${row.model}`.trim() || "-" }}</div>
            <div style="font-size: 12px; color: var(--text-muted)">
              {{ row.android_version ? `Android ${row.android_version}` : "" }} · {{ row.agent_name }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="105">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="生效配置预览" min-width="260">
          <template #default="{ row }">
            <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap">
              <el-tag v-if="overrides[row.serial]" type="warning" size="small">已自定义覆写</el-tag>
              <el-tag v-else type="info" size="small" effect="plain">继承全局默认</el-tag>
              <span class="mono" style="font-size: 12px">
                {{ effectiveOf(row.serial).package_name || "整机" }} ·
                {{
                  effectiveOf(row.serial).stop_mode === "duration"
                    ? `${effectiveOf(row.serial).duration_sec}s`
                    : `${effectiveOf(row.serial).event_count}次`
                }}
                · {{ effectiveOf(row.serial).throttle_ms }}ms
                <template v-if="effectiveOf(row.serial).seed !== null">· seed={{ effectiveOf(row.serial).seed }}</template>
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="单机配置操作" width="210" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :disabled="row.status !== 'IDLE'" @click="openOverrideDrawer(row)">
              单独配置
            </el-button>
            <el-button
              v-if="overrides[row.serial]"
              link
              type="warning"
              @click="resetOverride(row.serial)"
            >
              恢复默认
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer
      v-model="drawerVisible"
      :title="`单机差异化参数配置 · ${editingSerial}`"
      size="780px"
    >
      <p style="margin-top: 0; color: var(--text-muted)">
        仅针对设备 <strong class="mono">{{ editingSerial }}</strong> 生效，不影响其他设备或全局模板。
      </p>
      <el-form label-position="top">
        <MonkeyConfigForm
          v-model="editingConfig"
          :engine-type="engineType"
          :available-packages="availablePackages"
          :preview-serial="editingSerial"
        />
      </el-form>
      <template #footer>
        <el-button @click="drawerVisible = false">取消</el-button>
        <el-button type="primary" @click="saveOverride">保存该设备参数</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";
import FastbotBundleCard from "@/components/FastbotBundleCard.vue";
import MonkeyConfigForm from "@/components/MonkeyConfigForm.vue";
import {
  calcPctSum,
  createDefaultFastbotExtra,
  createDefaultMonkeyConfig,
  statusTagType,
  type EngineType,
  type MonkeyConfig,
} from "@/types/monkey";

const router = useRouter();
const taskName = ref(`稳定性压测-${new Date().toLocaleDateString()}`);
const engineType = ref<EngineType>("adb_monkey");
const selectedTemplateId = ref("");
const templates = ref<any[]>([]);
const apks = ref<any[]>([]);
const selectedApkId = ref<string>("");
const apkUploading = ref(false);
const alertRecipientsText = ref("");
const devices = ref<any[]>([]);
const selectedDevices = ref<any[]>([]);
const defaultConfig = ref<MonkeyConfig>(createDefaultMonkeyConfig());
const overrides = reactive<Record<string, MonkeyConfig>>({});

const selectedApk = computed(() => apks.value.find((a) => a.id === selectedApkId.value) || null);

const availablePackages = ref<string[]>([]);
const pkgLoading = ref(false);
const submitting = ref(false);

const drawerVisible = ref(false);
const editingSerial = ref("");
const editingConfig = ref<MonkeyConfig>(createDefaultMonkeyConfig());

const idleDevices = computed(() => devices.value.filter((d) => d.status === "IDLE"));

function effectiveOf(serial: string): MonkeyConfig {
  return overrides[serial] || defaultConfig.value;
}

function onSelectionChange(rows: any[]) {
  selectedDevices.value = rows;
}

function onEngineChange(nextEngine: EngineType) {
  if (nextEngine === "fastbot") {
    defaultConfig.value.stop_mode = "duration";
    if (defaultConfig.value.throttle_ms === 300) {
      defaultConfig.value.throttle_ms = 500;
    }
    if (!defaultConfig.value.engine_extra) {
      defaultConfig.value.engine_extra = createDefaultFastbotExtra();
    }
  }
}

function applyTemplate(tplId: string) {
  const tpl = templates.value.find((t) => t.id === tplId);
  if (tpl) {
    if (tpl.engine_type === "fastbot" || tpl.engine_type === "adb_monkey") {
      engineType.value = tpl.engine_type;
    }
    defaultConfig.value = {
      ...createDefaultMonkeyConfig(),
      ...tpl.config,
      engine_extra: {
        ...createDefaultFastbotExtra(),
        ...(tpl.config?.engine_extra || {}),
      },
    };
    ElMessage.success(`已载入模板：${tpl.name}`);
  }
}

function openOverrideDrawer(row: any) {
  editingSerial.value = row.serial;
  editingConfig.value = { ...(overrides[row.serial] || defaultConfig.value) };
  drawerVisible.value = true;
}

function saveOverride() {
  if (calcPctSum(editingConfig.value) > 100) {
    ElMessage.error("事件百分比总和不能超过 100%");
    return;
  }
  overrides[editingSerial.value] = { ...editingConfig.value };
  drawerVisible.value = false;
  ElMessage.success(`已保存 ${editingSerial.value} 的独立配置`);
}

function resetOverride(serial: string) {
  delete overrides[serial];
}

async function fetchPackagesFromFirstSelected() {
  const target = selectedDevices.value[0];
  if (!target) return;
  pkgLoading.value = true;
  try {
    const { data } = await http.get(`/devices/${encodeURIComponent(target.serial)}/packages`);
    availablePackages.value = data.packages || [];
    if (availablePackages.value.length === 0) {
      ElMessage.info("未获取到第三方应用包名");
    } else {
      ElMessage.success(`已拉取 ${availablePackages.value.length} 个第三方应用包名`);
    }
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "拉取包名失败");
  } finally {
    pkgLoading.value = false;
  }
}

async function loadDevices() {
  const { data } = await http.get("/devices");
  devices.value = data;
}

function onApkChange(apkId: string) {
  const apk = apks.value.find((a) => a.id === apkId);
  if (apk?.package_name) {
    defaultConfig.value.package_name = apk.package_name;
    ElMessage.info(`已自动填充包名：${apk.package_name}`);
  }
}

async function handleApkUpload(options: any) {
  apkUploading.value = true;
  try {
    const fd = new FormData();
    fd.append("file", options.file);
    const { data } = await http.post("/apks/upload", fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    const idx = apks.value.findIndex((a) => a.id === data.id);
    if (idx >= 0) {
      apks.value[idx] = data;
    } else {
      apks.value.unshift(data);
    }
    selectedApkId.value = data.id;
    onApkChange(data.id);
    ElMessage.success(data.deduplicated ? "命中 MD5 缓存，已秒传复用 APK" : "APK 上传并解析成功");
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "APK 上传失败");
  } finally {
    apkUploading.value = false;
  }
}

async function submitTask() {
  if (!taskName.value.trim()) {
    ElMessage.warning("请填写任务名称");
    return;
  }
  if (selectedDevices.value.length === 0) {
    ElMessage.warning("请至少勾选一台 IDLE 状态设备");
    return;
  }
  if (engineType.value === "fastbot" && !defaultConfig.value.package_name.trim() && !selectedApkId.value) {
    ElMessage.warning("Fastbot 引擎必须填写目标应用包名或选择已上传 APK");
    return;
  }
  if (calcPctSum(defaultConfig.value) > 100) {
    ElMessage.error("全局事件百分比总和不能超过 100%");
    return;
  }
  submitting.value = true;
  try {
    const extraRecipients = alertRecipientsText.value
      .split(/[,;\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    const payload: Record<string, any> = {
      name: taskName.value,
      engine_type: engineType.value,
      default_config: defaultConfig.value,
      apk_id: selectedApkId.value || null,
      notify_config: extraRecipients.length > 0 ? { email_recipients: extraRecipients } : null,
      devices: selectedDevices.value.map((d) => ({
        serial: d.serial,
        override_config: overrides[d.serial] || null,
      })),
    };
    const { data } = await http.post("/tasks", payload);
    ElMessage.success("任务已下发");
    router.push(`/tasks/${data.id}`);
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "任务创建失败");
  } finally {
    submitting.value = false;
  }
}

onMounted(async () => {
  const [tRes, aRes] = await Promise.all([
    http.get("/templates"),
    http.get("/apks"),
    loadDevices(),
  ]);
  templates.value = tRes.data;
  apks.value = aRes.data;
});
</script>
