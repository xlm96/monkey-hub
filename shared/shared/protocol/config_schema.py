import json
import math
import shlex
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, model_validator

from .enums import EngineType, StopMode

DURATION_MAX_EVENTS = 2_000_000_000

PCT_FIELDS = (
    ("pct_touch", "--pct-touch"),
    ("pct_motion", "--pct-motion"),
    ("pct_pinchzoom", "--pct-pinchzoom"),
    ("pct_trackball", "--pct-trackball"),
    ("pct_nav", "--pct-nav"),
    ("pct_majornav", "--pct-majornav"),
    ("pct_syskeys", "--pct-syskeys"),
    ("pct_appswitch", "--pct-appswitch"),
    ("pct_anyevent", "--pct-anyevent"),
)


def _validate_pct_sum(model: Any) -> None:
    total = 0
    for field_name, _ in PCT_FIELDS:
        val = getattr(model, field_name, None)
        if val is not None:
            total += val
    if total > 100:
        raise ValueError(f"事件百分比总和不能超过 100%，当前为 {total}%")


class MonkeyConfig(BaseModel):
    package_name: str = ""
    stop_mode: StopMode = StopMode.DURATION
    duration_sec: int = Field(default=1800, ge=10, le=604800)
    event_count: int = Field(default=50000, ge=1, le=2_000_000_000)
    throttle_ms: int = Field(default=300, ge=0, le=60000)
    randomize_throttle: bool = False
    seed: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)

    pct_touch: Optional[int] = Field(default=40, ge=0, le=100)
    pct_motion: Optional[int] = Field(default=25, ge=0, le=100)
    pct_pinchzoom: Optional[int] = Field(default=5, ge=0, le=100)
    pct_trackball: Optional[int] = Field(default=0, ge=0, le=100)
    pct_nav: Optional[int] = Field(default=5, ge=0, le=100)
    pct_majornav: Optional[int] = Field(default=5, ge=0, le=100)
    pct_syskeys: Optional[int] = Field(default=2, ge=0, le=100)
    pct_appswitch: Optional[int] = Field(default=10, ge=0, le=100)
    pct_anyevent: Optional[int] = Field(default=8, ge=0, le=100)

    ignore_crashes: bool = True
    ignore_timeouts: bool = True
    ignore_security_exceptions: bool = True
    monitor_native_crashes: bool = True
    kill_process_after_error: bool = False

    verbosity: int = Field(default=2, ge=1, le=3)
    extra_args: str = ""
    enable_perf_monitor: bool = True
    perf_interval_sec: int = Field(default=10, ge=5, le=60)
    engine_extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_pct_sum(self) -> "MonkeyConfig":
        _validate_pct_sum(self)
        return self


class DeviceConfigOverride(BaseModel):
    package_name: Optional[str] = None
    stop_mode: Optional[StopMode] = None
    duration_sec: Optional[int] = Field(default=None, ge=10, le=604800)
    event_count: Optional[int] = Field(default=None, ge=1, le=2_000_000_000)
    throttle_ms: Optional[int] = Field(default=None, ge=0, le=60000)
    randomize_throttle: Optional[bool] = None
    seed: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)

    pct_touch: Optional[int] = Field(default=None, ge=0, le=100)
    pct_motion: Optional[int] = Field(default=None, ge=0, le=100)
    pct_pinchzoom: Optional[int] = Field(default=None, ge=0, le=100)
    pct_trackball: Optional[int] = Field(default=None, ge=0, le=100)
    pct_nav: Optional[int] = Field(default=None, ge=0, le=100)
    pct_majornav: Optional[int] = Field(default=None, ge=0, le=100)
    pct_syskeys: Optional[int] = Field(default=None, ge=0, le=100)
    pct_appswitch: Optional[int] = Field(default=None, ge=0, le=100)
    pct_anyevent: Optional[int] = Field(default=None, ge=0, le=100)

    ignore_crashes: Optional[bool] = None
    ignore_timeouts: Optional[bool] = None
    ignore_security_exceptions: Optional[bool] = None
    monitor_native_crashes: Optional[bool] = None
    kill_process_after_error: Optional[bool] = None

    verbosity: Optional[int] = Field(default=None, ge=1, le=3)
    extra_args: Optional[str] = None
    enable_perf_monitor: Optional[bool] = None
    perf_interval_sec: Optional[int] = Field(default=None, ge=5, le=60)
    engine_extra: Optional[dict[str, Any]] = None


def merge_device_config(
    default_cfg: MonkeyConfig,
    override: Optional[dict[str, Any]],
) -> MonkeyConfig:
    if not override:
        return default_cfg.model_copy(deep=True)

    override_model = DeviceConfigOverride.model_validate(override)
    base_data = default_cfg.model_dump()
    override_data = override_model.model_dump(exclude_none=True)

    if "engine_extra" in override_data:
        merged_extra = dict(base_data.get("engine_extra") or {})
        merged_extra.update(override_data.pop("engine_extra") or {})
        base_data["engine_extra"] = merged_extra

    base_data.update(override_data)
    return MonkeyConfig.model_validate(base_data)


def build_monkey_command_args(cfg: MonkeyConfig, seed_used: int) -> list[str]:
    args: list[str] = ["monkey"]

    pkg = cfg.package_name.strip()
    if pkg:
        for p in [item.strip() for item in pkg.split(",") if item.strip()]:
            args.extend(["-p", p])

    args.extend(["-s", str(seed_used)])
    args.extend(["--throttle", str(cfg.throttle_ms)])
    if cfg.randomize_throttle:
        args.append("--randomize-throttle")

    for field_name, flag in PCT_FIELDS:
        val = getattr(cfg, field_name)
        if val is not None:
            args.extend([flag, str(val)])

    if cfg.ignore_crashes:
        args.append("--ignore-crashes")
    if cfg.ignore_timeouts:
        args.append("--ignore-timeouts")
    if cfg.ignore_security_exceptions:
        args.append("--ignore-security-exceptions")
    if cfg.monitor_native_crashes:
        args.append("--monitor-native-crashes")
    if cfg.kill_process_after_error:
        args.append("--kill-process-after-error")

    for _ in range(cfg.verbosity):
        args.append("-v")

    if cfg.extra_args.strip():
        args.extend(shlex.split(cfg.extra_args.strip()))

    count = DURATION_MAX_EVENTS if cfg.stop_mode == StopMode.DURATION else cfg.event_count
    args.append(str(count))
    return args


def format_monkey_command_preview(
    cfg: MonkeyConfig,
    serial: str = "<serial>",
    seed_override: Optional[int] = None,
) -> str:
    seed_val = (
        seed_override
        if seed_override is not None
        else (cfg.seed if cfg.seed is not None else 123456)
    )
    monkey_args = build_monkey_command_args(cfg, seed_val)
    cmd = f"adb -s {serial} shell " + " ".join(monkey_args)
    if cfg.stop_mode == StopMode.DURATION:
        cmd += f"  # 定时 {cfg.duration_sec}s 后安全终止端侧 monkey 进程"
    elif cfg.stop_mode == StopMode.BOTH:
        cmd += f"  # 最多 {cfg.duration_sec}s 或 {cfg.event_count} 事件先到停止"
    return cmd


FASTBOT_CLASSPATH = (
    "/sdcard/fastbot-compat.jar:/sdcard/monkeyq.jar:/sdcard/framework.jar:/sdcard/fastbot-thirdpart.jar"
)


class FastbotOptions(BaseModel):
    agent_mode: Literal["reuseq", "monkeyq"] = "reuseq"
    bugreport: bool = True
    coverage: bool = False
    output_directory: str = ""
    act_whitelist: list[str] = Field(default_factory=list)
    act_blacklist: list[str] = Field(default_factory=list)
    max_config: str = ""
    widget_blacklist: str = ""
    xpath_actions: str = ""

    @model_validator(mode="after")
    def validate_rules(self) -> "FastbotOptions":
        wl = [x.strip() for x in self.act_whitelist if x and x.strip()]
        bl = [x.strip() for x in self.act_blacklist if x and x.strip()]
        self.act_whitelist = wl
        self.act_blacklist = bl
        if wl and bl:
            raise ValueError("Activity 白名单与黑名单不能同时配置")

        if self.widget_blacklist.strip():
            try:
                json.loads(self.widget_blacklist)
            except Exception as exc:
                raise ValueError(f"控件黑名单 (max.widget.black) 必须是合法 JSON: {exc}") from exc

        if self.xpath_actions.strip():
            try:
                json.loads(self.xpath_actions)
            except Exception as exc:
                raise ValueError(f"XPath 动作脚本 (max.xpath.actions) 必须是合法 JSON: {exc}") from exc

        return self


def parse_fastbot_options(cfg: MonkeyConfig) -> FastbotOptions:
    return FastbotOptions.model_validate(cfg.engine_extra or {})


def build_fastbot_command_args(
    cfg: MonkeyConfig, remote_output_dir: Optional[str] = None
) -> list[str]:
    opts = parse_fastbot_options(cfg)
    running_minutes = max(1, math.ceil(cfg.duration_sec / 60))

    args: list[str] = [
        f"CLASSPATH={FASTBOT_CLASSPATH}",
        "exec",
        "app_process",
        "/system/bin",
        "com.android.commands.monkey.Monkey",
    ]

    pkg = cfg.package_name.strip()
    if pkg:
        for p in [item.strip() for item in pkg.split(",") if item.strip()]:
            args.extend(["-p", p])

    args.extend(["--agent", opts.agent_mode])
    args.extend(["--running-minutes", str(running_minutes)])
    args.extend(["--throttle", str(cfg.throttle_ms)])

    if opts.bugreport:
        args.append("--bugreport")
    if opts.coverage:
        args.append("--coverage")

    out_dir = opts.output_directory.strip() or (remote_output_dir or "").strip()
    if out_dir:
        args.extend(["--output-directory", out_dir])

    if opts.act_whitelist:
        args.extend(["--act-whitelist-file", "/sdcard/awl.strings"])
    elif opts.act_blacklist:
        args.extend(["--act-blacklist-file", "/sdcard/abl.strings"])

    for _ in range(cfg.verbosity):
        args.append("-v")

    if cfg.extra_args.strip():
        args.extend(shlex.split(cfg.extra_args.strip()))

    return args


def format_fastbot_command_preview(
    cfg: MonkeyConfig,
    serial: str = "<serial>",
) -> str:
    shell_args = build_fastbot_command_args(cfg)
    cmd = f"adb -s {serial} shell " + " ".join(shell_args)
    cmd += f"  # 定时 {cfg.duration_sec}s 后安全终止端侧 Fastbot 进程"
    return cmd


def format_engine_command_preview(
    engine_type: EngineType,
    cfg: MonkeyConfig,
    serial: str = "<serial>",
    seed_override: Optional[int] = None,
) -> str:
    if engine_type == EngineType.FASTBOT:
        return format_fastbot_command_preview(cfg, serial=serial)
    return format_monkey_command_preview(cfg, serial=serial, seed_override=seed_override)
