<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">设备与节点池</h2>
        <p class="page-subtitle">支持多台 Windows / Mac / Linux 宿主机通过 Agent 反向接入云端平台</p>
      </div>
      <div style="display: flex; gap: 10px">
        <el-button type="success" :loading="connectingLocal" @click="connectLocalMachine">
          一键连接本机
        </el-button>
        <el-button @click="scrcpyDialog = true">投屏组件</el-button>
        <el-button @click="openConnectModal">接入远程宿主机 Agent</el-button>
        <el-button type="primary" plain @click="loadAll" :loading="loading">刷新列表</el-button>
      </div>
    </div>

    <el-card shadow="never" style="margin-bottom: 18px">
      <template #header>宿主机节点 ({{ agents.length }})</template>
      <el-table :data="agents" size="small">
        <el-table-column prop="name" label="节点名称" min-width="140" />
        <el-table-column prop="id" label="Agent ID" min-width="170">
          <template #default="{ row }"><span class="mono">{{ row.id }}</span></template>
        </el-table-column>
        <el-table-column prop="host_ip" label="Host IP" width="140" />
        <el-table-column prop="os_info" label="操作系统" min-width="140" />
        <el-table-column label="支持引擎" width="150">
          <template #default="{ row }">
            <el-tag v-for="e in row.supported_engines" :key="e" size="small" effect="plain">{{ e }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="last_heartbeat_at" label="最近心跳" width="180">
          <template #default="{ row }">
            {{ row.last_heartbeat_at ? new Date(row.last_heartbeat_at).toLocaleString() : "-" }}
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never">
      <template #header>USB 连接设备池 ({{ devices.length }})</template>
      <el-table :data="devices" v-loading="loading">
        <el-table-column prop="serial" label="设备序列号 (Serial)" min-width="160">
          <template #default="{ row }"><span class="mono">{{ row.serial }}</span></template>
        </el-table-column>
        <el-table-column label="品牌 / 机型" min-width="150">
          <template #default="{ row }">{{ `${row.brand} ${row.model}`.trim() || "-" }}</template>
        </el-table-column>
        <el-table-column label="系统版本" width="120">
          <template #default="{ row }">
            {{ row.android_version ? `Android ${row.android_version}` : "-" }}
          </template>
        </el-table-column>
        <el-table-column prop="resolution" label="分辨率" width="110" />
        <el-table-column prop="agent_name" label="所属节点" width="130" />
        <el-table-column prop="status" label="状态" width="120">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="标签" min-width="160">
          <template #default="{ row }">
            <el-tag v-for="t in row.tags" :key="t" size="small" style="margin-right: 4px">{{ t }}</el-tag>
            <el-button link type="primary" size="small" @click="editTags(row)">编辑</el-button>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button
              link
              type="success"
              :disabled="!['IDLE', 'BUSY'].includes(row.status)"
              @click="openScreenPreview(row)"
            >
              实时画面
            </el-button>
            <el-button link type="primary" :disabled="row.status !== 'IDLE'" @click="viewPackages(row)">
              已装应用
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="connectDialog" title="接入远程宿主机 Agent" width="680px">
      <div class="connect-section">
        <div class="connect-section-title">方式一：网页一键连接（推荐，按需连接、不后台常驻）</div>
        <p class="connect-hint">
          每台电脑<strong>仅需首次</strong>执行一次以下命令注册 <code>monkeyhub://</code> 协议（无需管理员权限，不会后台常驻）。之后每次稳定性压测前，直接点击页面右上角「一键连接本机」即可唤起连接，测完关闭弹出窗口即断开：
        </p>
        <div class="cmd-row">
          <div class="cmd-preview-box" style="flex: 1; margin-bottom: 0">{{ connectInfo.protocol_install_command }}</div>
          <el-button @click="copyText(connectInfo.protocol_install_command, '协议注册命令')">复制注册命令</el-button>
        </div>
      </div>

      <el-divider />

      <div class="connect-section">
        <div class="connect-section-title">方式二：手动命令行启动</div>
        <p class="connect-hint">
          也可直接在插有安卓测试机的电脑终端中手动执行以下命令接入本平台：
        </p>
        <div class="cmd-preview-box" style="margin-bottom: 12px">{{ connectInfo.command_example }}</div>
      </div>

      <el-descriptions :column="1" border size="small">
        <el-descriptions-item label="WebSocket 地址"><span class="mono">{{ connectInfo.ws_url }}</span></el-descriptions-item>
        <el-descriptions-item label="Agent Token"><span class="mono">{{ connectInfo.agent_token }}</span></el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="copyText(connectInfo.command_example, '启动命令')">复制手动启动命令</el-button>
        <el-button type="success" :loading="connectingLocal" @click="connectLocalMachine">一键连接本机</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="pkgDialog" :title="`已安装第三方应用 - ${pkgSerial}`" width="520px">
      <el-input v-model="pkgFilter" placeholder="过滤包名..." clearable style="margin-bottom: 12px" />
      <div v-loading="pkgLoading" style="max-height: 360px; overflow-y: auto">
        <div v-for="p in filteredPackages" :key="p" class="pkg-row mono">{{ p }}</div>
        <el-empty v-if="!pkgLoading && filteredPackages.length === 0" description="未找到第三方应用" />
      </div>
    </el-dialog>

    <ScreenPreviewDrawer
      v-model="screenDrawer"
      :serial="screenSerial"
      :device-label="screenLabel"
    />
    <ScrcpyBundleDialog v-model="scrcpyDialog" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import ScrcpyBundleDialog from "@/components/ScrcpyBundleDialog.vue";
import ScreenPreviewDrawer from "@/components/ScreenPreviewDrawer.vue";
import { statusTagType } from "@/types/monkey";

const loading = ref(false);
const agents = ref<any[]>([]);
const devices = ref<any[]>([]);

const connectDialog = ref(false);
const connectingLocal = ref(false);
let connectPollTimer: number | null = null;
const connectInfo = reactive({
  ws_url: "",
  agent_token: "",
  command_example: "",
  protocol_uri: "",
  protocol_install_command: "python agent/run.py --install-protocol",
});

const pkgDialog = ref(false);
const pkgSerial = ref("");
const pkgLoading = ref(false);
const pkgList = ref<string[]>([]);
const pkgFilter = ref("");

const screenDrawer = ref(false);
const screenSerial = ref("");
const screenLabel = ref("");
const scrcpyDialog = ref(false);

function openScreenPreview(row: any) {
  screenSerial.value = row.serial;
  screenLabel.value = `${row.brand || ""} ${row.model || ""}`.trim() || row.serial;
  screenDrawer.value = true;
}

const filteredPackages = computed(() =>
  pkgList.value.filter((p) => p.toLowerCase().includes(pkgFilter.value.toLowerCase()))
);

async function loadAll() {
  loading.value = true;
  try {
    const [aRes, dRes] = await Promise.all([http.get("/agents"), http.get("/devices")]);
    agents.value = aRes.data;
    devices.value = dRes.data;
  } finally {
    loading.value = false;
  }
}

async function fetchConnectInfo() {
  const { data } = await http.get("/agents/connect-info");
  Object.assign(connectInfo, data);
  return data;
}

async function openConnectModal() {
  await fetchConnectInfo();
  connectDialog.value = true;
}

function stopConnectPolling() {
  if (connectPollTimer !== null) {
    window.clearInterval(connectPollTimer);
    connectPollTimer = null;
  }
  connectingLocal.value = false;
}

function triggerProtocolUri(uri: string) {
  const link = document.createElement("a");
  link.href = uri;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

async function connectLocalMachine() {
  stopConnectPolling();
  connectingLocal.value = true;
  try {
    const data = await fetchConnectInfo();
    const uri = data.protocol_uri;
    if (!uri) {
      ElMessage.error("服务端未返回协议连接地址");
      connectingLocal.value = false;
      return;
    }

    const prevOnlineIds = new Set(
      agents.value.filter((a) => a.status === "ONLINE").map((a) => a.id)
    );

    triggerProtocolUri(uri);
    ElMessage.info({
      message:
        "正在唤起本机 MonkeyHub Agent，请在浏览器弹窗中允许打开。若首次使用无响应，请点击「接入远程宿主机 Agent」先完成一次性协议注册。",
      duration: 6000,
    });

    let attempts = 0;
    connectPollTimer = window.setInterval(async () => {
      attempts += 1;
      try {
        await loadAll();
        const hasNewOnline = agents.value.some(
          (a) => a.status === "ONLINE" && !prevOnlineIds.has(a.id)
        );
        if (hasNewOnline) {
          ElMessage.success("本机宿主机节点已上线！");
          connectDialog.value = false;
          stopConnectPolling();
          return;
        }
      } catch {
        // Ignore transient poll errors
      }
      if (attempts >= 6) {
        stopConnectPolling();
      }
    }, 2500);
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "获取本机连接信息失败");
    connectingLocal.value = false;
  }
}

async function copyText(text: string, label = "内容") {
  if (!text) {
    ElMessage.warning(`暂无可复制的${label}`);
    return;
  }

  let copied = false;
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      copied = true;
    } catch {
      copied = false;
    }
  }

  if (!copied) {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.top = "-9999px";
    textarea.style.left = "-9999px";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    textarea.setSelectionRange(0, text.length);
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    } finally {
      document.body.removeChild(textarea);
    }
  }

  if (copied) {
    ElMessage.success(`${label}已复制`);
  } else {
    ElMessage.error(`复制${label}失败，请手动选中复制`);
  }
}

async function editTags(row: any) {
  const { value } = await ElMessageBox.prompt("多个标签用逗号分隔（如: 旗舰机, nightly）", `编辑设备标签 - ${row.serial}`, {
    inputValue: (row.tags || []).join(", "),
  });
  const tags = (value || "")
    .split(",")
    .map((s: string) => s.trim())
    .filter(Boolean);
  await http.patch(`/devices/${encodeURIComponent(row.serial)}/tags`, { tags });
  ElMessage.success("标签已更新");
  await loadAll();
}

async function viewPackages(row: any) {
  pkgSerial.value = row.serial;
  pkgFilter.value = "";
  pkgList.value = [];
  pkgDialog.value = true;
  pkgLoading.value = true;
  try {
    const { data } = await http.get(`/devices/${encodeURIComponent(row.serial)}/packages`);
    pkgList.value = data.packages || [];
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "获取应用列表失败");
  } finally {
    pkgLoading.value = false;
  }
}

onMounted(loadAll);
onUnmounted(stopConnectPolling);
</script>

<style scoped>
.pkg-row {
  padding: 6px 10px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 13px;
}

.connect-section-title {
  font-weight: 600;
  font-size: 14px;
  margin-bottom: 6px;
}

.connect-hint {
  margin: 0 0 10px;
  color: var(--text-muted);
  font-size: 13px;
  line-height: 1.6;
}

.cmd-row {
  display: flex;
  gap: 8px;
  align-items: stretch;
}
</style>
