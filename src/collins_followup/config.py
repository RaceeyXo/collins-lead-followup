"""App settings, read from environment variables or a local .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_base_url: str = "http://localhost:8000"

    database_url: str = "sqlite:///./collins.db"

    llm_provider: str = "anthropic"
    llm_api_key: str = ""
    llm_model: str = ""

    email_provider: str = "resend"
    email_api_key: str = ""
    email_from: str = ""

    owner_alert_email: str = ""
    business_profile_path: str = "data/business_profile.example.json"
    followup_cadence_days: str = "2,4,7,14"
    demo_mode: bool = True

    @property
    def cadence(self) -> list[int]:
        """Days between nudges, e.g. [2, 4, 7, 14]."""
        return [int(d) for d in self.followup_cadence_days.split(",") if d.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
