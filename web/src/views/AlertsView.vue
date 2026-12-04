<template>
  <div class="mh-alerts">
    <PageIntro
      description="配置 SMTP 发信服务器与自动化告警策略：任务完成汇总、首次 Crash/ANR、设备掉线、电池过温；发送记录最近 50 条可追溯。"
    >
      <button type="button" class="mh-btn" :disabled="loading" @click="loadAll">
        {{ loading ? "同步中…" : "刷新" }}
      </button>
      <button type="button" class="mh-btn is-primary" :disabled="saving" @click="saveConfig">
        {{ saving ? "保存中…" : "保存配置" }}
      </button>
    </PageIntro>

    <div class="mh-alerts-grid">
      <section class="mh-panel">
        <div class="mh-panel-head">
          <span>SMTP 邮箱服务器配置</span>
          <el-select
            placeholder="快速填充常用邮箱"
            size="small"
            class="mh-smtp-preset"
            @change="applySmtpPreset"
          >
            <el-option label="QQ 邮箱 (465 SSL)" value="qq" />
            <el-option label="163 邮箱 (465 SSL)" value="163" />
            <el-option label="企业微信邮箱 (465 SSL)" value="exmail" />
            <el-option label="Gmail (587 STARTTLS)" value="gmail" />
          </el-select>
        </div>
        <div class="mh-panel-body">
          <el-form label-position="top">
            <el-row :gutter="14">
              <el-col :xs="24" :sm="12">
                <el-form-item label="SMTP 服务器地址">
                  <el-input v-model="cfg.smtp_host" placeholder="例如 smtp.qq.com" />
                </el-form-item>
              </el-col>
              <el-col :xs="12" :sm="6">
                <el-form-item label="端口">
                  <el-input-number v-model="cfg.smtp_port" :min="1" :max="65535" class="mh-w-full" />
                </el-form-item>
              </el-col>
              <el-col :xs="12" :sm="6">
                <el-form-item label="加密协议">
                  <el-select v-model="encryptionMode" class="mh-w-full">
                    <el-option label="SSL/TLS" value="ssl" />
                    <el-option label="STARTTLS" value="starttls" />
                    <el-option label="明文" value="plain" />
                  </el-select>
                </el-form-item>
              </el-col>
            </el-row>

            <el-row :gutter="14">
              <el-col :xs="24" :sm="12">
                <el-form-item label="SMTP 登录账号">
                  <el-input v-model="cfg.smtp_username" placeholder="例如 bot@company.com" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :sm="12">
                <el-form-item label="SMTP 密码 / 授权码">
                  <el-input
                    v-model="smtpPasswordInput"
                    type="password"
                    show-password
                    :placeholder="cfg.has_password ? '已配置（留空则保持原密码不变）' : '请输入邮箱密码或授权码'"
                  />
                </el-form-item>
              </el-col>
            </el-row>

            <el-row :gutter="14">
              <el-col :xs="24" :sm="12">
                <el-form-item label="发件人显示邮箱 (留空默认使用登录账号)">
                  <el-input v-model="cfg.from_email" placeholder="例如 qa-alert@company.com" />
                </el-form-item>
              </el-col>
              <el-col :xs="24" :sm="12">
                <el-form-item label="发件人名称">
                  <el-input v-model="cfg.from_name" placeholder="MonkeyHub 压测告警" />
                </el-form-item>
              </el-col>
            </el-row>

            <el-form-item label="默认收件人列表 (多个邮箱用逗号或换行分隔)">
              <el-input
                v-model="recipientsText"
                type="textarea"
                :rows="2"
                placeholder="qa@company.com, dev@company.com"
              />
            </el-form-item>

            <div class="mh-test-row">
              <el-input
                v-model="testRecipient"
                placeholder="可选：测试收件邮箱（留空则发给默认收件人）"
                class="mh-test-input"
              />
              <button type="button" class="mh-btn" :disabled="testing" @click="sendTestEmail">
                {{ testing ? "发送中…" : "发送测试邮件" }}
              </button>
            </div>
          </el-form>
        </div>
      </section>

      <section class="mh-panel">
        <div class="mh-panel-head">
          <span>告警触发策略</span>
          <span class="mh-head-meta mono">{{ cfg.enabled ? "ENABLED" : "DISABLED" }}</span>
        </div>
        <div class="mh-panel-body">
          <el-form label-position="left" label-width="190px" class="mh-policy-form">
            <div class="mh-policy-row is-master">
              <span class="mh-policy-label">全局邮件告警总开关</span>
              <el-switch v-model="cfg.enabled" />
            </div>
            <div class="mh-policy-sep" />
            <div class="mh-policy-row">
              <span class="mh-policy-label">任务完成发送汇总报告</span>
              <el-switch v-model="cfg.notify_on_task_complete" />
            </div>
            <div class="mh-policy-row">
              <span class="mh-policy-label">仅当存在异常 / 失败时发送</span>
              <el-switch v-model="cfg.notify_only_on_issue" :disabled="!cfg.notify_on_task_complete" />
            </div>
            <div class="mh-policy-sep" />
            <div class="mh-policy-row">
              <span class="mh-policy-label">首次 Crash / ANR 实时告警</span>
              <el-switch v-model="cfg.notify_on_first_crash" />
            </div>
            <div class="mh-policy-row">
              <span class="mh-policy-label">压测中设备离线告警</span>
              <el-switch v-model="cfg.notify_on_device_offline" />
            </div>
            <div class="mh-policy-row">
              <span class="mh-policy-label">电池过温告警</span>
              <el-switch v-model="cfg.notify_on_high_temp" />
            </div>
            <div class="mh-policy-row">
              <span class="mh-policy-label">过温告警阈值 (℃)</span>
              <el-input-number
                v-model="cfg.temp_threshold_c"
                :min="30"
                :max="85"
                :step="1"
                :disabled="!cfg.notify_on_high_temp"
                class="mh-threshold-input"
              />
            </div>
          </el-form>
        </div>
      </section>
    </div>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span>邮件告警发送记录 · 最近 50 条</span>
        <span class="mh-head-meta mono">{{ logs.length }} LOGS</span>
      </div>
      <el-table :data="logs" size="small">
        <el-table-column label="时间" width="176">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ new Date(row.created_at).toLocaleString() }}</span>
          </template>
        </el-table-column>
        <el-table-column label="事件类型" width="170">
          <template #default="{ row }">
            <span class="mh-chip mono">{{ row.event_type }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="subject" label="邮件主题" min-width="280" show-overflow-tooltip />
        <el-table-column label="收件人" min-width="190" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="mh-cell-sub">{{ (row.recipients || []).join(", ") }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <StatusStamp
              :status="row.status"
              :label="row.status === 'SENT' ? 'SENT' : 'FAILED'"
            />
          </template>
        </el-table-column>
        <el-table-column label="失败原因" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">
            <span :class="row.error_msg ? 'mh-error-text' : 'mh-cell-sub'">{{ row.error_msg || "—" }}</span>
          </template>
        </el-table-column>
        <template #empty>
          <div class="mh-empty">
            <div><strong>暂无告警发送记录</strong></div>
            <div>保存 SMTP 配置后可发送测试邮件验证链路。</div>
          </div>
        </template>
      </el-table>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
import StatusStamp from "@/components/StatusStamp.vue";

const loading = ref(false);
const saving = ref(false);
const testing = ref(false);
const logs = ref<any[]>([]);
const smtpPasswordInput = ref("");
const recipientsText = ref("");
const testRecipient = ref("");

const cfg = reactive({
  enabled: false,
  smtp_host: "",
  smtp_port: 465,
  use_ssl: true,
  use_starttls: false,
  smtp_username: "",
  has_password: false,
  from_email: "",
  from_name: "MonkeyHub 压测告警",
  notify_on_task_complete: true,
  notify_only_on_issue: false,
  notify_on_first_crash: true,
  notify_on_device_offline: true,
  notify_on_high_temp: true,
  temp_threshold_c: 45,
});

const encryptionMode = computed({
  get() {
    if (cfg.use_ssl) return "ssl";
    if (cfg.use_starttls) return "starttls";
    return "plain";
  },
  set(val: string) {
    cfg.use_ssl = val === "ssl";
    cfg.use_starttls = val === "starttls";
  },
});

function applySmtpPreset(preset: string) {
  if (preset === "qq") {
    cfg.smtp_host = "smtp.qq.com";
    cfg.smtp_port = 465;
    encryptionMode.value = "ssl";
  } else if (preset === "163") {
    cfg.smtp_host = "smtp.163.com";
    cfg.smtp_port = 465;
    encryptionMode.value = "ssl";
  } else if (preset === "exmail") {
    cfg.smtp_host = "smtp.exmail.qq.com";
    cfg.smtp_port = 465;
    encryptionMode.value = "ssl";
  } else if (preset === "gmail") {
    cfg.smtp_host = "smtp.gmail.com";
    cfg.smtp_port = 587;
    encryptionMode.value = "starttls";
  }
}

async function loadAll() {
  loading.value = true;
  try {
    const [cRes, lRes] = await Promise.all([
      http.get("/alerts/config"),
      http.get("/alerts/logs"),
    ]);
    Object.assign(cfg, cRes.data);
    recipientsText.value = (cRes.data.default_recipients || []).join(", ");
    smtpPasswordInput.value = "";
    logs.value = lRes.data;
  } finally {
    loading.value = false;
  }
}

async function saveConfig(): Promise<boolean> {
  saving.value = true;
  try {
    const recipients = recipientsText.value
      .split(/[,;\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    const payload: Record<string, any> = {
      enabled: cfg.enabled,
      smtp_host: cfg.smtp_host,
      smtp_port: cfg.smtp_port,
      use_ssl: cfg.use_ssl,
      use_starttls: cfg.use_starttls,
      smtp_username: cfg.smtp_username,
      from_email: cfg.from_email,
      from_name: cfg.from_name,
      default_recipients: recipients,
      notify_on_task_complete: cfg.notify_on_task_complete,
      notify_only_on_issue: cfg.notify_only_on_issue,
      notify_on_first_crash: cfg.notify_on_first_crash,
      notify_on_device_offline: cfg.notify_on_device_offline,
      notify_on_high_temp: cfg.notify_on_high_temp,
      temp_threshold_c: cfg.temp_threshold_c,
    };
    if (smtpPasswordInput.value) {
      payload.smtp_password = smtpPasswordInput.value;
    }
    const { data } = await http.put("/alerts/config", payload);
    Object.assign(cfg, data);
    smtpPasswordInput.value = "";
    ElMessage.success("邮件告警配置已保存");
    return true;
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "保存失败");
    return false;
  } finally {
    saving.value = false;
  }
}

async function sendTestEmail() {
  const saved = await saveConfig();
  if (!saved) return;
  testing.value = true;
  try {
    const recipients = testRecipient.value
      .split(/[,;\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
    await http.post("/alerts/test", {
      recipients: recipients.length > 0 ? recipients : null,
    });
    ElMessage.success("测试邮件已发送，请查收邮箱");
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "测试邮件发送失败");
  } finally {
    testing.value = false;
    await loadAll();
  }
}

onMounted(loadAll);
</script>

<style scoped>
.mh-alerts {
  min-width: 0;
}

.mh-alerts-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: 12px;
  margin-bottom: 12px;
  align-items: start;
}

.mh-smtp-preset {
  width: 178px;
}

.mh-w-full {
  width: 100%;
}

.mh-test-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.mh-test-input {
  max-width: 360px;
  flex: 1;
}

.mh-policy-form {
  display: flex;
  flex-direction: column;
}

.mh-policy-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 34px;
  padding: 3px 0;
  border-bottom: 1px solid var(--row-sep);
}

.mh-policy-row:last-child {
  border-bottom: none;
}

.mh-policy-row.is-master {
  padding-top: 0;
}

.mh-policy-label {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-2);
}

.mh-policy-sep {
  height: 1px;
  background: var(--rule);
  margin: 7px 0;
}

.mh-threshold-input {
  width: 104px;
}

.mh-cell-sub {
  font-size: 10px;
  color: var(--ink-3);
}

.mh-error-text {
  font-size: 10.5px;
  color: var(--crit);
}

@media (max-width: 1080px) {
  .mh-alerts-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
