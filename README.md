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

- **中心 Server + 反向连接 Agent**：宿主机（Windows / macOS / Linux）无需公网 IP 或开放端口，支持命令行或网页 `monkeyhub://` 一键出站接入。
- **双压测引擎**：
  - **`adb_monkey`**：支持「参数模板 → 任务默认 → 单机覆写」三层配置、命令实时预览与按时长精准停机。
  - **`fastbot` (`Fastbot_Android`)**：支持 `reuseq` / `monkeyq`、Activity 与控件黑白名单、`max.xpath.actions` / `max.config`；内置依赖包与 Android 15+ 兼容补丁（`fastbot-compat.jar`），并支持 Web 端上传分发。
- **按需 `scrcpy` 实时投屏**：内置 `scrcpy-server`（v5.0.1），打开「实时画面」时才拉起 H.264 串流（支持 WebCodecs、`jmuxer` MSE 与 `screencap` 自动降级），多端共享单路流，关闭即释放。
- **全链路可观测**：实时日志按需推送；伴随 `logcat` 自动捕获 Java Crash / ANR / Native Crash 并指纹去重与截图；采集 CPU、PSS 内存、Heap 与温电量曲线；任务 `FAILED` 时支持查看退出摘要与下载完整日志。
- **轨道调度台与日夜双主题**：支持右上角单图标一键切换 **日间（暖骨白）/ 夜间（靛青黑）** 双模式（含 ECharts 性能曲线实时联动重绘）；总览页内置 **「宿主—真机拓扑调度带」** 与 **「即时排障面板」**，点击节点即可联动查看运行态、堆栈与拉起 `scrcpy` 投屏；字体与图标全部本地自托管（零外网 CDN），适配纯局域网离线部署。
- **自动化闭环**：支持多账号注册与权限分组审批、APK 上传按 MD5 缓存自动安装、Cron 定时回归、SMTP 邮件告警及 HTML / ZIP / JSON 报告导出。

## 界面预览

| 集群调度台（日间模式 · 暖骨白） | 集群调度台（夜间模式 · 靛青黑） |
| :---: | :---: |
| ![集群调度台-日间](docs/images/dashboard-light.png) | ![集群调度台-夜间](docs/images/dashboard-dark.png) |

| 登录页（双栏拓扑布局） | 设备与节点池（表格 / 节点双视图） |
| :---: | :---: |
| ![登录页](docs/images/login.png) | ![设备与节点池](docs/images/devices-pool.png) |

| 新建多机压测任务 | 稳定性压测报告（夜间模式 · ECharts 异常联动） |
| :---: | :---: |
| ![新建多机压测任务](docs/images/task-create.png) | ![稳定性压测报告](docs/images/task-report.png) |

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

1. **拉取源码并进入项目目录**

```bash
git clone https://github.com/xlm96/monkey-hub.git
cd monkey-hub
```

2. **创建并激活 Python 虚拟环境**

```bash
python -m venv .venv
```

- Windows PowerShell：
```powershell
.venv\Scripts\activate
```
- Linux / macOS：
```bash
source .venv/bin/activate
```

3. **安装后端与 Agent 依赖**

```bash
pip install -e ./shared -r ./server/requirements.txt -r ./agent/requirements.txt
```

4. **安装前端依赖**

```bash
cd web
npm install
cd ..
```

5. **启动服务（按需二选一）**

- **方式 B1：单进程直接运行（后端托管前端静态产物）**

```bash
cd web
npm run build
cd ..
python server/run.py --with-local-agent
```

启动后访问 `http://127.0.0.1:8000`（初始账号 `admin` / `admin123`；若需单独启动服务端不带本机 Agent，去掉 `--with-local-agent`）。

- **方式 B2：前后端热更新调试（推荐开发改代码时使用，需开两个终端）**

终端 1（启动后端并开启 `--reload`）：
```powershell
cd server
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
> Linux / macOS 将第二行替换为 `../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`。

终端 2（启动 Vite 前端热更新）：
```bash
cd web
npm run dev
```

启动后访问 `http://localhost:5173`（初始账号 `admin` / `admin123`；如需修改端口或默认密码，可复制 `server/.env.example` 为 `server/.env` 后调整）。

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

## 使用教程

### 1. 节点与设备检查
1. 登录后默认进入 **「平台总览（集群调度台）」**，可在顶部的 **「宿主—真机拓扑调度带」** 中直接点击任意宿主机或真机节点，联动右侧 **「即时排障面板」** 查看性能快照、Crash 指纹堆栈或一键打开 `scrcpy` 实时画面；右上角支持单图标随时切换 **日间 / 夜间模式**。
2. 进入 **「设备与节点池」**（支持表格 / 节点机架双视图切换），确认宿主机节点为 `ONLINE`、手机为 `IDLE`（若显示 `UNAUTHORIZED`，在手机端确认「允许 USB 调试」）。
3. 支持维护设备标签及查看设备 **「已装应用」** 包名；普通用户可直接在登录页注册，管理员可在 **「权限审批」** 中调整用户分组。

### 2. 实时画面预览（`scrcpy` 投屏）
1. 在 **「设备与节点池」** 或 **「任务详情」** 点击 **「实时画面」**，右侧抽屉自动开启 H.264 串流。
2. 支持切换分辨率（`480p` / `720p` / `1080p`）、帧率（`10 / 15 / 30 fps`）与码率（`1 / 2 / 4 Mbps`），实时查看状态并 **「截取画面」**，关闭抽屉自动释放资源。
3. 点击页面顶部 **「投屏组件」** 可上传新版 `scrcpy-server` 并自动分发给所有 Agent。

### 3. 创建多机压测任务
1. 进入 **「新建多机压测」**，选择引擎：`adb_monkey`（随机事件）或 `fastbot`（智能遍历，支持黑白名单、`max.config` 等；顶部支持上传自定义 Fastbot `.zip` 分发）。
2. 上传 `.apk`（自动解析包名并按 MD5 缓存安装）或直接填写 / 从设备读取目标包名。
3. 从 **「参数模板库」** 载入预设，配置运行时长、事件数或先到先停策略，可对单台设备独立覆写参数并预览命令行，确认后点击 **「立即下发压测任务」**。

### 4. 任务监控与测试报告
1. 在 **「压测任务 → 任务详情」** 可查看每台设备的运行状态、**「实时日志」**、**「性能曲线」** 与生效 **「命令」**。
2. 若出现 `FAILED`，可通过 **「失败原因」** 查看错误摘要与尾部输出，并下载完整运行日志或 `logcat`。
3. 点击 **「查看测试报告」** 查看指纹去重后的 Crash / ANR 详情、现场截图与性能联动标注，支持导出 **HTML / ZIP / JSON**。

### 5. 定时压测与邮件告警
- **定时压测**：在 **「定时压测」** 创建 Cron 调度任务（如 `0 2 * * *`），支持启停与 **「立即触发」**。
- **邮件告警**：在 **「邮件告警」** 配置 SMTP 与收件人，按需开启完成汇总及 Crash / 掉线 / 高温即时告警，并可 **「发送测试邮件」** 验证。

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
├── web/        # Vue 3 + TypeScript + Element Plus 前端（日夜双主题设计系统与离线自托管字体）
├── deploy/     # Nginx 反向代理配置（默认上传上限 200M）
├── tests/      # pytest 测试套件（.venv\Scripts\pytest.exe -q）
├── PRODUCT.md  # 产品场景与离线内网等核心约束定义
└── DESIGN.md   # 轨道调度台双主题 Design Tokens 与动效规范
```

## 常见问题排查

1. **Web 端提示「设备所属宿主机 Agent 不在线」**
   - 确认本地已运行 `python server/run.py --with-local-agent` 或独立启动了 `python agent/run.py`，且 `--token` 与服务端一致。
2. **Fastbot 任务启动失败或找不到依赖**
   - 确认已通过 `python server/run.py --with-local-agent` 启动（本地已内置依赖包），或已在 Web 端「新建多机压测」顶部上传包含 `monkeyq.jar`、`framework.jar`、`fastbot-thirdpart.jar` 及 `libs/<abi>/*.so` 的压缩包。
3. **开启了系统代理导致本地 Agent 无法连接 `127.0.0.1`**
   - Agent 已对回环地址（`127.0.0.1` / `localhost` / `::1`）自动禁用 WebSocket 代理；若连接局域网其它服务器 IP 且本机开启了全局代理，请为该网段配置代理绕过。
4. **`scrcpy` 实时画面自动进入「screencap 降级模式」**
   - 若设备编码器受限或暂不支持 `scrcpy-server`，平台会自动降级为 `adb exec-out screencap -p` 轮询预览以保证画面可见；可通过重启设备或尝试切换为 `480p` / `10 fps` 后重连恢复 H.264 串流。
5. **Docker 部署下上传大体积 APK（> 200MB）返回 `413 Request Entity Too Large`**
   - 修改 [`deploy/nginx.conf`](deploy/nginx.conf) 中的 `client_max_body_size`（例如调整为 `500M`），然后重新执行 `docker compose up -d --build web`。

## 致谢

- [Genymobile/scrcpy](https://github.com/Genymobile/scrcpy)（Apache-2.0）：内置 `scrcpy-server` 用于按需 H.264 实时画面推流
- [bytedance/Fastbot_Android](https://github.com/bytedance/Fastbot_Android)（Fastbot Revised License）：内置 Fastbot_Android 运行依赖用于智能遍历压测
- [FastAPI](https://fastapi.tiangolo.com/) · [Vue 3](https://vuejs.org/) · [Element Plus](https://element-plus.org/) · [Apache ECharts](https://echarts.apache.org/) · [jmuxer](https://github.com/samirkumardas/jmuxer) · [APScheduler](https://apscheduler.readthedocs.io/) · [AutoAnimate](https://auto-animate.formkit.com/) · [NumberFlow](https://number-flow.barvian.me/) · [Fontsource](https://fontsource.org/)
