export type StopMode = "duration" | "events" | "both";
export type EngineType = "adb_monkey" | "maxim" | "fastbot";

export interface FastbotOptions {
  agent_mode: "reuseq" | "monkeyq";
  bugreport: boolean;
  coverage: boolean;
  output_directory: string;
  act_whitelist: string[];
  act_blacklist: string[];
  max_config: string;
  widget_blacklist: string;
  xpath_actions: string;
}

export function createDefaultFastbotExtra(): FastbotOptions {
  return {
    agent_mode: "reuseq",
    bugreport: true,
    coverage: false,
    output_directory: "",
    act_whitelist: [],
    act_blacklist: [],
    max_config: "",
    widget_blacklist: "",
    xpath_actions: "",
  };
}

export interface MonkeyConfig {
  package_name: string;
  stop_mode: StopMode;
  duration_sec: number;
  event_count: number;
  throttle_ms: number;
  randomize_throttle: boolean;
  seed: number | null;
  pct_touch: number;
  pct_motion: number;
  pct_pinchzoom: number;
  pct_trackball: number;
  pct_nav: number;
  pct_majornav: number;
  pct_syskeys: number;
  pct_appswitch: number;
  pct_anyevent: number;
  ignore_crashes: boolean;
  ignore_timeouts: boolean;
  ignore_security_exceptions: boolean;
  monitor_native_crashes: boolean;
  kill_process_after_error: boolean;
  verbosity: number;
  extra_args: string;
  enable_perf_monitor: boolean;
  perf_interval_sec: number;
  engine_extra?: Partial<FastbotOptions> & Record<string, any>;
}

export function createDefaultMonkeyConfig(): MonkeyConfig {
  return {
    package_name: "",
    stop_mode: "duration",
    duration_sec: 1800,
    event_count: 50000,
    throttle_ms: 300,
    randomize_throttle: false,
    seed: null,
    pct_touch: 40,
    pct_motion: 25,
    pct_pinchzoom: 5,
    pct_trackball: 0,
    pct_nav: 5,
    pct_majornav: 5,
    pct_syskeys: 2,
    pct_appswitch: 10,
    pct_anyevent: 8,
    ignore_crashes: true,
    ignore_timeouts: true,
    ignore_security_exceptions: true,
    monitor_native_crashes: true,
    kill_process_after_error: false,
    verbosity: 2,
    extra_args: "",
    enable_perf_monitor: true,
    perf_interval_sec: 10,
    engine_extra: createDefaultFastbotExtra(),
  };
}

export function calcPctSum(cfg: Partial<MonkeyConfig>): number {
  return (
    (cfg.pct_touch ?? 0) +
    (cfg.pct_motion ?? 0) +
    (cfg.pct_pinchzoom ?? 0) +
    (cfg.pct_trackball ?? 0) +
    (cfg.pct_nav ?? 0) +
    (cfg.pct_majornav ?? 0) +
    (cfg.pct_syskeys ?? 0) +
    (cfg.pct_appswitch ?? 0) +
    (cfg.pct_anyevent ?? 0)
  );
}

export function buildPreviewCommand(cfg: MonkeyConfig, serial = "<serial>"): string {
  const parts: string[] = ["adb", "-s", serial, "shell", "monkey"];
  const pkg = (cfg.package_name || "").trim();
  if (pkg) {
    for (const p of pkg.split(",").map((s) => s.trim()).filter(Boolean)) {
      parts.push("-p", p);
    }
  }
  const seedVal = cfg.seed !== null && cfg.seed !== undefined ? cfg.seed : "<auto>";
  parts.push("-s", String(seedVal));
  parts.push("--throttle", String(cfg.throttle_ms));
  if (cfg.randomize_throttle) parts.push("--randomize-throttle");

  const pctMap: [keyof MonkeyConfig, string][] = [
    ["pct_touch", "--pct-touch"],
    ["pct_motion", "--pct-motion"],
    ["pct_pinchzoom", "--pct-pinchzoom"],
    ["pct_trackball", "--pct-trackball"],
    ["pct_nav", "--pct-nav"],
    ["pct_majornav", "--pct-majornav"],
    ["pct_syskeys", "--pct-syskeys"],
    ["pct_appswitch", "--pct-appswitch"],
    ["pct_anyevent", "--pct-anyevent"],
  ];
  for (const [k, flag] of pctMap) {
    const val = cfg[k];
    if (typeof val === "number") {
      parts.push(flag, String(val));
    }
  }

  if (cfg.ignore_crashes) parts.push("--ignore-crashes");
  if (cfg.ignore_timeouts) parts.push("--ignore-timeouts");
  if (cfg.ignore_security_exceptions) parts.push("--ignore-security-exceptions");
  if (cfg.monitor_native_crashes) parts.push("--monitor-native-crashes");
  if (cfg.kill_process_after_error) parts.push("--kill-process-after-error");

  for (let i = 0; i < (cfg.verbosity || 2); i++) {
    parts.push("-v");
  }
  if (cfg.extra_args?.trim()) {
    parts.push(cfg.extra_args.trim());
  }
  const count = cfg.stop_mode === "duration" ? 2000000000 : cfg.event_count;
  parts.push(String(count));

  let cmd = parts.join(" ");
  if (cfg.stop_mode === "duration") {
    cmd += `  # ${cfg.duration_sec}s 后安全终止`;
  } else if (cfg.stop_mode === "both") {
    cmd += `  # ${cfg.duration_sec}s 或 ${cfg.event_count} 事件先到即停`;
  }
  return cmd;
}

export function buildFastbotPreviewCommand(cfg: MonkeyConfig, serial = "<serial>"): string {
  const extra = { ...createDefaultFastbotExtra(), ...(cfg.engine_extra || {}) };
  const runningMinutes = Math.max(1, Math.ceil((cfg.duration_sec || 60) / 60));
  const parts: string[] = [
    "adb",
    "-s",
    serial,
    "shell",
    "CLASSPATH=/sdcard/fastbot-compat.jar:/sdcard/monkeyq.jar:/sdcard/framework.jar:/sdcard/fastbot-thirdpart.jar",
    "exec",
    "app_process",
    "/system/bin",
    "com.android.commands.monkey.Monkey",
  ];
  const pkg = (cfg.package_name || "").trim();
  if (pkg) {
    for (const p of pkg.split(",").map((s) => s.trim()).filter(Boolean)) {
      parts.push("-p", p);
    }
  } else {
    parts.push("-p", "<必填包名>");
  }
  parts.push("--agent", extra.agent_mode || "reuseq");
  parts.push("--running-minutes", String(runningMinutes));
  parts.push("--throttle", String(cfg.throttle_ms));
  if (extra.bugreport) parts.push("--bugreport");
  if (extra.coverage) parts.push("--coverage");
  if (extra.output_directory?.trim()) {
    parts.push("--output-directory", extra.output_directory.trim());
  }
  if ((extra.act_whitelist || []).length > 0) {
    parts.push("--act-whitelist-file", "/sdcard/awl.strings");
  } else if ((extra.act_blacklist || []).length > 0) {
    parts.push("--act-blacklist-file", "/sdcard/abl.strings");
  }
  for (let i = 0; i < (cfg.verbosity || 2); i++) {
    parts.push("-v");
  }
  if (cfg.extra_args?.trim()) {
    parts.push(cfg.extra_args.trim());
  }
  return `${parts.join(" ")}  # 定时 ${cfg.duration_sec}s 后安全终止 Fastbot`;
}

export function buildEnginePreviewCommand(
  engineType: EngineType | string,
  cfg: MonkeyConfig,
  serial = "<serial>"
): string {
  if (engineType === "fastbot") {
    return buildFastbotPreviewCommand(cfg, serial);
  }
  return buildPreviewCommand(cfg, serial);
}

export function formatDuration(sec?: number | null): string {
  if (sec === null || sec === undefined) return "-";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

export function statusTagType(status: string): "success" | "warning" | "danger" | "info" | "primary" {
  switch (status) {
    case "ONLINE":
    case "IDLE":
    case "COMPLETED":
      return "success";
    case "RUNNING":
    case "BUSY":
    case "DISPATCHING":
    case "PREPARING":
      return "primary";
    case "STOPPING":
    case "STOPPED":
    case "UNAUTHORIZED":
    case "PARTIAL_FAILED":
      return "warning";
    case "FAILED":
      return "danger";
    default:
      return "info";
  }
}
