<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">权限审批</h2>
        <p class="page-subtitle">管理账号权限分组，角色调整后立即生效</p>
      </div>
      <el-button type="primary" :loading="loading" @click="load">刷新</el-button>
    </div>

    <el-row :gutter="16" class="stats-row">
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">总用户数</div>
          <div class="stat-value">{{ stats.total }}</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">管理员</div>
          <div class="stat-value stat-admin">{{ stats.admins }}</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-label">普通用户</div>
          <div class="stat-value">{{ stats.normal }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never">
      <div class="filter-bar">
        <el-input
          v-model="query"
          placeholder="按用户名搜索"
          clearable
          style="width: 240px"
          @keyup.enter="load"
          @clear="load"
        />
        <el-select v-model="roleFilter" style="width: 160px" @change="load">
          <el-option label="全部" value="all" />
          <el-option label="管理员" value="admin" />
          <el-option label="普通用户" value="user" />
        </el-select>
        <el-button type="primary" :loading="loading" @click="load">查询</el-button>
      </div>

      <el-table :data="users" v-loading="loading" style="width: 100%">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column label="用户名" min-width="200">
          <template #default="{ row }">
            <span>{{ row.username }}</span>
            <el-tag
              v-if="isCurrentUser(row)"
              size="small"
              type="warning"
              effect="plain"
              style="margin-left: 8px"
            >
              当前账号
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="当前权限分组" width="150">
          <template #default="{ row }">
            <el-tag :type="row.role === 'admin' ? 'danger' : 'info'" effect="plain" size="small">
              {{ roleLabel(row.role) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="注册时间" min-width="180">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="270" fixed="right">
          <template #default="{ row }">
            <div class="role-actions">
              <el-select v-model="row.draftRole" size="small" style="width: 120px">
                <el-option label="管理员" value="admin" />
                <el-option label="普通用户" value="user" />
              </el-select>
              <el-button
                type="primary"
                size="small"
                :loading="row.saving"
                :disabled="row.draftRole === row.role"
                @click="saveRole(row)"
              >
                保存
              </el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无匹配用户" />
        </template>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import { useAuthStore } from "@/stores/auth";

type Role = "admin" | "user";

interface UserRecord {
  id: number;
  username: string;
  role: Role;
  created_at: string;
}

interface UserRow extends UserRecord {
  draftRole: Role;
  saving: boolean;
}

const router = useRouter();
const auth = useAuthStore();
const loading = ref(false);
const query = ref("");
const roleFilter = ref<"all" | Role>("all");
const users = ref<UserRow[]>([]);
const allUsers = ref<UserRecord[]>([]);

const stats = computed(() => {
  const total = allUsers.value.length;
  const admins = allUsers.value.filter((user) => user.role === "admin").length;
  return { total, admins, normal: total - admins };
});

function roleLabel(role: Role) {
  return role === "admin" ? "管理员" : "普通用户";
}

function isCurrentUser(row: UserRecord) {
  return auth.userId != null && auth.userId === row.id;
}

function formatTime(value: string) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function errorMessage(err: any, fallback: string) {
  const detail = err?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

async function load() {
  loading.value = true;
  try {
    const allResp = await http.get<UserRecord[]>("/users");
    allUsers.value = allResp.data;

    let records = allResp.data;
    const keyword = query.value.trim();
    if (keyword || roleFilter.value !== "all") {
      const params: Record<string, string> = {};
      if (keyword) params.q = keyword;
      if (roleFilter.value !== "all") params.role = roleFilter.value;
      const filtered = await http.get<UserRecord[]>("/users", { params });
      records = filtered.data;
    }

    users.value = records.map((user) => ({
      ...user,
      draftRole: user.role,
      saving: false,
    }));
  } catch (err: any) {
    ElMessage.error(errorMessage(err, "加载用户列表失败"));
  } finally {
    loading.value = false;
  }
}

async function saveRole(row: UserRow) {
  if (row.draftRole === row.role) return;

  const targetRole = row.draftRole;
  const self = isCurrentUser(row);
  const message =
    self && targetRole === "user"
      ? "你正在将自己降级为普通用户，保存后将立即失去权限审批入口并返回平台总览，是否继续？"
      : `确认将用户「${row.username}」调整为${roleLabel(targetRole)}？`;

  try {
    await ElMessageBox.confirm(message, "确认调整权限分组", {
      confirmButtonText: "确认保存",
      cancelButtonText: "取消",
      type: "warning",
    });
  } catch {
    row.draftRole = row.role;
    return;
  }

  row.saving = true;
  try {
    const { data } = await http.patch<UserRecord>(`/users/${row.id}/role`, {
      role: targetRole,
    });
    ElMessage.success(`已将「${row.username}」调整为${roleLabel(data.role)}`);

    if (self && data.role === "user") {
      await auth.fetchMe();
      router.push("/dashboard");
      return;
    }
    await load();
  } catch (err: any) {
    ElMessage.error(errorMessage(err, "调整权限分组失败"));
    row.draftRole = row.role;
  } finally {
    row.saving = false;
  }
}

onMounted(load);
</script>

<style scoped>
.stats-row {
  margin-bottom: 16px;
}
.stat-card {
  border-radius: 10px;
}
.stat-label {
  font-size: 13px;
  color: var(--text-muted);
}
.stat-value {
  margin-top: 8px;
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
}
.stat-admin {
  color: #dc2626;
}
.filter-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.role-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
