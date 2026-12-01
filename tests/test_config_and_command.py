import pytest
from pydantic import ValidationError

from shared.protocol.config_schema import (
    DURATION_MAX_EVENTS,
    MonkeyConfig,
    build_monkey_command_args,
    format_monkey_command_preview,
    merge_device_config,
)
from shared.protocol.enums import StopMode


def test_default_config_and_pct_validation():
    cfg = MonkeyConfig(package_name="com.demo.app")
    assert cfg.stop_mode == StopMode.DURATION
    assert cfg.duration_sec == 1800

    with pytest.raises(ValidationError):
        MonkeyConfig(pct_touch=80, pct_motion=30)


def test_merge_device_override_preserves_other_fields():
    default_cfg = MonkeyConfig(
        package_name="com.demo.app",
        stop_mode=StopMode.DURATION,
        duration_sec=600,
        throttle_ms=300,
        pct_touch=50,
        pct_motion=20,
        pct_pinchzoom=5,
        pct_trackball=0,
        pct_nav=5,
        pct_majornav=5,
        pct_syskeys=2,
        pct_appswitch=10,
        pct_anyevent=3,
    )
    override = {
        "duration_sec": 1200,
        "throttle_ms": 100,
        "seed": 42,
    }
    merged = merge_device_config(default_cfg, override)
    assert merged.package_name == "com.demo.app"
    assert merged.duration_sec == 1200
    assert merged.throttle_ms == 100
    assert merged.seed == 42
    assert merged.pct_touch == 50


def test_build_monkey_command_duration_vs_events():
    dur_cfg = MonkeyConfig(
        package_name="com.demo.app",
        stop_mode=StopMode.DURATION,
        duration_sec=900,
        throttle_ms=250,
    )
    args_dur = build_monkey_command_args(dur_cfg, seed_used=12345)
    assert args_dur[0] == "monkey"
    assert "-p" in args_dur and "com.demo.app" in args_dur
    assert "-s" in args_dur and "12345" in args_dur
    assert "--throttle" in args_dur and "250" in args_dur
    assert args_dur[-1] == str(DURATION_MAX_EVENTS)

    evt_cfg = MonkeyConfig(
        package_name="com.demo.app",
        stop_mode=StopMode.EVENTS,
        event_count=20000,
        throttle_ms=150,
        randomize_throttle=True,
    )
    args_evt = build_monkey_command_args(evt_cfg, seed_used=999)
    assert "--randomize-throttle" in args_evt
    assert args_evt[-1] == "20000"

    preview = format_monkey_command_preview(dur_cfg, serial="emulator-5554", seed_override=777)
    assert "adb -s emulator-5554 shell monkey" in preview
    assert "-s 777" in preview
