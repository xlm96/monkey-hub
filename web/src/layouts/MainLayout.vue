<template>
  <div class="mh-shell" :class="{ 'rail-collapsed': collapsed }">
    <aside class="mh-rail">
      <div class="mh-brand">
        <div class="mh-brand-mark">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M2.5 12V4L8 7.8L13.5 4V12"
              stroke="var(--brand-mark-stroke)"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle cx="8" cy="12.5" r="1.5" fill="var(--brand-mark-dot)" />
          </svg>
        </div>
        <div class="mh-brand-text">
          <div class="mh-brand-name">MonkeyHub</div>
          <div class="mh-brand-sub mono">AGENT · SCRCPY</div>
        </div>
      </div>

      <nav class="mh-nav" aria-label="主导航">
        <button
          v-for="item in mainNav"
          :key="item.path"
          type="button"
          class="mh-nav-btn"
          :class="{ active: isActive(item.path) }"
          :title="item.label"
          @click="router.push(item.path)"
        >
          <span class="mh-nav-left">
            <NavIcon :name="item.icon" />
            <span class="mh-nav-label">{{ item.label }}</span>
            <span
              v-if="item.alert && counts.alert"
              class="mh-nav-alert"
              title="存在 Crash / ANR 或失败异常"
            />
          </span>
          <span
            v-if="item.countKey && counts[item.countKey] > 0"
            class="mh-nav-count mono"
          >
            {{ counts[item.countKey] }}
          </span>
          <span
            v-else-if="item.alert && counts.alertCount > 0"
            class="mh-nav-count crit mono"
            title="累计捕获异常或失败任务数"
          >
            {{ counts.alertCount }}
          </span>
        </button>

        <div class="mh-nav-sep" aria-hidden="true" />

        <button
          v-for="item in autoNav"
          :key="item.path"
          type="button"
          class="mh-nav-btn"
          :class="{ active: isActive(item.path) }"
          :title="item.label"
          @click="router.push(item.path)"
        >
          <span class="mh-nav-left">
            <NavIcon :name="item.icon" />
            <span class="mh-nav-label">{{ item.label }}</span>
          </span>
        </button>

        <template v-if="auth.isAdmin">
          <div class="mh-nav-sep" aria-hidden="true" />
          <button
            v-for="item in adminNav"
            :key="item.path"
            type="button"
            class="mh-nav-btn"
            :class="{ active: isActive(item.path) }"
            :title="item.label"
            @click="router.push(item.path)"
          >
            <span class="mh-nav-left">
              <NavIcon :name="item.icon" />
              <span class="mh-nav-label">{{ item.label }}</span>
            </span>
          </button>
        </template>
      </nav>

      <div class="mh-rail-foot">
        <div class="mh-rail-row">
          <span class="mh-rail-label">本地网关</span>
          <strong class="mh-rail-status mono" :class="{ ok: counts.gateway }">
            {{ counts.gateway ? "ONLINE" : "OFFLINE" }}
          </strong>
        </div>
        <div class="mh-rail-row">
          <span class="mh-rail-label">当前模式</span>
          <span class="mono">{{ theme.isDark ? "NIGHT" : "DAY" }}</span>
        </div>
        <button
          type="button"
          class="mh-rail-collapse"
          :title="collapsed ? '展开导航' : '收起导航'"
          :aria-label="collapsed ? '展开导航' : '收起导航'"
          @click="toggleCollapsed"
        >
          <NavIcon :name="collapsed ? 'expand' : 'collapse'" />
        </button>
      </div>
    </aside>

    <div class="mh-work">
      <header class="mh-topbar">
        <div class="mh-title-block">
          <div v-if="crumb" class="mh-crumb mono">
            <router-link to="/dashboard">MONKEYHUB</router-link>
            <span class="mh-crumb-sep">/</span>
            <router-link :to="crumb.path">{{ crumb.label }}</router-link>
            <span class="mh-crumb-sep">/</span>
            <span class="mh-crumb-now">{{ route.meta.title }}</span>
          </div>
          <h1 class="mh-page-title">{{ route.meta.title || "MonkeyHub" }}</h1>
        </div>

        <div class="mh-top-right">
          <button
            type="button"
            class="mh-btn mh-connect-btn"
            :disabled="connecting"
            @click="connect"
          >
            <span class="mh-dot is-sm" :class="{ 'is-ok pulse': connecting, 'is-ok': !connecting }" />
            <span>{{ connecting ? "等待上线…" : "一键连接本机" }}</span>
          </button>
          <button
            type="button"
            class="mh-btn is-primary"
            @click="router.push('/tasks/create')"
          >
            + 下发多机压测
          </button>
          <span class="mh-top-divider" aria-hidden="true" />
          <el-dropdown trigger="click" @command="onUserCommand">
            <button type="button" class="mh-user-btn">
              <span class="mh-user-avatar">{{ initial }}</span>
              <span class="mh-user-meta">
                <span class="mh-user-name">{{ auth.username || "admin" }}</span>
              </span>
              <svg class="mh-user-chevron" viewBox="0 0 10 10" fill="none" aria-hidden="true">
                <path d="M2 3.8L5 6.8L8 3.8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <div class="mh-user-pop-head">
                  <span class="mono">{{ auth.username || "admin" }}</span>
                  <span class="mh-chip">{{ auth.isAdmin ? "管理员" : "普通用户" }}</span>
                </div>
                <el-dropdown-item command="logout" divided>
                  <span class="mh-user-pop-logout">退出登录</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <span class="mh-top-divider" aria-hidden="true" />
          <ThemeToggle />
        </div>
      </header>

      <main class="mh-main">
        <router-view v-slot="{ Component }">
          <transition name="mh-route" mode="out-in">
            <component :is="Component" :key="route.path" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuthStore } from "@/stores/auth";
import { useThemeStore } from "@/stores/theme";
import { http } from "@/api/http";
import { useAgentConnect } from "@/composables/useAgentConnect";
import NavIcon, { type NavIconName } from "@/components/NavIcon.vue";
import ThemeToggle from "@/components/ThemeToggle.vue";

interface NavItem {
  path: string;
  label: string;
  icon: NavIconName;
  countKey?: "devices" | "running";
  alert?: boolean;
}

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const theme = useThemeStore();

const mainNav: NavItem[] = [
  { path: "/dashboard", label: "平台总览", icon: "dashboard" },
  { path: "/devices", label: "设备与节点池", icon: "devices", countKey: "devices" },
  { path: "/tasks", label: "压测任务", icon: "tasks", countKey: "running", alert: true },
  { path: "/tasks/create", label: "新建多机压测", icon: "create" },
];

const autoNav: NavItem[] = [
  { path: "/templates", label: "参数模板库", icon: "templates" },
  { path: "/schedules", label: "定时压测", icon: "schedules" },
  { path: "/alerts", label: "邮件告警", icon: "alerts" },
];

const adminNav: NavItem[] = [
  { path: "/permissions", label: "权限审批", icon: "permissions" },
];

function readRailCollapsed(): boolean {
  try {
    return localStorage.getItem("monkeyhub-rail-collapsed") === "1";
  } catch {
    return false;
  }
}

const collapsed = ref(readRailCollapsed());

const counts = reactive({
  devices: 0,
  running: 0,
  gateway: false,
  alert: false,
  alertCount: 0,
});

const initial = computed(() =>
  (auth.username || "A").slice(0, 1).toUpperCase()
);

const crumb = computed(() => {
  if (route.path.startsWith("/tasks/create")) {
    return { label: "压测任务", path: "/tasks" };
  }
  if (/^\/tasks\/[^/]+\/report/.test(route.path)) {
    return { label: "任务监控", path: `/tasks/${route.params.id}` };
  }
  if (/^\/tasks\/[^/]+/.test(route.path)) {
    return { label: "压测任务", path: "/tasks" };
  }
  return null;
});

function isActive(path: string) {
  if (path === "/tasks") {
    return route.path.startsWith("/tasks") && !route.path.startsWith("/tasks/create");
  }
  if (path === "/tasks/create") return route.path.startsWith("/tasks/create");
  return route.path === path;
}

function toggleCollapsed() {
  collapsed.value = !collapsed.value;
  try {
    localStorage.setItem("monkeyhub-rail-collapsed", collapsed.value ? "1" : "0");
  } catch {
    // ignore storage restriction
  }
}

let countsTimer: number | undefined;

async function loadCounts() {
  try {
    const { data } = await http.get("/dashboard/summary");
    counts.devices = data.devices?.total ?? 0;
    counts.running = data.tasks?.running ?? 0;
    counts.gateway = (data.agents?.online ?? 0) > 0;
    const issueTotal = data.issues?.total ?? 0;
    const failedRecent = (data.recent_tasks || []).filter(
      (t: any) => t.error_summary || (t.failure_reasons && t.failure_reasons.length > 0)
    ).length;
    counts.alertCount = issueTotal > 0 ? issueTotal : failedRecent;
    counts.alert = counts.alertCount > 0;
  } catch {
    // keep previous counts on transient failure
  }
}

const { connecting, connect } = useAgentConnect(async () => {
  await loadCounts();
});

function onUserCommand(command: string) {
  if (command === "logout") {
    auth.logout();
    router.push("/login");
  }
}

watch(
  () => route.path,
  () => {
    loadCounts();
  }
);

function syncVisibility() {
  document.documentElement.classList.toggle("mh-hidden", document.visibilityState !== "visible");
}

onMounted(() => {
  syncVisibility();
  document.addEventListener("visibilitychange", syncVisibility);
  loadCounts();
  countsTimer = window.setInterval(() => {
    if (document.visibilityState === "visible") {
      loadCounts();
    }
  }, 20000);
});

onUnmounted(() => {
  document.removeEventListener("visibilitychange", syncVisibility);
  document.documentElement.classList.remove("mh-hidden");
  if (countsTimer) clearInterval(countsTimer);
});
</script>

<style scoped>
.mh-shell {
  display: flex;
  height: 100vh;
  overflow: hidden;
  background: var(--ground);
}

/* ---------------- Rail ---------------- */

.mh-rail {
  width: 160px;
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  background: var(--shell);
  color: var(--shell-text);
  border-right: 1px solid var(--shell-deep);
  transition: width 180ms var(--ease-out), background-color 200ms var(--ease-out);
}

.mh-brand {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 11px;
  border-bottom: 1px solid var(--shell-border);
  min-width: 0;
}

.mh-brand-mark {
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  background: var(--brand-mark-bg);
}

.mh-brand-text {
  min-width: 0;
}

.mh-brand-name {
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: #f4f7f6;
  line-height: 1.1;
  white-space: nowrap;
}

.mh-brand-sub {
  margin-top: 2px;
  font-size: 11px;
  letter-spacing: 0.015em;
  color: var(--shell-muted);
  white-space: nowrap;
}

.mh-nav {
  padding: 10px 7px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.mh-nav-btn {
  width: 100%;
  min-height: 27px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  padding: 5px 7px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--shell-text);
  font-family: inherit;
  font-size: 11px;
  font-weight: 500;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
  transition: background 140ms var(--ease-out), color 140ms var(--ease-out),
    border-color 140ms var(--ease-out);
}

.mh-nav-btn:hover {
  background: var(--shell-hover);
  color: #ffffff;
}

.mh-nav-btn.active {
  background: var(--shell-active-bg);
  border-color: rgba(255, 255, 255, 0.16);
  color: var(--shell-active-fg);
  font-weight: 600;
}

.mh-nav-btn:focus-visible {
  outline: 2px solid #9fd6e6;
  outline-offset: -2px;
}

.mh-nav-left {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.mh-nav-left :deep(.mh-nav-ico) {
  width: 13px;
  height: 13px;
  flex-shrink: 0;
}

.mh-nav-label {
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-nav-alert {
  width: 5px;
  height: 5px;
  flex-shrink: 0;
  border-radius: 999px;
  background: #e0524c;
}

.mh-nav-count {
  flex-shrink: 0;
  padding: 1px 4.5px;
  border-radius: 3px;
  background: var(--shell-count-bg);
  color: #e4f2f6;
  font-size: 9.5px;
  line-height: 1.4;
}

.mh-nav-count.crit {
  background: #c9312b;
  color: #ffffff;
  font-weight: 700;
}

.mh-nav-sep {
  height: 1px;
  margin: 7px 6px;
  background: var(--shell-border);
}

.mh-rail-foot {
  margin-top: auto;
  padding: 9px 11px 10px;
  border-top: 1px solid var(--shell-border);
  background: var(--shell-deep);
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 11px;
  min-width: 0;
}

.mh-rail-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  color: var(--shell-muted);
  white-space: nowrap;
}

.mh-rail-status {
  font-size: 11px;
  font-weight: 600;
  color: #ff9c97;
}

.mh-rail-status.ok {
  color: #7ee2bb;
}

.mh-rail-collapse {
  margin-top: 5px;
  height: 22px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--shell-border);
  border-radius: 3px;
  background: transparent;
  color: var(--shell-muted);
  cursor: pointer;
  transition: background 140ms var(--ease-out), color 140ms var(--ease-out);
}

.mh-rail-collapse:hover {
  background: var(--shell-hover);
  color: #ffffff;
}

.mh-rail-collapse :deep(.mh-nav-ico) {
  width: 12px;
  height: 12px;
}

/* Collapsed rail */
.rail-collapsed .mh-rail {
  width: 56px;
}

.rail-collapsed .mh-brand {
  justify-content: center;
  padding: 12px 8px;
}

.rail-collapsed .mh-brand-text,
.rail-collapsed .mh-nav-label,
.rail-collapsed .mh-nav-count,
.rail-collapsed .mh-nav-alert,
.rail-collapsed .mh-rail-label {
  display: none;
}

.rail-collapsed .mh-nav-btn {
  justify-content: center;
  padding: 6px 0;
}

.rail-collapsed .mh-rail-foot {
  padding: 9px 8px 10px;
}

.rail-collapsed .mh-rail-row {
  justify-content: center;
}

/* ---------------- Work area ---------------- */

.mh-work {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.mh-topbar {
  height: 54px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 16px;
  background: var(--surface);
  border-bottom: 1px solid var(--rule);
}

.mh-title-block {
  min-width: 0;
}

.mh-crumb {
  display: flex;
  align-items: center;
  gap: 0;
  margin-bottom: 1px;
  font-size: 9px;
  letter-spacing: 0.03em;
  color: var(--ink-3);
  white-space: nowrap;
  overflow: hidden;
}

.mh-crumb a {
  color: var(--ink-3);
  text-decoration: none;
}

.mh-crumb a:hover {
  color: var(--ink);
}

.mh-crumb-sep {
  margin: 0 5px;
  color: var(--rule-strong);
}

.mh-crumb-now {
  color: var(--ink-2);
}

.mh-page-title {
  margin: 0;
  font-size: 14.5px;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mh-top-right {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-shrink: 0;
}

.mh-connect-btn .mh-dot {
  margin-right: 1px;
}

.mh-user-btn {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 30px;
  padding: 0 7px 0 4px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--ink);
  font-family: inherit;
  cursor: pointer;
  transition: background 140ms var(--ease-out), border-color 140ms var(--ease-out);
}

.mh-user-btn:hover {
  background: var(--row-hover);
  border-color: var(--rule);
}

.mh-user-avatar {
  width: 22px;
  height: 22px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 3px;
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 10.5px;
  font-weight: 700;
  flex-shrink: 0;
}

.mh-user-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.1;
}

.mh-user-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--ink);
  max-width: 110px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mh-user-chevron {
  width: 9px;
  height: 9px;
  color: var(--ink-3);
  flex-shrink: 0;
}

.mh-user-pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 5px 9px 6px;
  font-size: 11px;
  color: var(--ink-2);
}

.mh-user-pop-logout {
  color: var(--crit);
  font-weight: 600;
}

.mh-main {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 14px 16px 26px;
  background: var(--ground);
}

@media (max-width: 1180px) {
  .mh-rail {
    width: 56px;
  }
  .mh-brand {
    justify-content: center;
    padding: 12px 8px;
  }
  .mh-brand-text,
  .mh-nav-label,
  .mh-nav-count,
  .mh-nav-alert,
  .mh-rail-label,
  .mh-rail-collapse {
    display: none;
  }
  .mh-nav-btn {
    justify-content: center;
    padding: 6px 0;
  }
  .mh-rail-foot {
    padding: 9px 8px 10px;
  }
  .mh-rail-row {
    justify-content: center;
  }
}

@media (max-width: 900px) {
  .mh-main {
    padding: 12px 12px 22px;
  }
  .mh-topbar {
    padding: 0 12px;
  }
  .mh-connect-btn {
    display: none;
  }
  .mh-user-meta {
    display: none;
  }
}
</style>
