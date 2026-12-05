<template>
  <div class="mh-login">
    <aside class="mh-login-brand">
      <div class="mh-login-brand-top">
        <div class="mh-login-lockup">
          <div class="mh-login-mark">
            <svg width="20" height="20" viewBox="0 0 16 16" fill="none" aria-hidden="true">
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
          <div>
            <div class="mh-login-brand-name">MonkeyHub</div>
            <div class="mh-login-brand-sub mono">AGENT · SCRCPY · MONKEY</div>
          </div>
        </div>
        <span class="mh-login-tag mono">LAN / 内网自托管</span>
      </div>

      <div class="mh-login-hero">
        <h1>分布式 Android<br />稳定性压测平台</h1>
        <p>
          多宿主机反向接入，统一完成多机压测、按需实时投屏、
          Crash / ANR 指纹去重与离线报告导出。
        </p>
      </div>

      <div class="mh-login-topology">
        <div class="mh-login-topology-head mono">
          <span>FLEET TOPOLOGY</span>
          <span class="mh-login-live"><span class="mh-dot is-sm is-ok" />ON-DEMAND</span>
        </div>
        <svg viewBox="0 0 460 208" class="mh-login-map" role="img" aria-label="宿主 Agent 反向连接中心服务与 USB 真机的拓扑示意">
          <defs>
            <marker id="mh-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M0 0L8 4L0 8Z" fill="rgba(208,225,230,0.5)" />
            </marker>
          </defs>

          <rect x="158" y="10" width="144" height="36" rx="4" class="map-box map-box-strong" />
          <text x="230" y="25" text-anchor="middle" class="map-title">MONKEYHUB SERVER</text>
          <text x="230" y="37" text-anchor="middle" class="map-sub">FASTAPI · WS · SQLITE</text>

          <path d="M230 46V78" class="map-wire" marker-end="url(#mh-arrow)" />
          <path d="M230 78H72V108" class="map-wire" marker-end="url(#mh-arrow)" />
          <path d="M230 78V108" class="map-wire" marker-end="url(#mh-arrow)" />
          <path d="M230 78H388V108" class="map-wire" marker-end="url(#mh-arrow)" />
          <text x="236" y="93" class="map-note">OUTBOUND WS</text>

          <g>
            <rect x="16" y="108" width="112" height="30" rx="4" class="map-box" />
            <circle cx="28" cy="123" r="3" class="map-dot map-dot-ok" />
            <text x="38" y="120" class="map-title">office-pc-01</text>
            <text x="38" y="130" class="map-sub">WIN · USB</text>
          </g>
          <g>
            <rect x="174" y="108" width="112" height="30" rx="4" class="map-box" />
            <circle cx="186" cy="123" r="3" class="map-dot map-dot-ok" />
            <text x="196" y="120" class="map-title">lab-mac-02</text>
            <text x="196" y="130" class="map-sub">MAC · USB</text>
          </g>
          <g>
            <rect x="332" y="108" width="112" height="30" rx="4" class="map-box" />
            <circle cx="344" cy="123" r="3" class="map-dot map-dot-warn" />
            <text x="354" y="120" class="map-title">bench-linux-03</text>
            <text x="354" y="130" class="map-sub">LINUX · USB</text>
          </g>

          <path d="M72 138V164" class="map-wire map-wire-soft" />
          <path d="M230 138V164" class="map-wire map-wire-soft" />
          <path d="M388 138V164" class="map-wire map-wire-soft" />

          <g>
            <rect x="26" y="164" width="92" height="24" rx="3" class="map-device" />
            <circle cx="38" cy="176" r="3" class="map-dot map-dot-busy" />
            <text x="46" y="179" class="map-dev">Redmi K80</text>
          </g>
          <g>
            <rect x="184" y="164" width="92" height="24" rx="3" class="map-device" />
            <circle cx="196" cy="176" r="3" class="map-dot map-dot-ok" />
            <text x="204" y="179" class="map-dev">Pixel 9</text>
          </g>
          <g>
            <rect x="342" y="164" width="92" height="24" rx="3" class="map-device" />
            <circle cx="354" cy="176" r="3" class="map-dot map-dot-crit" />
            <text x="362" y="179" class="map-dev">Xiaomi 14</text>
          </g>
        </svg>
      </div>

      <div class="mh-login-facts">
        <div class="mh-login-fact">
          <span class="mh-login-fact-k mono">ENGINES</span>
          <span><code>adb_monkey</code> · <code>Fastbot_Android</code></span>
        </div>
        <div class="mh-login-fact">
          <span class="mh-login-fact-k mono">STREAM</span>
          <span>WebCodecs / MSE H.264 · <code>screencap</code> 降级</span>
        </div>
        <div class="mh-login-fact">
          <span class="mh-login-fact-k mono">REPORTS</span>
          <span>HTML / ZIP / JSON · 指纹去重 · 邮件告警</span>
        </div>
      </div>

      <div class="mh-login-brand-foot">
        <span class="mh-dot is-sm is-ok" />
        <span>零外部 CDN · 字体与图标随构建本地分发</span>
      </div>
    </aside>

    <main class="mh-login-form-pane">
      <div class="mh-login-form-top">
        <ThemeToggle />
      </div>

      <div class="mh-login-form-wrap">
        <div class="mh-login-form-head">
          <h2>接入控制台</h2>
          <p>使用团队账号登录，或注册新的压测工程师账号。</p>
        </div>

        <div class="mh-login-seg" role="tablist" aria-label="登录方式">
          <button
            type="button"
            role="tab"
            class="mh-seg-btn"
            :class="{ 'is-active': activeTab === 'login' }"
            :aria-selected="activeTab === 'login'"
            @click="activeTab = 'login'"
          >
            登录
          </button>
          <button
            type="button"
            role="tab"
            class="mh-seg-btn"
            :class="{ 'is-active': activeTab === 'register' }"
            :aria-selected="activeTab === 'register'"
            @click="activeTab = 'register'"
          >
            注册新账号
          </button>
        </div>

        <transition name="mh-tab" mode="out-in">
          <el-form
            v-if="activeTab === 'login'"
            key="login"
            :model="loginForm"
            label-position="top"
            @submit.prevent="onLogin"
          >
            <el-form-item label="账号">
              <el-input
                v-model="loginForm.username"
                placeholder="请输入账号"
                size="large"
                autocomplete="username"
              />
            </el-form-item>
            <el-form-item label="密码">
              <el-input
                v-model="loginForm.password"
                type="password"
                show-password
                placeholder="请输入密码"
                size="large"
                autocomplete="current-password"
              />
            </el-form-item>
            <el-button
              type="primary"
              size="large"
              native-type="submit"
              :loading="loading"
              class="mh-login-submit"
            >
              登录控制台
            </el-button>
            <div class="mh-login-hint">
              默认初始账号 <code>admin</code> / <code>admin123</code>（可通过环境变量修改）
            </div>
          </el-form>

          <el-form
            v-else
            key="register"
            :model="registerForm"
            label-position="top"
            @submit.prevent="onRegister"
          >
            <el-form-item label="账号">
              <el-input
                v-model="registerForm.username"
                placeholder="3~32 位字母、数字、下划线或短横线"
                size="large"
                autocomplete="username"
              />
            </el-form-item>
            <el-form-item label="密码">
              <el-input
                v-model="registerForm.password"
                type="password"
                show-password
                placeholder="6~64 位密码"
                size="large"
                autocomplete="new-password"
              />
            </el-form-item>
            <el-form-item label="确认密码">
              <el-input
                v-model="registerForm.confirmPassword"
                type="password"
                show-password
                placeholder="请再次输入密码"
                size="large"
                autocomplete="new-password"
              />
            </el-form-item>
            <el-button
              type="primary"
              size="large"
              native-type="submit"
              :loading="loading"
              class="mh-login-submit"
            >
              注册并登录
            </el-button>
            <div class="mh-login-hint">新注册账号默认进入普通用户分组，可由管理员在权限审批中调整。</div>
          </el-form>
        </transition>
      </div>

      <div class="mh-login-form-foot mono">
        <span>MONKEYHUB · SELF-HOSTED CONSOLE</span>
        <span>zh-CN</span>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { useAuthStore } from "@/stores/auth";
import ThemeToggle from "@/components/ThemeToggle.vue";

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
  if (loading.value) return;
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
  if (loading.value) return;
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
.mh-login {
  display: grid;
  grid-template-columns: minmax(440px, 1.05fr) minmax(400px, 0.95fr);
  min-height: 100vh;
  background: var(--ground);
}

/* ---------------- Brand / topology pane ---------------- */

.mh-login-brand {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0;
  min-width: 0;
  padding: 26px 32px 20px;
  background: var(--shell);
  color: var(--shell-text);
  border-right: 1px solid var(--shell-deep);
  overflow: hidden;
}

.mh-login-brand-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.mh-login-lockup {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.mh-login-mark {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 5px;
  background: var(--brand-mark-bg);
  flex-shrink: 0;
}

.mh-login-brand-name {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: #f4f7f6;
  line-height: 1.1;
}

.mh-login-brand-sub {
  margin-top: 4px;
  font-size: 16.5px;
  letter-spacing: 0.03em;
  color: var(--shell-muted);
}

.mh-login-tag {
  padding: 3px 9px;
  border: 1px solid var(--shell-border);
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.04);
  color: var(--shell-muted);
  font-size: 16px;
  letter-spacing: 0.03em;
  white-space: nowrap;
}

.mh-login-hero {
  margin-top: clamp(28px, 6vh, 64px);
}

.mh-login-hero h1 {
  margin: 0;
  font-size: clamp(32px, 3.6vw, 46px);
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.14;
  color: #f6f8f7;
}

.mh-login-hero p {
  margin: 16px 0 0;
  max-width: 44ch;
  font-size: 18px;
  line-height: 1.7;
  color: var(--shell-muted);
}

.mh-login-topology {
  margin-top: clamp(20px, 4vh, 40px);
  padding: 12px 14px 10px;
  border: 1px solid var(--shell-border);
  border-radius: 4px;
  background: rgba(5, 15, 20, 0.28);
}

.mh-login-topology-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 16px;
  letter-spacing: 0.04em;
  color: var(--shell-muted);
  margin-bottom: 6px;
}

.mh-login-live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #7ee2bb;
}

.mh-login-map {
  display: block;
  width: 100%;
  height: auto;
}

.map-box {
  fill: rgba(255, 255, 255, 0.025);
  stroke: rgba(208, 225, 230, 0.28);
  stroke-width: 1;
}

.map-box-strong {
  fill: rgba(255, 255, 255, 0.055);
  stroke: rgba(208, 225, 230, 0.42);
}

.map-wire {
  fill: none;
  stroke: rgba(208, 225, 230, 0.32);
  stroke-width: 1;
}

.map-wire-soft {
  stroke-dasharray: 3 3;
  stroke: rgba(208, 225, 230, 0.18);
}

.map-title {
  fill: #d0e1e6;
  font-family: var(--font-mono);
  font-size: 8px;
  font-weight: 500;
  letter-spacing: 0.02em;
}

.map-sub {
  fill: #8aa5ae;
  font-family: var(--font-mono);
  font-size: 6.5px;
  letter-spacing: 0.02em;
}

.map-note {
  fill: #8aa5ae;
  font-family: var(--font-mono);
  font-size: 6.5px;
  letter-spacing: 0.04em;
}

.map-device {
  fill: rgba(255, 255, 255, 0.04);
  stroke: rgba(208, 225, 230, 0.22);
  stroke-width: 1;
}

.map-dev {
  fill: #bed2d8;
  font-family: var(--font-mono);
  font-size: 7.5px;
}

.map-dot-ok {
  fill: #34d399;
}
.map-dot-warn {
  fill: #f6c86e;
}
.map-dot-crit {
  fill: #e0524c;
}
.map-dot-busy {
  fill: #84c8fb;
}

.mh-login-facts {
  display: flex;
  flex-direction: column;
  gap: 0;
  margin-top: 18px;
  border-top: 1px solid var(--shell-border);
}

.mh-login-fact {
  display: flex;
  align-items: baseline;
  gap: 14px;
  padding: 9px 0;
  border-bottom: 1px solid var(--shell-border);
  font-size: 18px;
  color: var(--shell-text);
  line-height: 1.5;
}

.mh-login-fact-k {
  width: 96px;
  flex-shrink: 0;
  font-size: 16px;
  letter-spacing: 0.04em;
  color: var(--shell-muted);
}

.mh-login-fact code {
  font-family: var(--font-mono);
  font-size: 15.5px;
  color: #d9edf2;
}

.mh-login-brand-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: auto;
  padding-top: 16px;
  font-size: 17px;
  color: var(--shell-muted);
}

/* ---------------- Form pane ---------------- */

.mh-login-form-pane {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--ground);
}

.mh-login-form-top {
  display: flex;
  justify-content: flex-end;
  padding: 16px 18px 0;
}

.mh-login-form-wrap {
  width: 100%;
  max-width: 480px;
  margin: auto;
  padding: 28px 24px;
}

.mh-login-form-head h2 {
  margin: 0;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.03em;
  color: var(--ink);
}

.mh-login-form-head p {
  margin: 6px 0 0;
  font-size: 18px;
  line-height: 1.6;
  color: var(--ink-3);
}

.mh-login-seg {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2px;
  margin: 20px 0 18px;
  padding: 2px;
  border: 1px solid var(--rule);
  border-radius: 4px;
  background: var(--surface-tint);
}

.mh-login-seg :deep(.mh-seg-btn) {
  height: 38px;
  font-size: 16.5px;
}

.mh-login-submit {
  width: 100%;
  margin-top: 6px;
}

.mh-login-hint {
  margin-top: 16px;
  font-size: 17px;
  line-height: 1.7;
  color: var(--ink-3);
}

.mh-login-hint code {
  padding: 2px 5px;
  border: 1px solid var(--rule);
  border-radius: 3px;
  background: var(--surface-tint);
  color: var(--ink-2);
  font-size: 15px;
}

.mh-login-form-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 16px 20px;
  font-size: 16px;
  letter-spacing: 0.04em;
  color: var(--ink-3);
}

@media (max-width: 1000px) {
  .mh-login {
    grid-template-columns: 1fr;
  }
  .mh-login-brand {
    border-right: none;
    border-bottom: 1px solid var(--shell-deep);
    padding: 18px 20px 16px;
  }
  .mh-login-hero {
    margin-top: 22px;
  }
  .mh-login-hero h1 {
    font-size: 25px;
  }
  .mh-login-hero p {
    margin-top: 8px;
  }
  .mh-login-topology,
  .mh-login-facts {
    display: none;
  }
  .mh-login-brand-foot {
    display: none;
  }
  .mh-login-form-wrap {
    margin: 0 auto;
    padding-top: 30px;
  }
}
</style>
