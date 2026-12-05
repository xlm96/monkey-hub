<template>
  <div class="mh-create">
    <PageIntro
      description="配置全局默认参数后，可为任意单台设备独立覆写压测时长、事件数、频率或随机种子；命令预览随参数实时生成。"
    >
      <span class="mh-create-summary mono">
        {{ selectedDevices.length }} DEV · {{ engineType }}
      </span>
      <button type="button" class="mh-btn is-primary" :disabled="submitting" @click="submitTask">
        {{ submitting ? "下发中…" : `立即下发压测 (${selectedDevices.length} 台)` }}
      </button>
    </PageIntro>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span class="mh-step"><span class="mh-step-index mono">01</span> 基础信息与模板加载</span>
        <span class="mh-head-meta">任务名称 / 引擎 / APK / 告警收件人</span>
      </div>
      <div class="mh-panel-body">
        <el-form label-position="top">
          <el-row :gutter="14">
            <el-col :xs="24" :md="10">
              <el-form-item label="任务名称" required>
                <el-input v-model="taskName" placeholder="例如：版本 v2.3.0 夜间多机稳态压测" />
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="7">
              <el-form-item label="执行引擎 (可插拔架构)">
                <el-select v-model="engineType" class="mh-w-full" @change="onEngineChange">
                  <el-option value="adb_monkey" label="原生 ADB Monkey (已就绪)" />
                  <el-option value="fastbot" label="Fastbot_Android 智能遍历 (已就绪)" />
                  <el-option value="maxim" label="Maxim 智能遍历 (预留)" disabled />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="7">
              <el-form-item label="快速加载参数模板">
                <el-select
                  v-model="selectedTemplateId"
                  placeholder="选择模板覆盖下方默认参数"
                  clearable
                  class="mh-w-full"
                  @change="applyTemplate"
                >
                  <el-option v-for="t in templates" :key="t.id" :label="t.name" :value="t.id" />
                </el-select>
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="14">
            <el-col :xs="24" :md="12">
              <el-form-item label="自动安装 APK (可选，支持解析包名与 MD5 缓存复用)">
                <div class="mh-apk-row">
                  <el-select
                    v-model="selectedApkId"
                    placeholder="不安装（直接压测已装应用）或选择已上传 APK"
                    clearable
                    class="mh-flex-1"
                    @change="onApkChange"
                  >
                    <el-option
                      v-for="a in apks"
                      :key="a.id"
                      :label="`${a.filename}${a.package_name ? ' (' + a.package_name + ')' : ''}`"
                      :value="a.id"
                    />
                  </el-select>
                  <el-upload :show-file-list="false" accept=".apk" :http-request="handleApkUpload">
                    <button type="button" class="mh-btn" :disabled="apkUploading">
                      {{ apkUploading ? "上传中…" : "上传 APK" }}
                    </button>
                  </el-upload>
                </div>
                <div v-if="selectedApk" class="mh-apk-meta">
                  包名: <span class="mono">{{ selectedApk.package_name || "未解析到" }}</span> ·
                  版本: {{ selectedApk.version_name || "—" }} ·
                  MD5: <span class="mono">{{ selectedApk.md5.slice(0, 12) }}…</span>
                </div>
              </el-form-item>
            </el-col>
            <el-col :xs="24" :md="12">
              <el-form-item label="邮件告警收件人覆盖 (可选，留空使用全局告警配置)">
                <el-input
                  v-model="alertRecipientsText"
                  placeholder="多个邮箱用逗号分隔，例如 qa@company.com, dev@company.com"
                />
              </el-form-item>
            </el-col>
          </el-row>
        </el-form>
        <FastbotBundleCard v-if="engineType === 'fastbot'" />
      </div>
    </section>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span class="mh-step"><span class="mh-step-index mono">02</span> 全局默认参数配置</span>
        <button
          v-if="selectedDevices.length > 0"
          type="button"
          class="mh-btn is-sm"
          :disabled="pkgLoading"
          @click="fetchPackagesFromFirstSelected"
        >
          {{ pkgLoading ? "拉取中…" : "从已选首台设备拉取应用包名" }}
        </button>
      </div>
      <div class="mh-panel-body">
        <el-form label-position="top">
          <MonkeyConfigForm
            v-model="defaultConfig"
            :engine-type="engineType"
            :available-packages="availablePackages"
          />
        </el-form>
      </div>
    </section>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span class="mh-step"><span class="mh-step-index mono">03</span> 选择目标设备 &amp; 单机差异化配置</span>
        <div class="mh-toolbar">
          <span class="mh-head-meta mono">
            {{ selectedDevices.length }} SELECTED / {{ idleDevices.length }} IDLE
          </span>
          <button type="button" class="mh-btn is-sm" @click="loadDevices">刷新设备</button>
        </div>
      </div>

      <el-table
        ref="tableRef"
        :data="devices"
        row-key="serial"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="46" :selectable="(row: any) => row.status === 'IDLE'" />
        <el-table-column label="设备 Serial" min-width="160">
          <template #default="{ row }"><span class="mono">{{ row.serial }}</span></template>
        </el-table-column>
        <el-table-column label="机型 / 系统" min-width="180">
          <template #default="{ row }">
            <div class="mh-cell-strong">{{ `${row.brand || ""} ${row.model || ""}`.trim() || "—" }}</div>
            <div class="mh-cell-sub mono">
              {{ row.android_version ? `Android ${row.android_version}` : "Android —" }} · {{ row.agent_name }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="104">
          <template #default="{ row }"><StatusStamp :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="生效配置预览" min-width="320">
          <template #default="{ row }">
            <div class="mh-effective">
              <span v-if="overrides[row.serial]" class="mh-stamp is-warn">OVERRIDE</span>
              <span v-else class="mh-stamp is-neutral">INHERIT</span>
              <span class="mono mh-effective-text">
                {{ effectiveOf(row.serial).package_name || "整机" }} ·
                {{
                  effectiveOf(row.serial).stop_mode === "duration"
                    ? `${effectiveOf(row.serial).duration_sec}s`
                    : `${effectiveOf(row.serial).event_count}次`
                }}
                · {{ effectiveOf(row.serial).throttle_ms }}ms
                <template v-if="effectiveOf(row.serial).seed !== null">
                  · seed={{ effectiveOf(row.serial).seed }}
                </template>
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="单机配置" width="190" fixed="right">
          <template #default="{ row }">
            <span class="mh-row-actions">
              <button
                type="button"
                class="mh-btn is-sm is-ghost"
                :disabled="row.status !== 'IDLE'"
                @click="openOverrideDrawer(row)"
              >
                单独配置
              </button>
              <button
                v-if="overrides[row.serial]"
                type="button"
                class="mh-btn is-sm is-ghost"
                @click="resetOverride(row.serial)"
              >
                恢复默认
              </button>
            </span>
          </template>
        </el-table-column>
        <template #empty>
          <div class="mh-empty">
            <div><strong>暂无可选设备</strong></div>
            <div>确认设备处于 IDLE 且宿主机 Agent 在线。</div>
          </div>
        </template>
      </el-table>

      <div class="mh-submit-bar">
        <span class="mh-submit-meta">
          已选 <strong class="mono">{{ selectedDevices.length }}</strong> 台设备 ·
          引擎 <span class="mono">{{ engineType }}</span> ·
          模板 <span class="mono">{{ selectedTemplateId || "未使用" }}</span>
        </span>
        <div class="mh-submit-actions">
          <button type="button" class="mh-btn" :disabled="savingTemplate" @click="saveAsTemplate">
            {{ savingTemplate ? "保存中…" : "保存模板" }}
          </button>
          <button type="button" class="mh-btn is-primary" :disabled="submitting" @click="submitTask">
            {{ submitting ? "下发中…" : `立即下发压测 (${selectedDevices.length} 台)` }}
          </button>
        </div>
      </div>
    </section>

    <el-drawer
      v-model="drawerVisible"
      :title="`单机差异化参数配置 · ${editingSerial}`"
      size="780px"
    >
      <p class="mh-drawer-hint">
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
        <button type="button" class="mh-btn" @click="drawerVisible = false">取消</button>
        <button type="button" class="mh-btn is-primary" @click="saveOverride">保存该设备参数</button>
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
import StatusStamp from "@/components/StatusStamp.vue";
import FastbotBundleCard from "@/components/FastbotBundleCard.vue";
import MonkeyConfigForm from "@/components/MonkeyConfigForm.vue";
import {
  calcPctSum,
  createDefaultFastbotExtra,
  createDefaultMonkeyConfig,
  type EngineType,
  type MonkeyConfig,
} from "@/types/monkey";

const router = useRouter();
const taskName = ref(`稳定性压测-${new Date().toLocaleDateString()}`);
const engineType = ref<EngineType>("adb_monkey");
const selectedTemplateId = ref("");
const templates = ref<any[]>([]);
const savingTemplate = ref(false);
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

async function saveAsTemplate() {
  if (calcPctSum(defaultConfig.value) > 100) {
    ElMessage.error("全局事件百分比总和不能超过 100%");
    return;
  }
  let templateName = "";
  try {
    const res = await ElMessageBox.prompt("请输入新增模板名称", "保存为参数模板", {
      confirmButtonText: "确认保存",
      cancelButtonText: "取消",
      inputPlaceholder: "例如：核心应用 30 分钟稳定性压测",
      inputValidator: (val: string) => (val && val.trim() ? true : "请输入模板名称"),
    });
    templateName = res.value.trim();
  } catch {
    return;
  }

  savingTemplate.value = true;
  try {
    const { data } = await http.post("/templates", {
      name: templateName,
      description: "",
      engine_type: engineType.value,
      config: JSON.parse(JSON.stringify(defaultConfig.value)),
    });
    templates.value.unshift(data);
    selectedTemplateId.value = data.id;
    ElMessage.success(`模板「${data.name}」已保存至参数模板库`);
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "保存模板失败");
  } finally {
    savingTemplate.value = false;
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

<style scoped>
.mh-create {
  min-width: 0;
}

.mh-create .mh-panel {
  margin-bottom: 12px;
}

.mh-create-summary {
  font-size: 14.5px;
  letter-spacing: 0.04em;
  color: var(--ink-3);
  white-space: nowrap;
}

.mh-step {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.mh-step-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 24px;
  padding: 0 6px;
  border: 1px solid var(--rule-strong);
  border-radius: 3px;
  background: var(--surface);
  color: var(--ink-3);
  font-size: 13px;
  letter-spacing: 0.05em;
}

.mh-w-full {
  width: 100%;
}

.mh-apk-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.mh-flex-1 {
  flex: 1;
  min-width: 0;
}

.mh-apk-meta {
  margin-top: 5px;
  font-size: 15px;
  color: var(--ink-3);
  line-height: 1.6;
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

.mh-effective {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.mh-effective-text {
  font-size: 15px;
  color: var(--ink-2);
}

.mh-row-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.mh-submit-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 12px;
  border-top: 1px solid var(--rule);
  background: var(--surface-tint);
}

.mh-submit-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.mh-submit-meta {
  font-size: 15.5px;
  color: var(--ink-3);
}

.mh-submit-meta strong {
  color: var(--ink);
}

.mh-drawer-hint {
  margin: 0 0 12px;
  font-size: 17px;
  color: var(--ink-3);
  line-height: 1.6;
}

.mh-drawer-hint strong {
  color: var(--ink-2);
}

@media (max-width: 760px) {
  .mh-apk-row {
    flex-wrap: wrap;
  }
}
</style>
