# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Mobile QA engineers and test-development (SDET) engineers managing distributed Android physical device farms for stability stress testing. They operate the console across two core routines:

- **Daytime live operations:** Checking host agent and USB device availability, launching on-demand `scrcpy` live screen streams, tailing real-time logs, and diagnosing single-device failures or crashes.
- **Overnight regression & morning review:** Dispatching multi-device batch stress runs and Cron schedules, then reviewing fingerprint-deduplicated Crash/ANR reports, performance curves (CPU, PSS, Heap, battery temperature/level), and exporting offline HTML/ZIP/JSON reports the next day.

## Product Purpose

MonkeyHub unifies multi-host Android stability testing into a single browser console so QA teams can connect physical phones without public IPs, run parameterized `adb_monkey` or `Fastbot_Android` stress campaigns across hosts, observe live screens and logs on demand, automatically capture and deduplicate crashes/ANRs, and generate shareable test reports.

Success means an engineer can see fleet health within seconds, launch or interrupt a multi-device run without misconfiguration, jump straight from a failing device to its live screen, log tail, or deduplicated crash stack, and trust every status indicator in real time.

## Positioning

Unlike device clouds requiring permanent daemon setup, VPNs, or open host ports, MonkeyHub uses reverse-connected outbound host Agents (including one-click `monkeyhub://` browser protocol launch that disconnects when closed), dual stress engines (`adb_monkey` three-layer config hierarchy + `Fastbot_Android` with Android 15+ compatibility patches), and strictly on-demand single-stream shared `scrcpy` H.264 mirroring (WebCodecs / jmuxer MSE / screencap auto-fallback) that releases resources the moment a drawer closes.

## Operating Context

- **Architecture:** Vue 3.5 + TypeScript + Vite 6 SPA communicating over HTTP and WebSocket with a FastAPI center server (`server/`) and outbound Python ADB agents (`agent/`) on Windows/macOS/Linux workstations connected to USB Android devices.
- **Core surfaces:** Login/Registration, Platform Overview (`DashboardView`), Host Agents & USB Device Pool (`DevicesView`), Multi-Device Task Creation (`TaskCreateView`), Task List (`TasksView`), Live Task Monitor (`TaskDetailView` with live log stream, perf drawer, and `scrcpy` drawer), Stability Report (`ReportDetailView` with Crash/ANR fingerprint table and linked ECharts telemetry), Parameter Templates (`TemplatesView`), Cron Schedules (`SchedulesView`), SMTP Alerts (`AlertsView`), and Admin Permission Approval (`PermissionApprovalView`).
- **Deployment environment:** Docker Compose + Nginx or local Python + Vite runtime, commonly deployed in **LAN / offline intranet environments**.

## Capabilities and Constraints

- **Offline / intranet first:** All fonts, icons, and static assets must be self-hosted locally in the bundle; zero dependency on external CDNs (such as Google Fonts CDN) at runtime.
- **UI architecture freedom:** The frontend is NOT locked into Element Plus defaults; layout architecture, custom components, or component library replacements are permitted as long as all existing FastAPI HTTP/WS contracts, routes, and core QA workflows remain intact.
- **Real-time & heavy telemetry constraints:** Live `scrcpy` H.264 decoding, WebSocket log streaming, and multi-series ECharts performance curves run in the browser; UI motion and effects must stay lightweight and never starve video decoding or log scrolling.
- **Language:** Simplified Chinese (`zh-CN`) interface with technical English identifiers (`ONLINE`, `IDLE`, `BUSY`, `RUNNING`, `FAILED`, `adb_monkey`, `fastbot`, Android package names, device serials, stack traces).

## Brand Commitments

- Product name: **MonkeyHub** (Android 分布式稳定性压测平台).
- Preserve accurate technical terminology (`adb_monkey`, `Fastbot_Android`, `scrcpy`, `PSS`, `ANR`, `Java Crash`, `Native Crash`, `Agent`, `Serial`, `Seed`).

## Evidence on Hand

- Live Vue 3 codebase under `web/src/` (11 views, 6 components) and FastAPI backend under `server/`.
- Existing product screenshots in `docs/images/` (`devices-pool.png`, `task-create.png`, `task-list.jpg`, `task-report.png`, `report-html-export.jpg`).
- No external marketing testimonials, pricing, or commercial claims exist; do not invent them.

## Product Principles

1. **Operational truth before decoration:** Fleet state (host heartbeats, device occupancy, active runs, crash counts) must be scannable at a glance and never obscured by ornament.
2. **Fluid handoff between live triage and post-mortem:** Moving from an anomaly alert or failing run to live screen, logcat, performance curve, or crash fingerprint should feel continuous and immediate.
3. **Self-contained intranet reliability:** Everything needed to render typography, icons, and motion ships inside the build with zero external network assumptions.
4. **Precision over generic admin templates:** Every control, table, and status badge should earn its place for mobile stability engineers rather than inheriting default boilerplate chrome.
