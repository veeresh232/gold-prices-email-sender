from functools import lru_cache
from pathlib import Path
import os

from pydantic import BaseModel, Field


class Settings(BaseModel):
    app_name: str = "Gold Rate Mailer"
    app_timezone: str = "Asia/Kolkata"
    http_timeout_seconds: float = 20
    log_level: str = "INFO"
    schedule_times: list[str] = Field(default_factory=lambda: ["10:00", "19:00"])

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    email_to: list[str] = Field(default_factory=list)
    email_enabled: bool = True

    def validate_email_settings(self) -> None:
        if not self.email_enabled:
            return
        missing = [
            name
            for name, value in {
                "SMTP_HOST": self.smtp_host,
                "SMTP_FROM": self.smtp_from,
                "EMAIL_TO": self.email_to,
            }.items()
            if not value
        ]
        if missing:
            raise ValueError(f"Missing email configuration: {', '.join(missing)}")


@lru_cache
def get_settings() -> Settings:
    env = _load_env_file(Path(".env"))
    env.update(os.environ)
    return Settings(
        app_name=env.get("APP_NAME", "Gold Rate Mailer"),
        app_timezone=env.get("APP_TIMEZONE", "Asia/Kolkata"),
        http_timeout_seconds=float(env.get("HTTP_TIMEOUT_SECONDS", "20")),
        log_level=env.get("LOG_LEVEL", "INFO"),
        schedule_times=_parse_csv(env.get("SCHEDULE_TIMES", "10:00,19:00")),
        smtp_host=env.get("SMTP_HOST"),
        smtp_port=int(env.get("SMTP_PORT", "587")),
        smtp_username=env.get("SMTP_USERNAME"),
        smtp_password=env.get("SMTP_PASSWORD"),
        smtp_from=env.get("SMTP_FROM"),
        smtp_use_tls=_parse_bool(env.get("SMTP_USE_TLS", "true")),
        smtp_use_ssl=_parse_bool(env.get("SMTP_USE_SSL", "false")),
        email_to=_parse_csv(env.get("EMAIL_TO", "")),
        email_enabled=_parse_bool(env.get("EMAIL_ENABLED", "true")),
    )


def _load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", maxsplit=1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}
