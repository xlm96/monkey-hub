# MonkeyHub · 轻量级分布式 Android 稳定性压测平台

MonkeyHub 面向测试开发与移动 QA 团队，支持 **云端 Web 统一管理** 与 **本地多宿主机 USB 真机群控**，为每台 Android 设备提供**差异化的 Monkey 压测参数配置**、**按时长精准安全停机**、**伴随式 Crash / ANR 捕获与指纹去重**。

## 架构特点

- **中心 Server + 反向连接 Agent**：插有测试手机的本地电脑（Windows/macOS/Linux）无需公网 IP 或开放入站端口，Agent 主动出站建立 WebSocket 长连接注册上线。
- **配置模型**：支持「参数模板库 → 任务全局默认配置 → 单台设备独立覆写（Override）」三层合并与命令行实时预览。
- **精准生命周期管理**：按压测时长停止时，Agent 会显式查杀手机端 `com.android.commands.monkey` 进程后再关闭宿主机子进程，杜绝端侧孤儿进程。
- **断网不断测**：公网抖动时 Agent 本地继续压测并将关键状态与异常写入本地缓冲，重连后自动续传。
- **可插拔引擎抽象**：内置原生 `adb_monkey` 与字节跳动 **Fastbot (`Fastbot_Android`)** 智能遍历引擎（支持 Web 一键上传依赖包自动 MD5 分发、Activity 黑白名单、控件黑名单及 XPath 动作脚本），通过 `BaseStressEngine` 预留 `Maxim` 扩展。

---

## 一、 单机本地快速启动（开发/个人调试）

### 1. 准备 Python 环境
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -e ./shared -r ./server/requirements.txt
```

### 2. 启动服务端（可自带本地 Agent）
```bash
# 一键同时拉起 Server (:8000) 与本机 USB ADB Agent
python server/run.py --with-local-agent
```

### 3. 启动 Web 前端开发服务
```bash
cd web
npm install
npm run dev
```
浏览器访问 `http://localhost:5173`，默认账号 `admin` / `admin123`。

> 如果先在 `web/` 执行 `npm run build`，Server 会自动托管 `web/dist` 静态资源，直接访问 `http://127.0.0.1:8000` 即可。

---

## 二、 云端部署 & 接入远程宿主机

### 1. 云端服务器部署（Docker Compose）
```bash
# 建议先设置环境变量修改默认密码和 Token
export MONKEYHUB_JWT_SECRET="your-strong-jwt-secret"
export MONKEYHUB_ADMIN_PASSWORD="your-strong-password"
export MONKEYHUB_AGENT_TOKEN="your-agent-secret-token"

docker compose up -d --build
```
服务默认暴露在 `8080` 端口（可在外层挂接 HTTPS/WSS 证书反代）。

### 2. 任意测试电脑接入云端
在插有 Android 手机的本地电脑上安装 `shared` 与 `agent/requirements.txt`：
```bash
pip install -e ./shared -r ./agent/requirements.txt
python agent/run.py \
  --server "wss://你的云端域名/ws/agent" \
  --token "your-agent-secret-token" \
  --name "office-win-pc-01"
```

---

## 三、 自动化测试
```bash
.venv\Scripts\pytest.exe -v tests/
```

## 后续路线图
- **Phase 1（已完成）**：中心 Server + 反向连接 Agent、多机差异化参数配置、按时长精准停机、Crash/ANR 捕获与指纹去重、HTML/ZIP/JSON 报告导出。
- **Phase 2（已完成）**：性能监控曲线（CPU / PSS 内存 / 温度 / 电量 + Crash 时间点联动标注）、APK 上传自动解析包名与 Agent MD5 缓存装包、APScheduler Cron 定时压测调度、SMTP 邮件告警（任务完成汇总 & 首次 Crash/掉线/过温实时通知）。
- **Phase 3（进行中）**：已接入 **Fastbot_Android** 智能遍历引擎（含云端依赖包上传分发 & 高级规则配置）；后续可扩展 Web 端按需 `scrcpy` 画面实时预览、接入 `Maxim` 引擎、企微/钉钉/飞书 Webhook 告警。
