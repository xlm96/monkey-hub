<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">邮件告警设置</h2>
        <p class="page-subtitle">配置 SMTP 发信服务器与自动化告警策略（任务完成汇总、首次 Crash/ANR、设备掉线、电池过温）</p>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button @click="loadAll" :loading="loading">刷新</el-button>
        <el-button type="primary" :loading="saving" @click="saveConfig">保存配置</el-button>
      </div>
    </div>

    <el-row :gutter="18">
      <el-col :span="14">
        <el-card shadow="never" style="margin-bottom: 18px">
          <template #header>
            <div style="display: flex; justify-content: space-between; align-items: center">
              <span>1. SMTP 邮箱服务器配置</span>
              <el-select
                placeholder="快速填充常用邮箱"
                size="small"
                style="width: 170px"
                @change="applySmtpPreset"
              >
                <el-option label="QQ 邮箱 (465 SSL)" value="qq" />
                <el-option label="163 邮箱 (465 SSL)" value="163" />
                <el-option label="企业微信邮箱 (465 SSL)" value="exmail" />
                <el-option label="Gmail (587 STARTTLS)" value="gmail" />
              </el-select>
            </div>
          </template>

          <el-form label-position="top">
            <el-row :gutter="14">
              <el-col :span="12">
                <el-form-item label="SMTP 服务器地址">
                  <el-input v-model="cfg.smtp_host" placeholder="例如 smtp.qq.com" />
                </el-form-item>
              </el-col>
              <el-col :span="6">
                <el-form-item label="端口">
                  <el-input-number v-model="cfg.smtp_port" :min="1" :max="65535" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="6">
                <el-form-item label="加密协议">
                  <el-select v-model="encryptionMode" style="width: 100%">
                    <el-option label="SSL/TLS" value="ssl" />
                    <el-option label="STARTTLS" value="starttls" />
                    <el-option label="明文" value="plain" />
                  </el-select>
                </el-form-item>
              </el-col>
            </el-row>

            <el-row :gutter="14">
              <el-col :span="12">
                <el-form-item label="SMTP 登录账号">
                  <el-input v-model="cfg.smtp_username" placeholder="例如 bot@company.com" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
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
              <el-col :span="12">
                <el-form-item label="发件人显示邮箱 (留空默认使用登录账号)">
                  <el-input v-model="cfg.from_email" placeholder="例如 qa-alert@company.com" />
                </el-form-item>
              </el-col>
              <el-col :span="12">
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

            <div style="display: flex; gap: 10px; align-items: center">
              <el-input
                v-model="testRecipient"
                placeholder="可选：测试收件邮箱（留空则发给默认收件人）"
                style="max-width: 340px"
              />
              <el-button type="success" plain :loading="testing" @click="sendTestEmail">
                发送测试邮件
              </el-button>
            </div>
          </el-form>
        </el-card>
      </el-col>

      <el-col :span="10">
        <el-card shadow="never" style="margin-bottom: 18px">
          <template #header>2. 告警触发策略</template>
          <el-form label-position="left" label-width="190px">
            <el-form-item label="全局邮件告警总开关">
              <el-switch v-model="cfg.enabled" />
            </el-form-item>
            <el-divider />
            <el-form-item label="任务完成发送汇总报告">
              <el-switch v-model="cfg.notify_on_task_complete" />
            </el-form-item>
            <el-form-item label="仅当存在异常/失败时发送">
              <el-switch v-model="cfg.notify_only_on_issue" :disabled="!cfg.notify_on_task_complete" />
            </el-form-item>
            <el-divider />
            <el-form-item label="首次 Crash/ANR 实时告警">
              <el-switch v-model="cfg.notify_on_first_crash" />
            </el-form-item>
            <el-form-item label="压测中设备离线告警">
              <el-switch v-model="cfg.notify_on_device_offline" />
            </el-form-item>
            <el-form-item label="电池过温告警">
              <el-switch v-model="cfg.notify_on_high_temp" />
            </el-form-item>
            <el-form-item label="过温告警阈值 (℃)">
              <el-input-number
                v-model="cfg.temp_threshold_c"
                :min="30"
                :max="85"
                :step="1"
                :disabled="!cfg.notify_on_high_temp"
              />
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never">
      <template #header>3. 邮件告警发送记录 (最近 50 条)</template>
      <el-table :data="logs" size="small">
        <el-table-column label="时间" width="175">
          <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column prop="event_type" label="事件类型" width="150">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.event_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="subject" label="邮件主题" min-width="260" show-overflow-tooltip />
        <el-table-column label="收件人" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ (row.recipients || []).join(", ") }}</template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="95">
          <template #default="{ row }">
            <el-tag :type="row.status === 'SENT' ? 'success' : 'danger'" size="small">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="error_msg" label="失败原因" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.error_msg || "-" }}</template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";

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

async function saveConfig() {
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
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "保存失败");
  } finally {
    saving.value = false;
  }
}

async function sendTestEmail() {
  await saveConfig();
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
