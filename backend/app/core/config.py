from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "AI AGENT"
    data_dir: Path = Path(__file__).resolve().parents[2] / "data"
    database_name: str = "monitor.db"
    metrics_interval_seconds: float = 1.5
    history_retention_days: int = 14
    cpu_alert_threshold: float = 85.0
    memory_alert_threshold: float = 85.0
    disk_alert_threshold: float = 90.0
    gpu_alert_threshold: float = 85.0
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_base_url: str | None = None
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    protected_process_keywords: str = (
        "system,registry,wininit,winlogon,services,lsass,csrss,smss,svchost,dwm,"
        "explorer,defender,security,antivirus,firewall,driver,nvidia,amd,intel"
    )

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    @property
    def database_path(self) -> Path:
        return self.data_dir / self.database_name

    @property
    def llm_api_key(self) -> str | None:
        return self.groq_api_key or self.openai_api_key

    @property
    def llm_base_url(self) -> str | None:
        return self.groq_base_url if self.groq_api_key else self.openai_base_url

    @property
    def llm_model(self) -> str:
        return self.groq_model if self.groq_api_key else self.openai_model

    @property
    def llm_provider(self) -> str:
        if self.groq_api_key:
            return "groq"
        if self.openai_api_key:
            return "openai"
        return "local"

    @property
    def protected_keywords(self) -> tuple[str, ...]:
        return tuple(
            keyword.strip().lower()
            for keyword in self.protected_process_keywords.split(",")
            if keyword.strip()
        )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings
