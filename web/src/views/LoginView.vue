<template>
  <div class="login-wrapper">
    <el-card class="login-card" shadow="always">
      <div class="login-head">
        <div class="logo-dot">M</div>
        <h2>MonkeyHub 稳定性压测平台</h2>
        <p>云端管理 · 分布式 USB 真机集群 · 参数化 Monkey</p>
      </div>

      <el-tabs v-model="activeTab" stretch class="auth-tabs">
        <el-tab-pane label="登录" name="login">
          <el-form :model="loginForm" @submit.prevent="onLogin" label-position="top">
            <el-form-item label="账号">
              <el-input v-model="loginForm.username" placeholder="请输入账号" size="large" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input
                v-model="loginForm.password"
                type="password"
                show-password
                placeholder="请输入密码"
                size="large"
                @keyup.enter="onLogin"
              />
            </el-form-item>
            <el-button
              type="primary"
              size="large"
              native-type="submit"
              :loading="loading"
              style="width: 100%; margin-top: 8px"
            >
              登录控制台
            </el-button>
          </el-form>

          <div class="hint">
            默认初始账号: <code>admin</code> / <code>admin123</code>（可通过环境变量修改）
          </div>
        </el-tab-pane>

        <el-tab-pane label="注册" name="register">
          <el-form :model="registerForm" @submit.prevent="onRegister" label-position="top">
            <el-form-item label="账号">
              <el-input
                v-model="registerForm.username"
                placeholder="3~32 位字母、数字、下划线或短横线"
                size="large"
              />
            </el-form-item>
            <el-form-item label="密码">
              <el-input
                v-model="registerForm.password"
                type="password"
                show-password
                placeholder="6~64 位密码"
                size="large"
              />
            </el-form-item>
            <el-form-item label="确认密码">
              <el-input
                v-model="registerForm.confirmPassword"
                type="password"
                show-password
                placeholder="请再次输入密码"
                size="large"
                @keyup.enter="onRegister"
              />
            </el-form-item>
            <el-button
              type="success"
              size="large"
              native-type="submit"
              :loading="loading"
              style="width: 100%; margin-top: 8px"
            >
              注册并登录
            </el-button>
          </el-form>

          <div class="hint">新注册账号默认进入普通用户分组</div>
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { useAuthStore } from "@/stores/auth";

const USERNAME_RE = /^[A-Za-z0-9_-]{3,32}$/;

const router = useRouter();
const auth = useAuthStore();
const activeTab = ref<"login" | "register">("login");
const loading = ref(false);

const loginForm = reactive({ username: "admin", password: "" });
const registerForm = reactive({ username: "", password: "", confirmPassword: "" });

function errorMessage(err: any, fallback: string) {
  const detail = err?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

async function onLogin() {
  const username = loginForm.username.trim();
  if (!username || !loginForm.password) {
    ElMessage.warning("请输入账号和密码");
    return;
  }
  loading.value = true;
  try {
    await auth.login(username, loginForm.password);
    ElMessage.success("登录成功");
    router.push("/dashboard");
  } catch (err: any) {
    ElMessage.error(errorMessage(err, "登录失败"));
  } finally {
    loading.value = false;
  }
}

async function onRegister() {
  const username = registerForm.username.trim();
  if (!USERNAME_RE.test(username)) {
    ElMessage.warning("账号需为 3~32 位字母、数字、下划线或短横线");
    return;
  }
  if (registerForm.password.length < 6 || registerForm.password.length > 64) {
    ElMessage.warning("密码长度需为 6~64 位");
    return;
  }
  if (registerForm.password !== registerForm.confirmPassword) {
    ElMessage.warning("两次输入的密码不一致");
    return;
  }
  loading.value = true;
  try {
    await auth.register(username, registerForm.password);
    ElMessage.success("注册成功，已自动登录");
    router.push("/dashboard");
  } catch (err: any) {
    ElMessage.error(errorMessage(err, "注册失败"));
  } finally {
    loading.value = false;
  }
}
</script>

<style scoped>
.login-wrapper {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: radial-gradient(circle at top left, #1e293b, #0f172a 60%);
}
.login-card {
  width: 420px;
  border-radius: 14px;
  padding: 12px 10px;
}
.login-head {
  text-align: center;
  margin-bottom: 12px;
}
.logo-dot {
  width: 48px;
  height: 48px;
  margin: 0 auto 12px;
  border-radius: 12px;
  background: linear-gradient(135deg, #2563eb, #0ea5e9);
  color: #fff;
  font-size: 24px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}
.login-head h2 {
  margin: 0;
  font-size: 20px;
}
.login-head p {
  margin: 6px 0 0;
  font-size: 12.5px;
  color: var(--text-muted);
}
.auth-tabs :deep(.el-tabs__header) {
  margin-bottom: 18px;
}
.hint {
  margin-top: 18px;
  font-size: 12px;
  color: var(--text-muted);
  text-align: center;
}
</style>
