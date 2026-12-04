<template>
  <div class="mh-permissions">
    <PageIntro
      description="管理账号权限分组，角色调整后立即生效；管理员可将账号提升为管理员或降级为普通用户，降级自己会立即退出权限审批入口。"
    >
      <button type="button" class="mh-btn is-primary" :disabled="loading" @click="load">
        {{ loading ? "加载中…" : "刷新" }}
      </button>
    </PageIntro>

    <div class="mh-permission-strip">
      <div class="mh-permission-cell">
        <div class="mh-permission-k">总用户数</div>
        <div class="mh-permission-v">{{ stats.total }}</div>
      </div>
      <div class="mh-permission-cell">
        <div class="mh-permission-k">
          <span>管理员</span>
          <span class="mono is-dispatch">ADMIN</span>
        </div>
        <div class="mh-permission-v is-dispatch">{{ stats.admins }}</div>
      </div>
      <div class="mh-permission-cell">
        <div class="mh-permission-k">
          <span>普通用户</span>
          <span class="mono">USER</span>
        </div>
        <div class="mh-permission-v">{{ stats.normal }}</div>
      </div>
    </div>

    <section class="mh-panel">
      <div class="mh-panel-head">
        <span>账号与权限分组 · USERS ({{ users.length }})</span>
        <span class="mh-head-meta mono">角色调整即时生效</span>
      </div>

      <div class="mh-permission-filter">
        <el-input
          v-model="query"
          placeholder="按用户名搜索"
          clearable
          class="mh-filter-user"
          @keyup.enter="load"
          @clear="load"
        />
        <el-select v-model="roleFilter" class="mh-filter-role" @change="load">
          <el-option label="全部角色" value="all" />
          <el-option label="管理员" value="admin" />
          <el-option label="普通用户" value="user" />
        </el-select>
        <button type="button" class="mh-btn" :disabled="loading" @click="load">查询</button>
      </div>

      <el-table :data="users" v-loading="loading">
        <el-table-column label="ID" width="76">
          <template #default="{ row }"><span class="mono mh-cell-sub">{{ row.id }}</span></template>
        </el-table-column>
        <el-table-column label="用户名" min-width="220">
          <template #default="{ row }">
            <span class="mh-user-cell">
              <span class="mh-user-initial">{{ (row.username || "?").slice(0, 1).toUpperCase() }}</span>
              <span class="mh-cell-strong">{{ row.username }}</span>
              <span v-if="isCurrentUser(row)" class="mh-stamp is-warn">当前账号</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="当前权限分组" width="152">
          <template #default="{ row }">
            <span class="mh-stamp" :class="row.role === 'admin' ? 'is-dispatch' : 'is-neutral'">
              {{ row.role === "admin" ? "ADMIN" : "USER" }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="注册时间" min-width="180">
          <template #default="{ row }">
            <span class="mono mh-cell-sub">{{ formatTime(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="{ row }">
            <span class="mh-role-actions">
              <el-select v-model="row.draftRole" size="small" class="mh-role-select">
                <el-option label="管理员" value="admin" />
                <el-option label="普通用户" value="user" />
              </el-select>
              <button
                type="button"
                class="mh-btn is-sm is-primary"
                :disabled="row.draftRole === row.role || row.saving"
                @click="saveRole(row)"
              >
                {{ row.saving ? "保存中…" : "保存" }}
              </button>
            </span>
          </template>
        </el-table-column>
        <template #empty>
          <div class="mh-empty">
            <div><strong>暂无匹配用户</strong></div>
            <div>调整搜索关键字或角色筛选后重试。</div>
          </div>
        </template>
      </el-table>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import { http } from "@/api/http";
import PageIntro from "@/components/PageIntro.vue";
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
  if (!value) return "—";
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
.mh-permissions {
  min-width: 0;
}

.mh-permission-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border: 1px solid var(--rule);
  border-radius: 4px;
  overflow: hidden;
  background: var(--surface);
  margin-bottom: 12px;
}

.mh-permission-cell {
  padding: 10px 12px;
  border-right: 1px solid var(--rule);
}

.mh-permission-cell:last-child {
  border-right: none;
}

.mh-permission-k {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  font-size: 10.5px;
  color: var(--ink-3);
}

.mh-permission-k .mono {
  font-size: 8.5px;
  letter-spacing: 0.04em;
}

.mh-permission-k .is-dispatch {
  color: var(--dispatch);
}

.mh-permission-v {
  margin-top: 4px;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.1;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.mh-permission-v.is-dispatch {
  color: var(--dispatch);
}

.mh-permission-filter {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border-bottom: 1px solid var(--rule);
  background: var(--surface-tint);
}

.mh-filter-user {
  width: 232px;
}

.mh-filter-role {
  width: 150px;
}

.mh-cell-strong {
  font-weight: 600;
  color: var(--ink);
}

.mh-cell-sub {
  font-size: 10px;
  color: var(--ink-3);
}

.mh-user-cell {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.mh-user-initial {
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 3px;
  background: var(--surface-tint);
  border: 1px solid var(--rule);
  color: var(--ink-2);
  font-size: 10px;
  font-weight: 700;
}

.mh-role-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.mh-role-select {
  width: 118px;
}

@media (max-width: 640px) {
  .mh-filter-user,
  .mh-filter-role {
    width: 100%;
  }
}
</style>
