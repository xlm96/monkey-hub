<template>
  <div class="mh-devices">
    <PageIntro
      description="支持多台 Windows / Mac / Linux 宿主机通过 Agent 反向接入，无需公网 IP 或开放端口；实时画面按需拉起，关闭即释放编码器。"
    >
      <button type="button" class="mh-btn" :disabled="connecting" @click="connect">
        <span class="mh-dot is-sm" :class="connecting ? 'is-ok pulse' : 'is-ok'" />
        <span>{{ connecting ? "等待上线…" : "一键连接本机" }}</span>
      </button>
      <button type="button" class="mh-btn" @click="scrcpyDialog = true">投屏组件</button>
      <button type="button" class="mh-btn" @click="openConnectModal">接入远程宿主机 Agent</button>
      <button type="button" class="mh-btn is-primary" :disabled="loading" @click="loadAll">
        {{ loading ? "刷新中…" : "刷新列表" }}
      </button>
    </PageIntro>

    <section class="mh-panel mh-host-panel">
      <div class="mh-panel-head">
        <span>宿主机节点 · HOST AGENTS ({{ agents.length }})</span>
        <span class="mh-head-meta mono">
          {{ onlineAgents }} ONLINE / {{ agents.length }} TOTAL
        </span>
      </div>
      <el-table :data="agents" v-loading="loading">
        <el-table-column label="节点名称" min-width="150">
          <template #default="{ row }">
            <div class="mh-host-cell">
              <span class="mh-dot is-sm" :class="row.status === 'ONLINE' ? 'is-ok' : 'is-offline'" />
              <span class="mh-cell-strong">{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="Agent ID" min-width="180">
          <template #default="{ row }"><span class="mono mh-cell-sub">{{ row.id }}</span></template>
        </el-table-column>
        <el-table-column label="Host IP" width="140">
          <template #default="{ row }"><span class="mono">{{ row.host_ip || "—" }}</span></template>
        </el-table-column>
        <el-table-column prop="os_info" label="操作系统" min-width="150" show-overflow-tooltip />
        <el-table-column label="支持引擎" width="170">
          <template #default="{ row }">
            <span class="mh-chip-list">
              <span v-for="e in row.supported_engines || []" :key="e" class="mh-chip mono">{{ e }}</span>
              <span v-if="!(row.supported_engines || []).length" class="mh-muted">—</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="105">
          <template #default="{ row }">
            <StatusStamp :status="row.status" />
          </template>
        </el-table-column>
        <el-table-column label="最近心跳" width="180">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">
              {{ row.last_heartbeat_at ? new Date(row.last_heartbeat_at).toLocaleString() : "—" }}
            </span>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="agents.length === 0 && !loading" class="mh-empty">
        <div><strong>暂无宿主机 Agent</strong></div>
        <div>在本机执行一次性协议注册后，点击「一键连接本机」即可出站接入。</div>
      </div>
    </section>

    <section class="mh-panel mh-device-panel">
      <div class="mh-panel-head">
        <span>USB 连接设备池 · DEVICE POOL ({{ devices.length }})</span>
        <div class="mh-toolbar">
          <span class="mh-head-meta mono">{{ idleDevices }} IDLE · {{ busyDevices }} BUSY</span>
          <div class="mh-seg" role="group" aria-label="设备视图切换">
            <button
              type="button"
              class="mh-seg-btn"
              :class="{ 'is-active': viewMode === 'table' }"
              @click="viewMode = 'table'"
            >
              表格
            </button>
            <button
              type="button"
              class="mh-seg-btn"
              :class="{ 'is-active': viewMode === 'rack' }"
              @click="viewMode = 'rack'"
            >
              节点视图
            </button>
          </div>
        </div>
      </div>

      <template v-if="viewMode === 'table'">
        <el-table
          :data="devices"
          v-loading="loading"
          :row-class-name="deviceRowClass"
        >
          <el-table-column label="设备序列号 (Serial)" min-width="170">
            <template #default="{ row }"><span class="mono">{{ row.serial }}</span></template>
          </el-table-column>
          <el-table-column label="品牌 / 机型" min-width="150">
            <template #default="{ row }">
              <span class="mh-cell-strong">{{ deviceLabel(row) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="系统版本" width="118">
            <template #default="{ row }">
              <span class="mono mh-cell-sub">
                {{ row.android_version ? `Android ${row.android_version}` : "—" }}
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="resolution" label="分辨率" width="112">
            <template #default="{ row }"><span class="mono mh-cell-sub">{{ row.resolution || "—" }}</span></template>
          </el-table-column>
          <el-table-column prop="agent_name" label="所属节点" width="140" />
          <el-table-column label="状态" width="112">
            <template #default="{ row }"><StatusStamp :status="deviceStatus(row)" /></template>
          </el-table-column>
          <el-table-column label="标签" min-width="185">
            <template #default="{ row }">
              <span v-auto-animate class="mh-chip-list">
                <span v-for="t in row.tags || []" :key="t" class="mh-chip">{{ t }}</span>
                <button type="button" class="mh-btn is-sm is-ghost" @click="editTags(row)">编辑</button>
              </span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <span class="mh-row-actions">
                <button
                  type="button"
                  class="mh-btn is-sm"
                  :disabled="!['IDLE', 'BUSY'].includes(row.status) || row.agent_status === 'OFFLINE'"
                  @click="openScreenPreview(row)"
                >
                  实时画面
                </button>
                <button
                  type="button"
                  class="mh-btn is-sm"
                  :disabled="row.status !== 'IDLE'"
                  @click="viewPackages(row)"
                >
                  已装应用
                </button>
              </span>
            </template>
          </el-table-column>
        </el-table>
        <div v-if="devices.length === 0 && !loading" class="mh-empty">
          <div><strong>暂无 USB 真机接入</strong></div>
          <div>确认宿主机已安装 adb、Android 测试机已开启 USB 调试，Agent 会自动上报设备。</div>
        </div>
      </template>

      <div v-else v-auto-animate class="mh-rack">
        <div v-for="group in hostGroups" :key="group.id" class="mh-rack-host">
          <div class="mh-rack-head">
            <div class="mh-rack-title">
              <span class="mh-dot is-sm" :class="group.status === 'ONLINE' ? 'is-ok' : 'is-offline'" />
              <span class="mono">{{ group.name }}</span>
              <span class="mh-chip mono">{{ group.devices.length }} DEV</span>
            </div>
            <span class="mh-rack-meta mono">
              {{ group.host_ip || "—" }} · {{ group.os_info || "—" }}
            </span>
          </div>
          <div v-if="group.devices.length" v-auto-animate class="mh-rack-devices">
            <div
              v-for="device in group.devices"
              :key="device.serial"
              class="mh-rack-device"
              :class="{ 'is-offline': deviceStatus(device) === 'OFFLINE' }"
            >
              <span class="mh-dot is-sm" :class="deviceDot(device)" />
              <span class="mh-rack-name">{{ deviceLabel(device) }}</span>
              <span class="mono mh-rack-serial">{{ device.serial }}</span>
              <span class="mh-rack-sys mono">
                {{ device.android_version ? `A${device.android_version}` : "—" }} · {{ device.resolution || "—" }}
              </span>
              <span v-auto-animate class="mh-chip-list mh-rack-tags">
                <span v-for="t in device.tags || []" :key="t" class="mh-chip">{{ t }}</span>
              </span>
              <StatusStamp :status="deviceStatus(device)" />
              <span class="mh-rack-actions">
                <button
                  type="button"
                  class="mh-btn is-sm"
                  :disabled="!['IDLE', 'BUSY'].includes(device.status) || device.agent_status === 'OFFLINE'"
                  @click="openScreenPreview(device)"
                >
                  投屏
                </button>
                <button type="button" class="mh-btn is-sm" @click="editTags(device)">标签</button>
              </span>
            </div>
          </div>
          <div v-else class="mh-rack-empty">暂无 USB 真机接入</div>
        </div>
        <div v-if="hostGroups.length === 0" class="mh-empty">
          <div><strong>暂无节点数据</strong></div>
          <div>接入宿主机 Agent 后，节点视图会按宿主分组展示 USB 真机。</div>
        </div>
      </div>
    </section>

    <el-dialog v-model="connectDialog" title="接入远程宿主机 Agent" width="700px">
      <div class="mh-connect-section">
        <div class="mh-connect-title">方式一：网页一键连接（推荐，按需连接、不后台常驻）</div>
        <p class="mh-connect-hint">
          每台电脑<strong>仅需首次</strong>执行一次以下命令注册 <code>monkeyhub://</code> 协议（无需管理员权限，不会后台常驻）。之后每次稳定性压测前，直接点击页面右上角「一键连接本机」即可唤起连接，测完关闭弹出窗口即断开：
        </p>
        <div class="mh-cmd-row">
          <div class="cmd-preview-box mh-cmd-box">{{ connectInfo.protocol_install_command }}</div>
          <button type="button" class="mh-btn" @click="copyText(connectInfo.protocol_install_command, '协议注册命令')">
            复制注册命令
          </button>
        </div>
      </div>

      <div class="mh-connect-sep" />

      <div class="mh-connect-section">
        <div class="mh-connect-title">方式二：手动命令行启动</div>
        <p class="mh-connect-hint">也可直接在插有安卓测试机的电脑终端中手动执行以下命令接入本平台：</p>
        <div class="cmd-preview-box">{{ connectInfo.command_example }}</div>
      </div>

      <div class="mh-connect-kv">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="WebSocket 地址">
            <span class="mono">{{ connectInfo.ws_url }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="Agent Token">
            <span class="mono">{{ connectInfo.agent_token }}</span>
          </el-descriptions-item>
        </el-descriptions>
      </div>

      <template #footer>
        <button type="button" class="mh-btn" @click="copyText(connectInfo.command_example, '启动命令')">
          复制手动启动命令
        </button>
        <button type="button" class="mh-btn is-primary" :disabled="connecting" @click="connect">
          {{ connecting ? "等待上线…" : "一键连接本机" }}
        </button>
      </template>
    </el-dialog>

    <el-dialog v-model="pkgDialog" :title="`已安装第三方应用 · ${pkgSerial}`" width="540px">
      <el-input v-model="pkgFilter" placeholder="过滤包名…" clearable class="mh-pkg-filter" />
      <div v-loading="pkgLoading" class="mh-pkg-list">
        <div v-for="p in filteredPackages" :key="p" class="mh-pkg-row mono">{{ p }}</div>
        <div v-if="!pkgLoading && filteredPackages.length === 0" class="mh-empty">
          <div><strong>未找到第三方应用</strong></div>
          <div>设备离线或尚未安装可压测的应用。</div>
        </div>
      </div>
    </el-dialog>

    <ScreenPreviewDrawer v-model="screenDrawer" :serial="screenSerial" :device-label="screenLabel" />
    <ScrcpyBundleDialog v-model="scrcpyDialog" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { vAutoAnimate } from "@formkit/auto-animate/vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
import StatusStamp from "@/components/StatusStamp.vue";
import ScrcpyBundleDialog from "@/components/ScrcpyBundleDialog.vue";
import ScreenPreviewDrawer from "@/components/ScreenPreviewDrawer.vue";
import { useAgentConnect } from "@/composables/useAgentConnect";

const loading = ref(false);
const agents = ref<any[]>([]);
const devices = ref<any[]>([]);
const viewMode = ref<"table" | "rack">("table");

const connectDialog = ref(false);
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

const onlineAgents = computed(() => agents.value.filter((a) => a.status === "ONLINE").length);
const idleDevices = computed(() => devices.value.filter((d) => deviceStatus(d) === "IDLE").length);
const busyDevices = computed(() => devices.value.filter((d) => deviceStatus(d) === "BUSY").length);

const hostGroups = computed(() => {
  const groups = agents.value.map((agent) => ({
    id: agent.id,
    name: agent.name,
    host_ip: agent.host_ip,
    os_info: agent.os_info,
    status: agent.status,
    devices: devices.value.filter((d) => d.agent_id === agent.id),
  }));
  const known = new Set(groups.map((g) => g.id));
  const orphans = devices.value.filter((d) => !known.has(d.agent_id));
  if (orphans.length > 0) {
    groups.push({
      id: "__orphan__",
      name: "未归属节点",
      host_ip: "",
      os_info: "",
      status: "UNKNOWN",
      devices: orphans,
    });
  }
  return groups;
});

const filteredPackages = computed(() =>
  pkgList.value.filter((p) => p.toLowerCase().includes(pkgFilter.value.toLowerCase()))
);

const { connecting, connect } = useAgentConnect(async () => {
  connectDialog.value = false;
  await loadAll();
});

function deviceLabel(row: any) {
  return `${row.brand || ""} ${row.model || ""}`.trim() || row.serial;
}

function deviceStatus(row: any) {
  if (row.agent_status === "OFFLINE") return "OFFLINE";
  return row.status;
}

function deviceDot(row: any) {
  const status = deviceStatus(row);
  if (status === "OFFLINE") return "is-offline";
  if (status === "BUSY") return "is-dispatch pulse";
  return "is-ok";
}

function deviceRowClass({ row }: { row: any }) {
  return deviceStatus(row) === "OFFLINE" ? "mh-row-offline" : "";
}

function openScreenPreview(row: any) {
  screenSerial.value = row.serial;
  screenLabel.value = deviceLabel(row);
  screenDrawer.value = true;
}

async function loadAll() {
  loading.value = true;
  try {
    const [aRes, dRes] = await Promise.all([http.get("/agents"), http.get("/devices")]);
    agents.value = aRes.data || [];
    devices.value = dRes.data || [];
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
  let value = "";
  try {
    const res = await ElMessageBox.prompt("多个标签用逗号分隔（如: 旗舰机, nightly）", `编辑设备标签 - ${row.serial}`, {
      inputValue: (row.tags || []).join(", "),
    });
    value = res.value || "";
  } catch {
    return;
  }
  const tags = value
    .split(",")
    .map((s: string) => s.trim())
    .filter(Boolean);
  try {
    await http.patch(`/devices/${encodeURIComponent(row.serial)}/tags`, { tags });
    ElMessage.success("标签已更新");
    await loadAll();
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "更新标签失败");
  }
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
</script>

<style scoped>
.mh-devices {
  min-width: 0;
}

.mh-host-panel {
  margin-bottom: 12px;
}

.mh-host-cell {
  display: flex;
  align-items: center;
  gap: 7px;
}

.mh-cell-strong {
  font-weight: 600;
  color: var(--ink);
}

.mh-cell-sub {
  font-size: 15.5px;
  color: var(--ink-3);
}

.mh-chip-list {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.mh-row-actions {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.mh-devices :deep(.mh-row-offline td.el-table__cell) {
  background: var(--offline-soft);
  color: var(--offline);
}

.mh-devices :deep(.mh-row-offline td.el-table__cell .mh-cell-strong),
.mh-devices :deep(.mh-row-offline td.el-table__cell .mono) {
  color: var(--offline);
}

/* Node rack: flat hairline host strips, never nested cards */
.mh-rack {
  display: flex;
  flex-direction: column;
}

.mh-rack-host {
  border-bottom: 1px solid var(--rule);
}

.mh-rack-host:last-child {
  border-bottom: none;
}

.mh-rack-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 12px;
  background: var(--surface-tint);
  border-bottom: 1px solid var(--row-sep);
}

.mh-rack-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16.5px;
  font-weight: 600;
  color: var(--ink);
}

.mh-rack-title .mono {
  font-size: 15.5px;
}

.mh-rack-meta {
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-rack-devices {
  display: flex;
  flex-direction: column;
}

.mh-rack-device {
  display: grid;
  grid-template-columns: 8px minmax(140px, 1fr) minmax(150px, 0.9fr) minmax(140px, 0.7fr) minmax(0, 0.8fr) 110px 140px;
  align-items: center;
  gap: 10px;
  padding: 9px 14px;
  border-bottom: 1px solid var(--row-sep);
  font-size: 16.5px;
  transition: background 120ms var(--ease-out);
}

.mh-rack-device:last-child {
  border-bottom: none;
}

.mh-rack-device:hover {
  background: var(--row-hover);
}

.mh-rack-device.is-offline {
  background: var(--offline-soft);
  color: var(--offline);
}

.mh-rack-device.is-offline .mh-rack-serial,
.mh-rack-device.is-offline .mh-rack-sys {
  color: var(--offline);
}

.mh-rack-name {
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-rack-serial {
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-rack-sys {
  font-size: 14.5px;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-rack-tags {
  overflow: hidden;
  flex-wrap: nowrap;
}

.mh-rack-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
}

.mh-rack-empty {
  padding: 12px 14px;
  font-size: 13px;
  letter-spacing: 0.04em;
  color: var(--ink-3);
}

/* Connect dialog */
.mh-connect-section {
  min-width: 0;
}

.mh-connect-title {
  margin-bottom: 8px;
  font-size: 18px;
  font-weight: 700;
  color: var(--ink);
}

.mh-connect-hint {
  margin: 0 0 10px;
  font-size: 17px;
  line-height: 1.65;
  color: var(--ink-3);
}

.mh-connect-hint strong {
  color: var(--ink-2);
}

.mh-connect-hint code {
  padding: 2px 5px;
  border: 1px solid var(--rule);
  border-radius: 3px;
  background: var(--surface-tint);
  color: var(--ink-2);
  font-size: 15.5px;
}

.mh-cmd-row {
  display: flex;
  align-items: stretch;
  gap: 8px;
}

.mh-cmd-box {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
}

.mh-connect-sep {
  height: 1px;
  margin: 14px 0;
  background: var(--rule);
}

.mh-connect-kv {
  margin-top: 14px;
}

.mh-pkg-filter {
  margin-bottom: 10px;
}

.mh-pkg-list {
  max-height: 360px;
  overflow-y: auto;
  border: 1px solid var(--rule);
  border-radius: 4px;
  background: var(--surface);
}

.mh-pkg-row {
  padding: 8px 12px;
  border-bottom: 1px solid var(--row-sep);
  font-size: 16.5px;
  color: var(--ink-2);
}

.mh-pkg-row:last-child {
  border-bottom: none;
}

@media (max-width: 1180px) {
  .mh-rack-device {
    grid-template-columns: 8px minmax(100px, 1fr) minmax(110px, 0.8fr) 80px 100px;
  }
  .mh-rack-sys,
  .mh-rack-tags {
    display: none;
  }
}

@media (max-width: 820px) {
  .mh-rack-device {
    grid-template-columns: 8px minmax(100px, 1fr) 78px;
  }
  .mh-rack-serial,
  .mh-rack-actions {
    display: none;
  }
}
</style>
