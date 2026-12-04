---
world: transit-dispatch-console
mode: operate
seed: seed:7c5303882b442fb1
themes: [light, dark]
default_theme: light
---

# MonkeyHub Design System (`DESIGN.md`)

## 1. Visual World & Direction

**Direction:** Precision Transit Dispatch Console (轨道调度控制台) — derived via Impeccable `operate` mode (`seed:7c5303882b442fb1`), built specifically for mobile QA and SDET engineers operating distributed multi-host Android device farms across both daytime live triage and overnight regression review.

- **Core aesthetic thesis:** Replace generic Slate-900 / Element Plus white-card boilerplate with a committed petrol-teal shell, warm bone ground (Day Shift) and petrol-obsidian ground (Night Shift), razor-sharp `1px` hairline structural rules, stamped lifecycle state marks, and zero decorative shadows or colored glows.
- **Signature Move:** **Host-to-Device Transit Dispatch Line (宿主—真机拓扑调度带)** — a live horizontal line diagram at the top of the Console Overview (`DashboardView`) where each connected Host Agent (`office-pc-01`, `lab-mac-02`, …) anchors a hairline rail carrying its physical USB Android device nodes (`BUSY`, `IDLE`, `CRASH`, `OFFLINE`). Clicking any device node synchronously highlights the matching task row and opens/updates the continuous right-hand **Live Triage Inspector** (CPU/PSS/battery snapshot, Crash/ANR stack preview, and direct launchers for `scrcpy` live screen, real-time logs, and report).
- **Hard anti-patterns (Refuse):**
  - No 4-equal-sized KPI white boxes with decorative icons, fake sparklines, or progress bars.
  - No purple/blue AI gradients, glassmorphism blur decoration, or colored glow shadows (`box-shadow` with chroma on dark surfaces).
  - No one-sided colored accent bars (`border-left` / `::before` vertical stripe) on rounded cards or nav items.
  - No kickers/eyebrows above section headings.
  - No external font CDN fetches (100% LAN / offline self-hosted).

## 2. Dual-Theme Color Tokens

Persist user choice in `localStorage` (`monkeyhub-theme`: `"light"` | `"dark"`), defaulting to `"light"` on first visit (or respecting system preference if explicitly enabled), applied via `document.documentElement.dataset.theme`.

### Theme Toggle Control
- **Placement:** Far top-right of the global top bar (`MainLayout.vue`), separated from primary actions / user info by a `1px` vertical hairline divider (`height: 16px`).
- **Anatomy:** Compact `28×28px` single-icon square button (`border-radius: 4px`, `1px solid var(--rule-strong)`). Shows Sun icon in dark mode (`title="切换至日间模式"`) and Moon icon in light mode (`title="切换至夜间模式"`). No two-word segmented pill.

### Day Shift (`[data-theme="light"]`)

| Token | Value | Role |
| --- | --- | --- |
| `--shell` | `#0E2A35` | Committed petrol-teal navigation rail |
| `--shell-deep` | `#091E26` | Rail footer & deep rail border |
| `--shell-active-bg` | `#184252` | Active nav item fill (with `1px rgba(255,255,255,0.16)` border) |
| `--shell-text` / `--shell-muted` | `#D0E1E6` / `#93B3BE` | Rail foreground & metadata |
| `--ground` | `#F4F2EC` | Warm bone workspace canvas |
| `--surface` | `#FFFFFF` | Primary working surface (tables, inspector, forms) |
| `--surface-tint` | `#FAF8F4` | Dispatch band, pane headers, kv tiles |
| `--rule` / `--rule-strong` | `#DCD7CA` / `#BDB6A5` | 1px structural dividers & control borders |
| `--ink` / `--ink-2` / `--ink-3` | `#141A1D` / `#3A454B` / `#525C60` | Text hierarchy (all ≥ 4.5:1 WCAG AA) |
| `--btn-primary-bg` / `--btn-primary-fg` | `#0E2A35` / `#FFFFFF` | Primary CTA button |
| `--ok` / `--ok-soft` / `--ok-rule` | `#076642` / `#E6F5EE` / `#9ED6BE` | Online / Idle / Completed |
| `--dispatch` / `--dispatch-soft` / `--dispatch-rule` | `#16518A` / `#E8F1FA` / `#A4C4E6` | Running / Fastbot / Selected |
| `--warn` / `--warn-soft` / `--warn-rule` | `#8F5200` / `#FDF3E1` / `#E6C68A` | ANR / Preparing / Thermal warning |
| `--crit` / `--crit-soft` / `--crit-rule` | `#B42520` / `#FCECEB` / `#EBA9A6` | Java/Native Crash / Failed |
| `--offline` / `--offline-soft` | `#504E48` / `#ECEAE3` | Offline device (desaturated) |
| `--trace-bg` / `--trace-fg` | `#131C20` / `#DCE8EB` | Embedded stack trace & command preview surface |

### Night Shift (`[data-theme="dark"]`)

| Token | Value | Role |
| --- | --- | --- |
| `--shell` | `#08151B` | Deep petrol-slate navigation rail |
| `--shell-deep` | `#050F14` | Rail footer & deep rail border |
| `--shell-active-bg` | `#153542` | Active nav item fill |
| `--shell-text` / `--shell-muted` | `#BED2D8` / `#8AA5AE` | Rail foreground & metadata |
| `--ground` | `#0C1418` | Petrol-obsidian workspace canvas (never `#000000`) |
| `--surface` | `#111C21` | Primary working surface |
| `--surface-tint` | `#152329` | Dispatch band, pane headers, kv tiles |
| `--rule` / `--rule-strong` | `#243740` / `#354E59` | 1px structural dividers & control borders |
| `--ink` / `--ink-2` / `--ink-3` | `#ECEAE2` / `#C4D3D8` / `#96ADB5` | Warm bone-white hierarchy (all ≥ 4.5:1 WCAG AA) |
| `--btn-primary-bg` / `--btn-primary-fg` | `#ECEAE2` / `#09181F` | Tactile bone-white primary keycap CTA |
| `--ok` / `--ok-soft` / `--ok-rule` | `#6EE7B7` / `#0D2B22` / `#1E5C47` | Online / Idle / Completed |
| `--dispatch` / `--dispatch-soft` / `--dispatch-rule` | `#84C8FB` / `#10273B` / `#25557D` | Running / Fastbot / Selected |
| `--warn` / `--warn-soft` / `--warn-rule` | `#F6C86E` / `#2E210B` / `#6B4B16` | ANR / Preparing / Thermal warning |
| `--crit` / `--crit-soft` / `--crit-rule` | `#FFA19B` / `#361717` / `#7E302D` | Java/Native Crash / Failed |
| `--offline` / `--offline-soft` | `#A7B3B6` / `#192429` | Offline device |
| `--trace-bg` / `--trace-fg` | `#091114` / `#DCE8EB` | Embedded stack trace & command preview surface |

## 3. Typography & Self-Hosted Offline Assets

- **Zero external CDNs:** Never load Google Fonts or external icon CDNs at runtime. Either bundle open-source WOFF2 fonts locally in `web/src/assets/fonts/` (e.g., via `@fontsource-variable/inter` or `@fontsource/ibm-plex-sans` + `@fontsource/jetbrains-mono` npm packages compiled into Vite `dist/`) or fall back cleanly to system CJK sans (`"PingFang SC"`, `"Microsoft YaHei"`, `sans-serif`).
- **Tabular numerals everywhere data lives:** Apply `font-variant-numeric: tabular-nums` to all KPI counters, durations, CPU/PSS metrics, temperatures, timestamps, seed IDs, and serials so live updates never jitter.
- **Monospace discipline:** Use monospace strictly for code, ADB commands, package names, serials, seeds, stack traces, and status stamp readouts — never as decorative body copy.
- **Browser surface polish:** Theme `::selection`, custom scrollbars, `:focus-visible` rings, and caret colors from the palette tokens.

## 4. Layout, Geometry & Component Discipline

- **Sharp, restrained geometry:** Primary corners `4px`–`6px`; buttons & stamped badges `3px`–`4px`; zero `14px+` puffy SaaS bubbles; zero nested cards.
- **Unboxed telemetry strip:** Replace 4 separate KPI cards on `DashboardView` with a single full-width hairline-divided 4-column strip (`1px solid var(--rule)` internal dividers), including a real sampling-window anomaly onset strip under Crash/ANR count.
- **Stamped status marks:** Uniform `.mh-stamp` component (`border: 1px solid`, `border-radius: 3px`, uppercase bold `10.5px–11px`, `letter-spacing: 0.03em`) replacing default Element Plus rounded `el-tag` chrome across every view.
- **Element Plus & ECharts integration:**
  - Override Element Plus `--el-*` CSS variables inside `[data-theme="light"]` and `[data-theme="dark"]` (and sync `html.dark` class if needed by Element Plus dark theme) so all modals, forms, selects, tables, and drawers seamlessly inherit the Dispatch Console tokens.
  - Update `PerfChartsPanel.vue` so ECharts watches the active theme store and updates axis lines, split lines, tooltips, background, and series colors (`--dispatch`, `--ok`, `--warn`, `--crit`) immediately when switching Day ↔ Night.

## 5. Motion Thesis

- **Focal Moment:** Selecting a Host/Device node on the **Host-to-Device Transit Dispatch Line** smoothly cross-highlights the linked task row and transitions the right-hand **Live Triage Inspector** (`150ms–240ms cubic-bezier(0.16, 1, 0.3, 1)`), giving QA engineers continuous spatial cause-and-effect from fleet topology to crash stack / `scrcpy` preview.
- **Supporting purposeful motion:**
  - Route transition (`<router-view>`): subtle `opacity + translateY(4px)` (`160ms ease-out`, exit faster `110ms`) — never blocks rapid navigation.
  - Live numeric updates: smooth tabular number transitions (e.g., `@number-flow/vue` or lightweight CSS/WAAPI numeric transitions) on telemetry counters.
  - List / device pool updates: `@formkit/auto-animate` for device online/offline insertions, filter changes, and tag additions.
  - Active signal pulse: gentle opacity-only breathing pulse (`1.8s ease-in-out`) strictly on live `RUNNING` / `BUSY` / active WS stream dots — stops when offscreen/reduced-motion.
  - Theme switch: smooth `200ms` surface/border/text crossfade + subtle `24deg` tactile rotation on the single-icon toggle press.
  - Hover rule: never shift the hovered container under the pointer; keep hover feedback to crisp border/tint shifts or inner-child micro-motion.
- **Performance & Accessibility:** Zero expensive `backdrop-filter` blur over live `scrcpy` canvas/video or logcat containers. Mandatory `@media (prefers-reduced-motion: reduce)` fallback that disables spatial motion and pulsing loops while preserving state and color feedback.

## 6. Surface Coverage Plan (`web/src/`)

1. **Global Theme & Tokens (`web/src/styles/`, `web/src/stores/theme.ts`):** Dual-theme CSS tokens, Element Plus token overrides, self-hosted fonts, browser surface styling, motion utilities.
2. **App Shell (`MainLayout.vue`):** Committed petrol rail with custom geometric SVG MonkeyHub mark, grouped navigation with live counts/anomaly badge, collapsible rail support, topbar with clean title/breadcrumbs + compact `28×28` single-icon Day/Night toggle + user badge.
3. **Login (`LoginView.vue`):** Replace centered white-card AI template with an editorial/engineering split-pane login screen (left petrol-teal brand & live architecture topology schematic, right bone/obsidian clean auth form with instant tab transition and theme toggle).
4. **Console Overview (`DashboardView.vue`):** Unboxed 4-column telemetry strip + interactive **Host-to-Device Transit Dispatch Line** (powered by real `/agents` + `/devices` + `/dashboard/summary` data) + split recent tasks & inline **Live Triage Inspector** (direct triggers to `ScreenPreviewDrawer`, live log, failure dialog, and report).
5. **Device Pool & Live Screen (`DevicesView.vue`, `ScreenPreviewDrawer.vue`):** Upgraded fleet table + optional compact node-rack view, clear offline grayscale treatment, refined `scrcpy` streaming drawer with clean device frame and live telemetry status bar.
6. **Tasks, Monitor & Reports (`TasksView.vue`, `TaskCreateView.vue`, `TaskDetailView.vue`, `ReportDetailView.vue`, `PerfChartsPanel.vue`, `FailureReasonDialog.vue`):** Consistent 1px hairline panels, stamped statuses, theme-reactive ECharts, terminal-grade live log viewer.
7. **Automation & Admin (`TemplatesView.vue`, `SchedulesView.vue`, `AlertsView.vue`, `PermissionApprovalView.vue`, `FastbotBundleCard.vue`, `MonkeyConfigForm.vue`, `ScrcpyBundleDialog.vue`):** Unified tokens, spacing, stamped badges, and zero regressions on all existing APIs and workflows.
