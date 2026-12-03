<div align="center">

# MonkeyHub

**轻量级分布式 Android 稳定性压测平台**

云端 Web 统一管理 · 多宿主机真机群控 · `adb_monkey` & `Fastbot_Android` · 按需 `scrcpy` 实时投屏

<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Vue-3.5-4FC08D?logo=vuedotjs&logoColor=white" alt="Vue 3" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose" />
  <a href="https://github.com/xlm96/monkey-hub/stargazers">
    <img src="https://img.shields.io/github/stars/xlm96/monkey-hub?style=flat" alt="GitHub Stars" />
  </a>
  <a href="https://github.com/xlm96/monkey-hub/issues">
    <img src="https://img.shields.io/github/issues/xlm96/monkey-hub?style=flat" alt="GitHub Issues" />
  </a>
</p>

</div>

---

MonkeyHub 面向移动 QA 与测试开发团队。插有测试机的电脑只需通过 **网页一键唤起** 或执行一条命令反向接入云端，即可在浏览器中统一完成多机压测、实时投屏、Crash/ANR 指纹去重、性能监控、定时回归与邮件告警。

## 核心特性

- **零入站端口 · 按需一键接入**：Agent 通过 WebSocket 主动出站注册；支持 `monkeyhub://` 协议，在平台点击 **「一键连接本机」** 即可按需启动、关闭窗口即断开。
- **双压测引擎**：支持 `adb_monkey`（三层配置合并与单机覆写）与 `Fastbot_Android`（内置依赖包及 Android 15+ 兼容补丁，支持黑白名单与自定义规则）。
- **按需 `scrcpy` 实时投屏**：内置 `scrcpy-server`，仅打开画面时拉起 H.264 串流（WebCodecs / `jmuxer` / `screencap` 自动适配），关闭即释放。
- **全链路可观测与报告**：实时日志流、Crash/ANR/Native Crash 自动去重与现场截图、CPU/PSS 内存/温度曲线联动，支持导出 HTML / ZIP / JSON 报告。
- **团队协作与自动化**：支持多账号注册与管理员「权限审批」分组、APK 上传按 MD5 缓存自动安装、Cron 定时压测与 SMTP 邮件告警。

## 界面预览

| 设备与节点池 | 新建多机压测任务 |
| :---: | :---: |
| ![设备与节点池](docs/images/devices-pool.png) | ![新建多机压测任务](docs/images/task-create.png) |

| 压测任务列表 | 稳定性压测报告 |
| :---: | :---: |
| ![压测任务列表](docs/images/task-list.jpg) | ![稳定性压测报告](docs/images/task-report.png) |

| 导出的 HTML 离线测试报告 |
| :---: |
| ![导出的 HTML 测试报告](docs/images/report-html-export.jpg) |

## 架构概览

```mermaid
flowchart LR
    Browser["Web 控制台 (Vue 3)"] <-->|"HTTP / WS"| Nginx["Nginx 反向代理"]
    Nginx --> Server["FastAPI Center Server<br/>API · WS 网关 · 调度 · 告警"]
    Server --> Storage[("SQLite + Storage")]
    Agent1["宿主机 A Agent"] -.->|"出站 WS 注册 & 推流"| Nginx
    Agent2["宿主机 B Agent"] -.->|"出站 WS 注册 & 推流"| Nginx
    Agent1 <-->|"ADB"| Dev1["USB 真机 1..N"]
    Agent2 <-->|"ADB"| Dev2["USB 真机 1..N"]
```

---

## 快速开始

### 前置条件

- **Python** `3.10+`、**Node.js** `18+`（源码构建前端时需要）
- **ADB**：宿主机安装 `adb` 并加入 `PATH`，测试机开启「USB 调试」并通过 `adb devices` 确认在线

### 1. 部署中心服务端

#### 方式 A：Docker Compose 部署（推荐团队使用）

在仓库根目录创建 `.env`（建议修改密钥与密码）：

```env
MONKEYHUB_JWT_SECRET=replace-with-strong-jwt-secret
MONKEYHUB_ADMIN_USERNAME=admin
MONKEYHUB_ADMIN_PASSWORD=replace-with-strong-admin-password
MONKEYHUB_AGENT_TOKEN=replace-with-strong-agent-token
MONKEYHUB_PUBLIC_BASE_URL=http://你的服务器IP:8080
```

启动服务（默认暴露 `8080` 端口）：

```bash
docker compose up -d --build
```

#### 方式 B：本地源码运行（推荐开发调试）

```bash
git clone https://github.com/xlm96/monkey-hub.git
cd monkey-hub

python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e ./shared -r ./server/requirements.txt -r ./agent/requirements.txt

cd web && npm install && npm run build && cd ..
python server/run.py --with-local-agent
```

> 单独启动服务端（不带本地 Agent）执行 `python server/run.py`，默认访问 `http://127.0.0.1:8000`；前端热更新开发可在 `web/` 下执行 `npm run dev`（`http://localhost:5173`）。

### 2. 接入宿主机与测试手机

每台插有测试机的电脑安装 `shared` 与 `agent/requirements.txt` 依赖后，任选以下一种方式接入：

- **网页一键连接（推荐，按需启停不常驻）**：
  1. 首次在该电脑注册协议（仅需执行一次，无需管理员权限）：
     ```bash
     python agent/run.py --install-protocol
     ```
  2. 压测前打开 Web **「设备与节点池」**，点击右上角 **「一键连接本机」** 即可拉起连接；测试结束后关闭弹出的终端窗口即断开。
- **手动命令行启动**：
  ```bash
  python agent/run.py --server "ws://你的服务器IP:8080/ws/agent" --token "你的AGENT_TOKEN" --name "office-pc-01"
  ```

---

## 核心功能速览

1. **账号与权限**：默认管理员为 `admin` / `admin123`。新用户可在登录页自行注册（默认为普通用户分组），管理员可在左侧 **「权限审批」** 页面调整用户分组（管理员 / 普通用户）。
2. **设备与实时画面**：在 **「设备与节点池」** 确认节点 `ONLINE`、手机 `IDLE` 后，支持维护设备标签、查看第三方应用包名及按需开启 `scrcpy` 实时投屏与截图。
3. **任务与报告**：在 **「新建多机压测」** 选择引擎、上传 APK 或指定包名、套用参数模板或做单机覆写；任务运行中可看实时日志与性能曲线，结束后可查看指纹去重报告并导出 HTML / ZIP / JSON。
4. **定时与告警**：支持 Cron 定时回归调度与 SMTP 邮件告警（任务完成汇总、首次 Crash / 掉线 / 高温即时通知）。

---

## 关键配置与项目结构

常用环境变量（配置于根目录 `.env` 或 `server/.env`）：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `MONKEYHUB_JWT_SECRET` | `change-me-...` | JWT 签名密钥（**生产必改**） |
| `MONKEYHUB_ADMIN_USERNAME` / `PASSWORD` | `admin` / `admin123` | 初始管理员账号密码（**生产必改**） |
| `MONKEYHUB_AGENT_TOKEN` | `monkeyhub-agent-token-change-me` | Agent 接入认证密钥（**生产必改**） |
| `MONKEYHUB_PUBLIC_BASE_URL` | `http://localhost:8000` | 邮件报告跳转基础 URL（Docker 默认 `:8080`） |

```text
monkey-hub/
├── server/     # FastAPI 中心服务端（API、WS 网关、调度与告警）
├── agent/      # 宿主机 ADB Agent（协议唤起、引擎执行、scrcpy、性能采集）
├── shared/     # Server 与 Agent 共享协议模型
├── web/        # Vue 3 + TypeScript + Element Plus 前端
├── deploy/     # Nginx 反向代理配置（默认上传上限 200M）
└── tests/      # pytest 测试套件（.venv\Scripts\pytest.exe -q）
```

## 常见问题

- **设备或宿主机显示 `OFFLINE`**：本机未启动 Agent 或连接窗口已关闭，在网页点击 **「一键连接本机」** 或重新运行 `agent/run.py` 即可。
- **开代理后 Agent 连不上内网服务端**：回环地址已自动直连；连接局域网 IP 时请为该网段配置代理绕过。
- **Docker 下传大 APK 报 `413`**：调大 [`deploy/nginx.conf`](deploy/nginx.conf) 中的 `client_max_body_size` 并重建 `web` 容器。

## 致谢

- [Genymobile/scrcpy](https://github.com/Genymobile/scrcpy)（Apache-2.0）：内置 `scrcpy-server` 用于按需 H.264 实时画面推流
- [bytedance/Fastbot_Android](https://github.com/bytedance/Fastbot_Android)（Fastbot Revised License）：内置 Fastbot_Android 运行依赖用于智能遍历压测
- [FastAPI](https://fastapi.tiangolo.com/) · [Vue 3](https://vuejs.org/) · [Element Plus](https://element-plus.org/) · [Apache ECharts](https://echarts.apache.org/) · [jmuxer](https://github.com/samirkumardas/jmuxer) · [APScheduler](https://apscheduler.readthedocs.io/)
