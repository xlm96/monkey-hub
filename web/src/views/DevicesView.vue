<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">设备与节点池</h2>
        <p class="page-subtitle">支持多台 Windows / Mac / Linux 宿主机通过 Agent 反向接入云端平台</p>
      </div>
      <div style="display: flex; gap: 10px">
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

    <el-dialog v-model="connectDialog" title="接入远程宿主机 Agent" width="660px">
      <p style="margin-top: 0; color: var(--text-muted)">
        在插有安卓测试机的电脑（无需公网 IP）上安装 Python 依赖后，执行以下命令即可将该电脑接入本平台：
      </p>
      <div class="cmd-preview-box" style="margin-bottom: 12px">{{ connectInfo.command_example }}</div>
      <el-descriptions :column="1" border size="small">
        <el-descriptions-item label="WebSocket 地址"><span class="mono">{{ connectInfo.ws_url }}</span></el-descriptions-item>
        <el-descriptions-item label="Agent Token"><span class="mono">{{ connectInfo.agent_token }}</span></el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button type="primary" @click="copyCommand">复制启动命令</el-button>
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
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import ScrcpyBundleDialog from "@/components/ScrcpyBundleDialog.vue";
import ScreenPreviewDrawer from "@/components/ScreenPreviewDrawer.vue";
import { statusTagType } from "@/types/monkey";

const loading = ref(false);
const agents = ref<any[]>([]);
const devices = ref<any[]>([]);

const connectDialog = ref(false);
const connectInfo = reactive({ ws_url: "", agent_token: "", command_example: "" });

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

async function openConnectModal() {
  const { data } = await http.get("/agents/connect-info");
  Object.assign(connectInfo, data);
  connectDialog.value = true;
}

async function copyCommand() {
  const text = connectInfo.command_example;
  if (!text) {
    ElMessage.warning("暂无可复制的启动命令");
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
    ElMessage.success("复制成功");
  } else {
    ElMessage.error("复制失败，请手动选中命令复制");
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
</script>

<style scoped>
.pkg-row {
  padding: 6px 10px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 13px;
}
</style>
