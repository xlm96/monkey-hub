import { createRouter, createWebHistory } from "vue-router";
import { TOKEN_KEY } from "@/api/http";
import { useAuthStore } from "@/stores/auth";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: () => import("@/views/LoginView.vue"),
      meta: { public: true },
    },
    {
      path: "/",
      component: () => import("@/layouts/MainLayout.vue"),
      redirect: "/dashboard",
      children: [
        {
          path: "dashboard",
          name: "dashboard",
          component: () => import("@/views/DashboardView.vue"),
          meta: { title: "平台总览" },
        },
        {
          path: "devices",
          name: "devices",
          component: () => import("@/views/DevicesView.vue"),
          meta: { title: "设备与节点池" },
        },
        {
          path: "tasks",
          name: "tasks",
          component: () => import("@/views/TasksView.vue"),
          meta: { title: "压测任务" },
        },
        {
          path: "tasks/create",
          name: "task-create",
          component: () => import("@/views/TaskCreateView.vue"),
          meta: { title: "新建多机压测任务" },
        },
        {
          path: "tasks/:id",
          name: "task-detail",
          component: () => import("@/views/TaskDetailView.vue"),
          meta: { title: "任务监控详情" },
        },
        {
          path: "tasks/:id/report",
          name: "task-report",
          component: () => import("@/views/ReportDetailView.vue"),
          meta: { title: "稳定性压测报告" },
        },
        {
          path: "templates",
          name: "templates",
          component: () => import("@/views/TemplatesView.vue"),
          meta: { title: "参数模板库" },
        },
        {
          path: "schedules",
          name: "schedules",
          component: () => import("@/views/SchedulesView.vue"),
          meta: { title: "定时压测调度" },
        },
        {
          path: "alerts",
          name: "alerts",
          component: () => import("@/views/AlertsView.vue"),
          meta: { title: "邮件告警设置" },
        },
        {
          path: "permissions",
          name: "permissions",
          component: () => import("@/views/PermissionApprovalView.vue"),
          meta: { title: "权限审批", requiresAdmin: true },
        },
      ],
    },
  ],
});

router.beforeEach(async (to) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!to.meta.public && !token) {
    return { name: "login" };
  }
  if (to.name === "login" && token) {
    return { name: "dashboard" };
  }

  const auth = useAuthStore();
  if (token && !auth.profileLoaded) {
    try {
      await auth.fetchMe();
    } catch {
      auth.logout();
      return { name: "login" };
    }
  }
  if (to.meta.requiresAdmin && !auth.isAdmin) {
    return { name: "dashboard" };
  }
  return true;
});

export default router;
