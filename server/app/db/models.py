from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(32), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    host_ip: Mapped[str] = mapped_column(String(64), default="")
    os_info: Mapped[str] = mapped_column(String(128), default="")
    version: Mapped[str] = mapped_column(String(32), default="0.1.0")
    supported_engines_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="OFFLINE")
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    devices: Mapped[list["Device"]] = relationship(back_populates="agent")


class Device(Base):
    __tablename__ = "devices"

    serial: Mapped[str] = mapped_column(String(128), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(64), ForeignKey("agents.id"), index=True)
    brand: Mapped[str] = mapped_column(String(64), default="")
    model: Mapped[str] = mapped_column(String(128), default="")
    android_version: Mapped[str] = mapped_column(String(32), default="")
    api_level: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    resolution: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="OFFLINE")
    tags_json: Mapped[list] = mapped_column(JSON, default=list)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    agent: Mapped["Agent"] = relationship(back_populates="devices")


class ParamTemplate(Base):
    __tablename__ = "param_templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    engine_type: Mapped[str] = mapped_column(String(32), default="adb_monkey")
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class StressTask(Base):
    __tablename__ = "stress_tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    trigger_type: Mapped[str] = mapped_column(String(32), default="manual")
    apk_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    schedule_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    package_name: Mapped[str] = mapped_column(String(256), default="")
    engine_type: Mapped[str] = mapped_column(String(32), default="adb_monkey")
    default_config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    notify_config_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    created_by: Mapped[str] = mapped_column(String(64), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    runs: Mapped[list["TaskDeviceRun"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )


class TaskDeviceRun(Base):
    __tablename__ = "task_device_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(64), ForeignKey("stress_tasks.id"), index=True)
    device_serial: Mapped[str] = mapped_column(String(128), ForeignKey("devices.serial"), index=True)
    agent_id: Mapped[str] = mapped_column(String(64), index=True)
    override_config_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    effective_config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    seed_used: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    error_msg: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    crash_count: Mapped[int] = mapped_column(Integer, default=0)
    anr_count: Mapped[int] = mapped_column(Integer, default=0)
    native_crash_count: Mapped[int] = mapped_column(Integer, default=0)
    monkey_log_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    logcat_log_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    task: Mapped["StressTask"] = relationship(back_populates="runs")
    issues: Mapped[list["IssueEvent"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    metrics: Mapped[list["PerfMetric"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class IssueEvent(Base):
    __tablename__ = "issue_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("task_device_runs.id"), index=True)
    device_serial: Mapped[str] = mapped_column(String(128), index=True)
    issue_type: Mapped[str] = mapped_column(String(32), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    summary: Mapped[str] = mapped_column(String(512))
    stack_trace: Mapped[str] = mapped_column(Text, default="")
    log_excerpt: Mapped[str] = mapped_column(Text, default="")
    screenshot_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    run: Mapped["TaskDeviceRun"] = relationship(back_populates="issues")


class PerfMetric(Base):
    __tablename__ = "perf_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("task_device_runs.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    cpu_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pss_mb: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    native_heap_mb: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dalvik_heap_mb: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    battery_pct: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    run: Mapped["TaskDeviceRun"] = relationship(back_populates="metrics")


class ApkPackage(Base):
    __tablename__ = "apk_packages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(String(256))
    md5: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    package_name: Mapped[str] = mapped_column(String(256), default="")
    version_name: Mapped[str] = mapped_column(String(64), default="")
    version_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    file_path: Mapped[str] = mapped_column(String(512))
    uploaded_by: Mapped[str] = mapped_column(String(64), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Schedule(Base):
    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    cron_expr: Mapped[str] = mapped_column(String(64))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Shanghai")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    engine_type: Mapped[str] = mapped_column(String(32), default="adb_monkey")
    apk_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    target_selector_json: Mapped[dict] = mapped_column(JSON, default=dict)
    default_config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    device_overrides_json: Mapped[dict] = mapped_column(JSON, default=dict)
    notify_config_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AlertConfig(Base):
    __tablename__ = "alert_configs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default="default")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    smtp_host: Mapped[str] = mapped_column(String(256), default="")
    smtp_port: Mapped[int] = mapped_column(Integer, default=465)
    use_ssl: Mapped[bool] = mapped_column(Boolean, default=True)
    use_starttls: Mapped[bool] = mapped_column(Boolean, default=False)
    smtp_username: Mapped[str] = mapped_column(String(256), default="")
    smtp_password: Mapped[str] = mapped_column(String(256), default="")
    from_email: Mapped[str] = mapped_column(String(256), default="")
    from_name: Mapped[str] = mapped_column(String(128), default="MonkeyHub 压测告警")
    default_recipients_json: Mapped[list] = mapped_column(JSON, default=list)
    notify_on_task_complete: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_only_on_issue: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_on_first_crash: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_on_device_offline: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_on_high_temp: Mapped[bool] = mapped_column(Boolean, default=True)
    temp_threshold_c: Mapped[float] = mapped_column(Float, default=45.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AlertLog(Base):
    __tablename__ = "alert_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    channel: Mapped[str] = mapped_column(String(32), default="email")
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    device_serial: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    recipients_json: Mapped[list] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(32))
    error_msg: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
