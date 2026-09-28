from datetime import date

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LIVEOPS_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///liveops.db"
    today: str = ""  # ISO date; pins the clock for reproducible demos
    kb_dir: str = "data/kb"
    escalation_config: str = "config/escalation.yaml"

    def current_date(self) -> date:
        return date.fromisoformat(self.today) if self.today else date.today()
