<div align="center">

# MonkeyHub

**轻量级分布式 Android 稳定性压测平台**

云端 Web 统一管理 · 多宿主机 USB 真机群控 · `adb_monkey` & `Fastbot_Android` 双引擎 · 按需 `scrcpy` 实时投屏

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

<p>
  <a href="#核心特性">核心特性</a> •
  <a href="#界面预览">界面预览</a> •
  <a href="#架构设计">架构设计</a> •
  <a href="#快速开始">快速开始</a> •
  <a href="#使用教程">使用教程</a> •
  <a href="#环境变量说明">环境变量</a> •
  <a href="#常见问题排查">常见问题</a> •
  <a href="#致谢与第三方声明">致谢</a>
</p>

</div>

---

MonkeyHub 面向测试开发与移动 QA 团队，提供 **云端 Web 统一管理** 与 **多宿主机 USB 真机群控** 能力。插有测试机的办公电脑只需运行轻量级 Agent 主动出站注册，即可在浏览器中统一完成多机稳定性压测、实时画面查看、Crash / ANR 捕获去重、性能曲线监控、Cron 定时回归与 SMTP 邮件告警。

## 核心特性

- **中心 Server + 反向连接 Agent**：插有测试手机的本地电脑（Windows / macOS / Linux）无需公网 IP 或开放入站端口，Agent 主动通过 WebSocket 出站注册上线。
- **双压测引擎**：
  - **`adb_monkey`**：支持三层配置合并（参数模板库 → 任务全局默认配置 → 单台设备独立覆写）、命令行实时预览、按时长精准查杀端侧进程。
  - **`fastbot` (`Fastbot_Android`)**：支持 `reuseq` / `monkeyq` 策略、Activity 黑白名单、控件黑名单、`max.xpath.actions` 与 `max.config`，内置依赖包与 Android 15+ 旋转接口兼容补丁（`fastbot-compat.jar`），也支持 Web 端一键上传分发。
- **按需 `scrcpy` 实时画面预览**：内置官方 `scrcpy-server`（v5.0.1），仅在浏览器打开「实时画面」时才拉起设备端 H.264 串流；支持 WebCodecs 硬件解码、`jmuxer` MSE（非 HTTPS 局域网自动回退）与 `screencap` 降级兜底，多观看者共享同一路流，关闭即释放资源。
- **全链路可观测性**：
  - 实时日志流按需订阅推送；
  - 伴随式 `logcat` 解析 Java Crash / ANR / Native Crash，自动计算指纹去重并关联错误截图；
  - 定时采集 CPU、PSS 内存、Native/Dalvik Heap、电池温度与电量，报告中与 Crash/ANR 时间点联动标注；
  - 任务执行 `FAILED` 时支持查看失败摘要、进程退出尾部输出及下载完整日志。
- **自动化闭环**：支持 APK 上传自动解析包名并由 Agent 按 MD5 缓存自动安装、APScheduler Cron 定时压测调度、SMTP 邮件告警以及 HTML / ZIP / JSON 测试报告导出。

## 界面预览

| 设备与节点池（宿主机在线状态 & 实时画面入口） | 新建多机压测任务（双引擎切换 & 命令实时预览） |
| :---: | :---: |
| ![设备与节点池](docs/images/devices-pool.png) | ![新建多机压测任务](docs/images/task-create.png) |

| 压测任务列表（多维筛选 & 异常统计） | 稳定性压测报告（性能曲线与 Crash 联动标注） |
| :---: | :---: |
| ![压测任务列表](docs/images/task-list.jpg) | ![稳定性压测报告](docs/images/task-report.png) |

| 导出的 HTML 离线测试报告（堆栈指纹去重 · 崩溃现场截图 · Logcat 上下文） |
| :---: |
| ![导出的 HTML 测试报告](docs/images/report-html-export.jpg) |

## 架构设计

```mermaid
flowchart LR
    Browser["Web 控制台<br/>Vue 3 · Element Plus · ECharts<br/>WebCodecs / jmuxer"]

    subgraph Cloud["中心服务端 (本地 / 云服务器 / Docker)"]
        Nginx["Nginx / 反向代理<br/>HTTP + WebSocket"]
        Server["FastAPI Center Server<br/>REST API · WS 网关 · APScheduler · SMTP"]
        Storage[("SQLite + Storage<br/>APK · 引擎包 · 日志 · 截图")]
        Nginx --> Server
        Server --> Storage
    end

    subgraph Host1["宿主机 A (Windows / macOS / Linux)"]
        Agent1["MonkeyHub Agent"]
        Dev1["USB Android 真机 1..N<br/>adb_monkey · Fastbot · scrcpy · logcat"]
        Agent1 <-->|"ADB"| Dev1
    end

    subgraph Host2["宿主机 B (办公电脑 / 机房主机)"]
        Agent2["MonkeyHub Agent"]
        Dev2["USB Android 真机 1..N"]
        Agent2 <-->|"ADB"| Dev2
    end

    Browser <-->|"HTTPS / WSS"| Nginx
    Agent1 -.->|"出站 WS 注册 & 按需推流"| Nginx
    Agent2 -.->|"出站 WS 注册 & 按需推流"| Nginx
```

## 技术栈

| 模块 | 核心技术 |
| --- | --- |
| **中心服务端 (`server/`)** | Python 3.10+ · FastAPI · SQLAlchemy (Async) · SQLite (`aiosqlite`) · APScheduler · PyJWT |
| **Web 前端 (`web/`)** | Vue 3 · TypeScript · Vite · Pinia · Element Plus · ECharts · WebCodecs / `jmuxer` |
| **宿主机节点 (`agent/`)** | Python · `websockets` · `httpx` · ADB · `Fastbot_Android` · `scrcpy-server` |
| **共享协议 (`shared/`)** | Pydantic v2 统一协议与配置校验模型 |
| **部署编排 (`deploy/`)** | Docker · Docker Compose · Nginx |

---

## 快速开始

### 环境前置要求

- **Python**: `3.10+`（推荐 `3.11+`）
- **Node.js**: `18+`（仅本地源码构建前端时需要）
- **Android Platform Tools (`adb`)**: 宿主机需安装 `adb` 并加入系统 `PATH`（或通过 `--adb-path` 指定）
- **被测手机**: 开启「开发者选项 → USB 调试」，通过 USB 连接至宿主机并执行 `adb devices` 确认状态为 `device`

---

### 方式 A：单机本地源码部署（推荐开发 / 局域网快速体验）

#### 1. 克隆项目并创建虚拟环境

```bash
git clone https://github.com/xlm96/monkey-hub.git
cd monkey-hub

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\activate
# Linux / macOS:
# source .venv/bin/activate
```

#### 2. 安装 Python 依赖

```bash
pip install -e ./shared -r ./server/requirements.txt -r ./agent/requirements.txt
```

#### 3. 构建 Web 前端（或启动开发服务器）

- **生产静态托管模式（推荐，单进程直接访问）**：

```bash
cd web
npm install
npm run build
cd ..
```

构建完成后，产物会输出到 `web/dist/`，服务端启动后会自动托管前端页面。

- **前端热更新开发模式（可选）**：

```bash
cd web
npm install
npm run dev
```

开发模式默认监听 `http://localhost:5173`，通过 Vite 代理转发 `/api` 与 `/ws` 到 `127.0.0.1:8000`。

#### 4. 配置环境变量（可选）

如需修改默认密码、Token 或启用初始 SMTP 告警配置，可复制示例文件后修改：

```bash
# Windows:
copy server\.env.example server\.env
# Linux / macOS:
# cp server/.env.example server/.env
```

#### 5. 启动服务端与本地 Agent

```bash
# 一键同时启动中心 Server (:8000) 与本机 USB ADB Agent
python server/run.py --with-local-agent
```

常用启动参数：
- `--host 0.0.0.0`：监听地址（默认 `0.0.0.0`）
- `--port 8000`：服务端口（默认 `8000`）
- `--with-local-agent`：同时拉起一个连接本机的 ADB Agent
- `--agent-name my-pc`：自定义本地 Agent 显示名称（默认 `local-host`）

启动后浏览器访问 `http://127.0.0.1:8000`（开发模式访问 `http://localhost:5173`），默认登录账号：
- **用户名**：`admin`
- **密码**：`admin123`

> [!NOTE]
> 若仅需单独启动中心服务端（不带本地 Agent），执行 `python server/run.py` 即可。

---

### 方式 B：Docker Compose 云端部署 + 多宿主机接入（推荐团队生产使用）

适合将管理平台部署在云服务器 / 内网测试服务器，再由多台插有测试机的办公电脑远程接入。

> [!WARNING]
> 生产或局域网团队部署时，请务必修改默认 JWT 密钥、管理员密码与 Agent 接入 Token，避免未授权访问。

#### 1. 云端启动 Server 与 Web 容器

在仓库根目录创建 `.env` 文件（Linux / macOS / Windows 通用，且重启容器后配置持久生效）：

```env
MONKEYHUB_JWT_SECRET=replace-with-strong-jwt-secret
MONKEYHUB_ADMIN_USERNAME=admin
MONKEYHUB_ADMIN_PASSWORD=replace-with-strong-admin-password
MONKEYHUB_AGENT_TOKEN=replace-with-strong-agent-token
MONKEYHUB_PUBLIC_BASE_URL=http://你的服务器IP或域名:8080
MONKEYHUB_DEFAULT_TIMEZONE=Asia/Shanghai
```

启动服务：

```bash
docker compose up -d --build
```

部署完成后：
- Web 页面默认暴露在 **`8080`** 端口（由 `web` 容器内 Nginx 托管并反代 `/api` 与 `/ws` 到 `server`）。
- 持久化数据（SQLite 数据库、上传 APK、引擎包、日志与截图）存储在 Docker Volume `monkeyhub_storage` 中。
- 如需公网访问，建议在外层配置 Nginx / Caddy HTTPS + WSS 反向代理，并将 `MONKEYHUB_PUBLIC_BASE_URL` 改为 `https://你的域名`。
- Nginx 默认单次上传上限为 `200M`（见 [`deploy/nginx.conf`](deploy/nginx.conf)），如需上传更大的 APK 包体可按需调大 `client_max_body_size`。

> [!TIP]
> 浏览器原生 WebCodecs 硬件解码通常要求 `https://` 或 `http://localhost` / `http://127.0.0.1` 安全上下文；在非 HTTPS 的局域网 IP（如 `http://192.168.x.x:8080`）访问时，平台会自动回退到 `jmuxer` MSE 解码播放。

#### 2. 在插有手机的宿主机接入 Agent

在每台连接了 Android 手机的宿主机（Windows / macOS / Linux）上准备 Python `3.10+` 与 `adb`，拉取代码并安装 Agent 依赖：

```bash
git clone https://github.com/xlm96/monkey-hub.git
cd monkey-hub

python -m venv .venv
# Windows PowerShell: .venv\Scripts\activate
# Linux / macOS:      source .venv/bin/activate

pip install -e ./shared -r ./agent/requirements.txt
```

运行 Agent 接入云端（也可在 Web 端 **「设备与节点池 → 接入远程宿主机 Agent」** 中直接复制命令）：

```bash
python agent/run.py \
  --server "ws://你的服务器IP:8080/ws/agent" \
  --token "replace-with-strong-agent-token" \
  --name "office-win-pc-01"
```

如果外层配置了 HTTPS，将 `--server` 改为 `wss://你的域名/ws/agent`。

常用 Agent 参数：
- `--server`：中心服务端 WebSocket 地址（默认 `ws://127.0.0.1:8000/ws/agent`）
- `--token`：与服务端 `MONKEYHUB_AGENT_TOKEN` 一致的认证密钥
- `--name`：节点展示名称（默认主机名）
- `--adb-path`：显式指定 `adb` 可执行文件路径
- `--work-dir`：本地缓存与任务日志目录（默认 `~/.monkeyhub-agent`）
- `--fastbot-dir`：本地自定义 Fastbot 资源目录

---

## 使用教程

### 1. 检查节点与设备在线状态
1. 登录 Web 控制台后，进入左侧菜单 **「设备与节点池」**。
2. 确认目标宿主机 Agent 状态为 `ONLINE`，其 USB 连接的手机状态为 `IDLE`。
3. 如设备显示 `UNAUTHORIZED`，请在手机屏幕点击「允许 USB 调试」授权。
4. 可在设备行内点击 **「编辑」** 维护设备标签（如 `旗舰机, nightly`），点击 **「已装应用」** 检索手机当前安装的第三方包名。

### 2. 实时画面预览（按需 `scrcpy` 投屏）
1. 在 **「设备与节点池」**（在线设备）或 **「压测任务 → 任务详情」**（压测中的设备）点击 **「实时画面」**。
2. 右侧抽屉会自动拉起设备 `scrcpy-server` 进行 H.264 实时推流，支持：
   - 动态切换分辨率（`480p` / `720p` / `1080p`）、帧率（`10 / 15 / 30 fps`）和码率（`1 / 2 / 4 Mbps`）；
   - 实时查看当前画面分辨率、FPS 与码流速率；
   - 点击 **「截取画面」** 将当前画面导出为 PNG 图片；
   - 关闭抽屉后自动停止推流并清理设备端进程与 `adb forward` 映射。
3. 如需更新官方 `scrcpy-server` 版本，可在 **「设备与节点池」** 顶部点击 **「投屏组件」** 上传新版 `scrcpy-server` 并自动分发给所有远程 Agent。

### 3. 创建并执行多机压测任务
1. 进入 **「新建多机压测」**，填写任务名称并选择执行引擎：
   - **`adb_monkey`（原生 Monkey）**：适合经典随机事件稳定性压测；
   - **`fastbot`（Fastbot_Android 智能遍历）**：适合高页面覆盖率的智能遍历，支持配置遍历策略（`reuseq` / `monkeyq`）、Activity 白名单/黑名单、控件黑名单（JSON）及 `max.xpath.actions` / `max.config`。页面顶部「Fastbot 依赖包」卡片支持上传自定义 Fastbot `.zip` 并自动分发到各 Agent。
2. **指定待测应用**：
   - 可直接上传 `.apk` 安装包（服务端自动解析包名与版本，下发任务时 Agent 按 MD5 缓存自动执行 `adb install -r -g`）；
   - 也可直接输入包名，或从已连接设备快速读取应用包名。
3. **参数配置与单机差异化覆写**：
   - 支持从 **「参数模板库」** 一键载入预设配置；
   - 支持设置按 **运行时长（秒）**、**事件数** 或 **先到先停** 策略；
   - 勾选多台设备后，可为单台设备独立覆写包名、时长、Seed 或节流间隔，并实时预览每台设备实际下发的命令行。
4. 点击 **「立即下发压测任务」** 开始执行。

### 4. 任务监控、失败排查与测试报告
1. 在 **「压测任务 → 任务详情」** 中可实时查看每台设备的运行状态、实际耗时、Seed 与 Crash/ANR 计数：
   - **「实时日志」**：通过 WebSocket 按需实时查看 Monkey / Fastbot 输出与异常摘要；
   - **「性能曲线」**：实时查看 CPU、PSS 内存、Native/Dalvik Heap、温度与电量趋势；
   - **「命令」**：查看该设备实际生效的压测命令；
   - **「失败原因」**：当设备或任务状态为 `FAILED` 时，可点击顶部告警条的 **「查看全部失败原因」** 或单机行的 **「失败原因」** 查看错误摘要与进程退出尾部日志，并直接下载完整运行日志或 logcat。
2. 点击 **「查看测试报告」** 可按问题指纹查看去重后的 Crash / ANR 列表、堆栈详情、异常截图以及与性能曲线联动的 Crash 发生时间标记，并支持导出 **HTML / ZIP / JSON** 报告。

### 5. 定时压测与邮件告警
- **定时压测**：在 **「定时压测」** 页面创建 Cron 任务（例如每天凌晨 `0 2 * * *` 自动执行回归），支持启用/暂停以及点击 **「立即触发」** 验证效果。
- **邮件告警**：在 **「邮件告警」** 页面配置 SMTP 服务器（主机、端口、SSL/STARTTLS、发件人账号与授权码）与默认收件人，可勾选「任务完成汇总」及「首次 Crash / 设备掉线 / 温度过高即时告警」，并支持 **「发送测试邮件」** 验证连通性。

---

## 目录结构

```text
monkey-hub/
├── server/               # FastAPI 中心服务端（REST API、WebSocket 网关、调度与告警）
│   ├── app/
│   ├── .env.example      # 服务端环境变量示例
│   ├── Dockerfile
│   ├── requirements.txt
│   └── run.py            # 服务端启动入口（支持 --with-local-agent）
├── agent/                # 宿主机 ADB Agent（设备监听、引擎执行、scrcpy 推流、性能采集）
│   ├── app/
│   ├── assets/
│   │   ├── fastbot/      # 内置 Fastbot_Android 依赖与 Android 15+ 兼容垫片
│   │   └── scrcpy/       # 内置官方 scrcpy-server
│   ├── requirements.txt
│   └── run.py            # Agent 启动入口
├── shared/               # Server 与 Agent 共享的 Pydantic 协议与配置模型
├── web/                  # Vue 3 + Vite + TypeScript + Element Plus + ECharts 前端
├── deploy/               # Nginx 生产反向代理配置
├── docs/images/          # README 界面预览截图
├── tests/                # pytest 单元与端到端集成测试
└── docker-compose.yml    # Docker Compose 一键部署编排
```

## 环境变量说明

可在 `server/.env`（本地源码部署）或根目录 `.env` / 容器环境变量（Docker Compose 部署）中配置以下参数，均以 `MONKEYHUB_` 为前缀：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `MONKEYHUB_DATABASE_URL` | `sqlite+aiosqlite:///./storage/monkeyhub.db` | 数据库连接串 |
| `MONKEYHUB_STORAGE_DIR` | `./storage`（Docker 中为 `/app/server/storage`） | 上传文件、引擎包与报告存储目录 |
| `MONKEYHUB_JWT_SECRET` | `change-me-in-production-monkeyhub-secret-key` | 登录 JWT 签名密钥（**生产必改**） |
| `MONKEYHUB_JWT_EXPIRE_MINUTES` | `1440` | 登录 JWT 有效期（分钟，默认 24 小时） |
| `MONKEYHUB_ADMIN_USERNAME` | `admin` | 管理员用户名 |
| `MONKEYHUB_ADMIN_PASSWORD` | `admin123` | 管理员密码（**生产必改**） |
| `MONKEYHUB_AGENT_TOKEN` | `monkeyhub-agent-token-change-me` | Agent 接入与文件下载认证 Token（**生产必改**） |
| `MONKEYHUB_PUBLIC_BASE_URL` | `http://localhost:8000`（Docker 默认 `http://localhost:8080`） | 邮件告警等场景拼接报告跳转链接的基础地址 |
| `MONKEYHUB_DEFAULT_TIMEZONE` | `Asia/Shanghai` | Cron 定时任务默认时区 |
| `MONKEYHUB_SMTP_*` | 空 | 可选初始 SMTP 邮件服务器配置（也可登录 Web 后在页面配置，详见 `server/.env.example`） |

> [!NOTE]
> 使用 `python server/run.py` 启动时，监听地址与端口通过命令行参数 `--host` 和 `--port` 指定（默认 `0.0.0.0:8000`）。

---

## 自动化测试

项目包含覆盖配置校验、Fastbot 引擎、性能采集、APK 解析、定时调度、邮件告警、报告导出与 `scrcpy` 实时投屏中继的完整测试套件：

```bash
# Windows:
.venv\Scripts\pytest.exe -v tests/

# Linux / macOS:
# pytest -v tests/
```

---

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

---

## 致谢与第三方声明

MonkeyHub 离不开以下优秀开源项目与社区组件的支持：

- **[Genymobile/scrcpy](https://github.com/Genymobile/scrcpy)**（Apache-2.0 License）：本项目在 `agent/assets/scrcpy/` 中内置官方 `scrcpy-server`（v5.0.1）用于按需 H.264 实时画面推流。
- **[bytedance/Fastbot_Android](https://github.com/bytedance/Fastbot_Android)**（Fastbot Revised License）：本项目在 `agent/assets/fastbot/` 中集成 Fastbot_Android 运行依赖用于智能遍历压测；相关组件的版权与使用条款归字节跳动及上游仓库所有。
- **[FastAPI](https://fastapi.tiangolo.com/)** · **[Vue 3](https://vuejs.org/)** · **[Element Plus](https://element-plus.org/)** · **[Apache ECharts](https://echarts.apache.org/)** · **[jmuxer](https://github.com/samirkumardas/jmuxer)** · **[APScheduler](https://apscheduler.readthedocs.io/)**

## 参与贡献

欢迎通过 [Issues](https://github.com/xlm96/monkey-hub/issues) 反馈 Bug 或提出功能建议，也欢迎直接提交 Pull Request 一起完善 MonkeyHub！
