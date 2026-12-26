"""Settings, read from LAB_* environment variables or .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from automation.guard import require_loopback

ROOT = Path(__file__).resolve().parent.parent


class LabSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LAB_", env_file=ROOT / ".env", extra="ignore")

    database_path: Path = Path("data/lab.db")
    target_url: str = "http://127.0.0.1:8000"
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    chromium_path: str | None = None
    headless: bool = True

    @field_validator("target_url")
    @classmethod
    def _local_only(cls, value: str) -> str:
        return require_loopback(value)

    @property
    def database_file(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else ROOT / path


@lru_cache
def get_settings() -> LabSettings:
    return LabSettings()
