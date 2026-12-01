from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MONKEYHUB_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MonkeyHub"
    host: str = "0.0.0.0"
    port: int = 8000

    database_url: str = "sqlite+aiosqlite:///./storage/monkeyhub.db"
    storage_dir: str = "./storage"

    jwt_secret: str = "change-me-in-production-monkeyhub-secret-key"
    jwt_expire_minutes: int = 1440

    admin_username: str = "admin"
    admin_password: str = "admin123"

    agent_token: str = "monkeyhub-agent-token-change-me"
    cors_origins: list[str] = ["*"]

    public_base_url: str = "http://localhost:8000"
    default_timezone: str = "Asia/Shanghai"

    smtp_host: str = ""
    smtp_port: int = 465
    smtp_use_ssl: bool = True
    smtp_use_starttls: bool = False
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_from_name: str = "MonkeyHub 压测告警"
    alert_default_recipients: str = ""

    def storage_path(self) -> Path:
        p = Path(self.storage_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
