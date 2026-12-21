"""App settings, read from environment variables or a local .env file."""

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

# Load .env into the environment, so Pydantic AI finds OPENROUTER_API_KEY or ANTHROPIC_API_KEY.
load_dotenv(Path.cwd() / ".env")

EXAMPLE_PROFILE = "data/business_profile.example.json"


class Settings(BaseSettings):
    # Demo mode keeps every email inside the app: nothing is sent through Gmail.
    demo_mode: bool = True

    # SQLite for local work; a Supabase or other Postgres URL when deployed.
    database_url: str = "sqlite:///./collins.db"

    # Models. Swapping one is a change in .env, not in code.
    classifier_model: str = "openrouter:z-ai/glm-5.3:free"
    writer_model: str = "openrouter:z-ai/glm-5.3:free"

    # Gmail, only needed when demo_mode is off.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_refresh_token: str = ""

    owner_alert_email: str = ""
    business_profile_path: str = EXAMPLE_PROFILE

    followup_cadence_days: str = "2,4,7,14"
    max_followups_per_run: int = 20
    poll_interval_seconds: int = 60

    dashboard_username: str = "admin"
    dashboard_password: str = ""

    @property
    def cadence(self) -> list[int]:
        """Days between nudges, e.g. [2, 4, 7, 14]."""
        return [int(d) for d in self.followup_cadence_days.split(",") if d.strip()]

    def live_mode_problems(self) -> list[str]:
        """What still has to be filled in before real email may go out."""
        required = {
            "GOOGLE_CLIENT_ID": self.google_client_id,
            "GOOGLE_CLIENT_SECRET": self.google_client_secret,
            "GOOGLE_REFRESH_TOKEN": self.google_refresh_token,
            "OWNER_ALERT_EMAIL": self.owner_alert_email,
        }
        problems = [f"{name} is empty" for name, value in required.items() if not value]
        if Path(self.business_profile_path) == Path(EXAMPLE_PROFILE):
            problems.append("BUSINESS_PROFILE_PATH still points at the example profile")
        return problems


def model_settings(model: str) -> dict:
    """Request settings that depend on where the model runs."""
    if model.startswith("openrouter:"):
        # Only route to endpoints that support tool calls, which every agent here needs.
        return {"openrouter_provider": {"require_parameters": True}}
    return {}


@lru_cache
def get_settings() -> Settings:
    return Settings()
