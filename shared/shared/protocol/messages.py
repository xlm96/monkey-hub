from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from .enums import EngineType, IssueType, RunStatus


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WsEnvelope(BaseModel):
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    ts: datetime = Field(default_factory=utc_now)


class DeviceInfo(BaseModel):
    serial: str
    brand: str = ""
    model: str = ""
    android_version: str = ""
    api_level: Optional[int] = None
    resolution: str = ""
    adb_state: str = "device"  # device | unauthorized | offline


class AgentRegisterPayload(BaseModel):
    agent_id: str
    name: str
    host_ip: str = ""
    os_info: str = ""
    version: str = "0.1.0"
    supported_engines: list[str] = Field(default_factory=lambda: [EngineType.ADB_MONKEY.value])


class AgentHeartbeatPayload(BaseModel):
    agent_id: str
    active_runs: int = 0


class DeviceSyncPayload(BaseModel):
    agent_id: str
    devices: list[DeviceInfo]


class TaskDispatchPayload(BaseModel):
    run_id: str
    task_id: str
    serial: str
    engine_type: EngineType = EngineType.ADB_MONKEY
    effective_config: dict[str, Any]
    seed_used: int
    upload_base_url: str = ""
    apk_download_url: Optional[str] = None
    apk_md5: Optional[str] = None
    apk_filename: Optional[str] = None
    engine_bundle_url: Optional[str] = None
    engine_bundle_md5: Optional[str] = None


class TaskStopPayload(BaseModel):
    run_id: str
    serial: str
    reason: str = "manual_stop"


class RunStatusPayload(BaseModel):
    run_id: str
    status: RunStatus
    seed_used: Optional[int] = None
    error_msg: Optional[str] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class RunLogChunkPayload(BaseModel):
    run_id: str
    stream: Literal["monkey", "logcat"] = "monkey"
    lines: list[str]


class RunIssuePayload(BaseModel):
    run_id: str
    serial: str
    issue_type: IssueType
    fingerprint: str
    summary: str
    stack_trace: str = ""
    log_excerpt: str = ""
    occurred_at: datetime = Field(default_factory=utc_now)
    screenshot_filename: Optional[str] = None


class ListPackagesRequestPayload(BaseModel):
    request_id: str
    serial: str


class ListPackagesResponsePayload(BaseModel):
    request_id: str
    serial: str
    packages: list[str] = Field(default_factory=list)
    error: Optional[str] = None


class LogSubscribePayload(BaseModel):
    run_id: str
    enabled: bool


class PerfMetricSample(BaseModel):
    ts: datetime = Field(default_factory=utc_now)
    cpu_pct: Optional[float] = None
    pss_mb: Optional[float] = None
    native_heap_mb: Optional[float] = None
    dalvik_heap_mb: Optional[float] = None
    temp_c: Optional[float] = None
    battery_pct: Optional[int] = None


class RunPerfBatchPayload(BaseModel):
    run_id: str
    serial: str
    samples: list[PerfMetricSample] = Field(default_factory=list)


class ScreenStartPayload(BaseModel):
    session_id: str
    serial: str
    max_size: int = 720
    max_fps: int = 15
    bit_rate: int = 2_000_000
    scrcpy_server_url: Optional[str] = None
    scrcpy_server_md5: Optional[str] = None
    scrcpy_version: Optional[str] = None


class ScreenStopPayload(BaseModel):
    session_id: str
    serial: str


class ScreenErrorPayload(BaseModel):
    session_id: str
    serial: str
    error: str
