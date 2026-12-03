from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy import event, select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from shared.protocol.config_schema import MonkeyConfig
from shared.protocol.enums import EngineType, StopMode

from ..config import settings
from .models import AlertConfig, Base, ParamTemplate, User


def create_engine_and_sessionmaker(database_url: str):
    if database_url.startswith("sqlite"):
        db_file_part = database_url.split("///", 1)[-1]
        if db_file_part and db_file_part != ":memory:":
            Path(db_file_part).parent.mkdir(parents=True, exist_ok=True)

    engine = create_async_engine(database_url, future=True, echo=False)

    if database_url.startswith("sqlite"):

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    return engine, session_factory


engine: AsyncEngine
AsyncSessionLocal: async_sessionmaker[AsyncSession]
engine, AsyncSessionLocal = create_engine_and_sessionmaker(settings.database_url)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def _migrate_sqlite_columns(conn) -> None:
    if conn.dialect.name != "sqlite":
        return
    res = await conn.execute(text("PRAGMA table_info(stress_tasks)"))
    existing_cols = {row[1] for row in res.fetchall()}
    migrations = [
        ("apk_id", "VARCHAR(64)"),
        ("schedule_id", "VARCHAR(64)"),
        ("notify_config_json", "JSON"),
    ]
    for col_name, col_type in migrations:
        if col_name not in existing_cols:
            await conn.execute(
                text(f"ALTER TABLE stress_tasks ADD COLUMN {col_name} {col_type}")
            )
    await conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_stress_tasks_schedule_id ON stress_tasks (schedule_id)"
        )
    )


async def init_db(
    target_engine: AsyncEngine | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> None:
    from ..services.auth import hash_password

    eng = target_engine or engine
    factory = session_factory or AsyncSessionLocal

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _migrate_sqlite_columns(conn)

    async with factory() as session:
        # Seed default admin user
        res = await session.execute(
            select(User).where(User.username == settings.admin_username)
        )
        if res.scalar_one_or_none() is None:
            session.add(
                User(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password),
                    role="admin",
                )
            )

        # Seed default templates if empty
        tpl_res = await session.execute(select(ParamTemplate).limit(1))
        if tpl_res.scalar_one_or_none() is None:
            tpl1_cfg = MonkeyConfig(
                stop_mode=StopMode.DURATION,
                duration_sec=1800,
                throttle_ms=300,
                pct_touch=45,
                pct_motion=25,
                pct_pinchzoom=5,
                pct_trackball=0,
                pct_nav=5,
                pct_majornav=5,
                pct_syskeys=2,
                pct_appswitch=10,
                pct_anyevent=3,
                verbosity=2,
            ).model_dump()
            tpl2_cfg = MonkeyConfig(
                stop_mode=StopMode.EVENTS,
                event_count=100000,
                throttle_ms=100,
                randomize_throttle=True,
                pct_touch=50,
                pct_motion=25,
                pct_pinchzoom=5,
                pct_trackball=0,
                pct_nav=3,
                pct_majornav=5,
                pct_syskeys=2,
                pct_appswitch=8,
                pct_anyevent=2,
                verbosity=2,
            ).model_dump()
            session.add_all(
                [
                    ParamTemplate(
                        id="tpl-standard-30m",
                        name="标准 30 分钟稳定性压测",
                        description="300ms 操作节流，兼顾点击/滑动/切页覆盖，按 30 分钟自动安全停机",
                        engine_type=EngineType.ADB_MONKEY.value,
                        config_json=tpl1_cfg,
                    ),
                    ParamTemplate(
                        id="tpl-burst-100k",
                        name="高频 10 万事件暴力压测",
                        description="100ms 随机节流，10 万次高密度随机事件压测",
                        engine_type=EngineType.ADB_MONKEY.value,
                        config_json=tpl2_cfg,
                    ),
                ]
            )

        # Seed Fastbot built-in template if absent
        fb_tpl_res = await session.execute(
            select(ParamTemplate).where(ParamTemplate.id == "tpl-fastbot-30m")
        )
        if fb_tpl_res.scalar_one_or_none() is None:
            fb_name_dup = await session.execute(
                select(ParamTemplate).where(ParamTemplate.name == "Fastbot 30 分钟智能遍历")
            )
            if fb_name_dup.scalar_one_or_none() is None:
                fb_cfg = MonkeyConfig(
                    stop_mode=StopMode.DURATION,
                    duration_sec=1800,
                    throttle_ms=500,
                    verbosity=2,
                    engine_extra={
                        "agent_mode": "reuseq",
                        "bugreport": True,
                        "coverage": False,
                        "output_directory": "",
                        "act_whitelist": [],
                        "act_blacklist": [],
                        "max_config": "",
                        "widget_blacklist": "",
                        "xpath_actions": "",
                    },
                ).model_dump()
                session.add(
                    ParamTemplate(
                        id="tpl-fastbot-30m",
                        name="Fastbot 30 分钟智能遍历",
                        description="基于 Fastbot 模型驱动强化学习遍历，500ms 节流，自动收集 Bugreport",
                        engine_type=EngineType.FASTBOT.value,
                        config_json=fb_cfg,
                    )
                )

        # Seed singleton default email alert config if absent
        alert_res = await session.get(AlertConfig, "default")
        if alert_res is None:
            recipients = [
                r.strip()
                for r in (settings.alert_default_recipients or "").replace(";", ",").split(",")
                if r.strip()
            ]
            session.add(
                AlertConfig(
                    id="default",
                    enabled=bool(settings.smtp_host and recipients),
                    smtp_host=settings.smtp_host,
                    smtp_port=settings.smtp_port,
                    use_ssl=settings.smtp_use_ssl,
                    use_starttls=settings.smtp_use_starttls,
                    smtp_username=settings.smtp_username,
                    smtp_password=settings.smtp_password,
                    from_email=settings.smtp_from_email or settings.smtp_username,
                    from_name=settings.smtp_from_name,
                    default_recipients_json=recipients,
                )
            )

        await session.commit()
