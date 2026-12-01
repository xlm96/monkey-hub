<template>
  <div class="login-wrapper">
    <el-card class="login-card" shadow="always">
      <div class="login-head">
        <div class="logo-dot">M</div>
        <h2>MonkeyHub 稳定性压测平台</h2>
        <p>云端管理 · 分布式 USB 真机集群 · 参数化 Monkey</p>
      </div>

      <el-form :model="form" @submit.prevent="onSubmit" label-position="top">
        <el-form-item label="账号">
          <el-input v-model="form.username" placeholder="admin" size="large" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="form.password" type="password" show-password placeholder="请输入密码" size="large" />
        </el-form-item>
        <el-button type="primary" size="large" native-type="submit" :loading="loading" style="width: 100%; margin-top: 8px">
          登录控制台
        </el-button>
      </el-form>

      <div class="hint">默认初始账号: <code>admin</code> / <code>admin123</code>（可通过环境变量修改）</div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { useAuthStore } from "@/stores/auth";

const router = useRouter();
const auth = useAuthStore();
const loading = ref(false);
const form = reactive({ username: "admin", password: "" });

async function onSubmit() {
  if (!form.username || !form.password) {
    ElMessage.warning("请输入账号和密码");
    return;
  }
  loading.value = true;
  try {
    await auth.login(form.username, form.password);
    router.push("/dashboard");
  } catch (err: any) {
    ElMessage.error(err?.response?.data?.detail || "登录失败");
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
  width: 410px;
  border-radius: 14px;
  padding: 12px 10px;
}
.login-head {
  text-align: center;
  margin-bottom: 24px;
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
.hint {
  margin-top: 18px;
  font-size: 12px;
  color: var(--text-muted);
  text-align: center;
}
</style>
