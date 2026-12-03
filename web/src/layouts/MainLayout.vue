<template>
  <el-container class="layout-root">
    <el-aside width="224px" class="sidebar">
      <div class="brand">
        <div class="brand-badge">M</div>
        <div>
          <div class="brand-name">MonkeyHub</div>
          <div class="brand-desc">分布式稳定性压测</div>
        </div>
      </div>

      <el-menu
        :default-active="activeMenu"
        router
        background-color="#0f172a"
        text-color="#94a3b8"
        active-text-color="#ffffff"
        class="sidebar-menu"
      >
        <el-menu-item index="/dashboard">
          <el-icon><DataBoard /></el-icon>
          <span>平台总览</span>
        </el-menu-item>
        <el-menu-item index="/devices">
          <el-icon><Iphone /></el-icon>
          <span>设备与节点池</span>
        </el-menu-item>
        <el-menu-item index="/tasks/create">
          <el-icon><Plus /></el-icon>
          <span>新建多机压测</span>
        </el-menu-item>
        <el-menu-item index="/tasks">
          <el-icon><Tickets /></el-icon>
          <span>压测任务</span>
        </el-menu-item>
        <el-menu-item index="/templates">
          <el-icon><DocumentCopy /></el-icon>
          <span>参数模板库</span>
        </el-menu-item>
        <el-menu-item index="/schedules">
          <el-icon><Timer /></el-icon>
          <span>定时压测</span>
        </el-menu-item>
        <el-menu-item index="/alerts">
          <el-icon><Bell /></el-icon>
          <span>邮件告警</span>
        </el-menu-item>
        <el-menu-item v-if="auth.isAdmin" index="/permissions">
          <el-icon><UserFilled /></el-icon>
          <span>权限审批</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="topbar">
        <div class="topbar-title">{{ route.meta.title || "MonkeyHub" }}</div>
        <div class="topbar-right">
          <el-tag type="success" effect="plain" size="small">Phase 3 · Fastbot & Observability</el-tag>
          <span class="user-label">{{ auth.username || "admin" }}</span>
          <el-tag :type="auth.isAdmin ? 'danger' : 'info'" effect="plain" size="small">
            {{ auth.isAdmin ? "管理员" : "普通用户" }}
          </el-tag>
          <el-button size="small" plain @click="handleLogout">退出</el-button>
        </div>
      </el-header>

      <el-main class="main-area">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuthStore } from "@/stores/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

const activeMenu = computed(() => {
  if (route.path.startsWith("/tasks/create")) return "/tasks/create";
  if (route.path.startsWith("/tasks")) return "/tasks";
  return route.path;
});

function handleLogout() {
  auth.logout();
  router.push("/login");
}
</script>

<style scoped>
.layout-root {
  height: 100vh;
}
.sidebar {
  background: #0f172a;
  color: #fff;
  display: flex;
  flex-direction: column;
  border-right: 1px solid #1e293b;
}
.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px 18px 16px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}
.brand-badge {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: linear-gradient(135deg, #2563eb, #0ea5e9);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 18px;
  color: #fff;
}
.brand-name {
  font-weight: 700;
  font-size: 16px;
  letter-spacing: 0.3px;
}
.brand-desc {
  font-size: 11px;
  color: #94a3b8;
  margin-top: 2px;
}
.sidebar-menu {
  border-right: none;
  margin-top: 8px;
}
.topbar {
  background: #ffffff;
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 56px;
}
.topbar-title {
  font-size: 16px;
  font-weight: 600;
}
.topbar-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.user-label {
  font-size: 13px;
  color: var(--text-muted);
}
.main-area {
  padding: 22px 24px;
  overflow-y: auto;
}
</style>
