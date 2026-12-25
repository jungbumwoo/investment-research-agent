import os
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, PositiveInt

SETTINGS_FILE = Path(__file__).with_name("settings.yaml")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)
    database_url: str
    models: dict[str, str]
    counter_max_tokens: PositiveInt
    counter_timeout_seconds: PositiveInt


def settings() -> Settings:
    return Settings.model_validate(yaml.safe_load(SETTINGS_FILE.read_text(encoding="utf-8")))


def database_url() -> str:
    # Compose와 테스트에서 실행 환경에 맞는 DB 주소를 주입한다.
    return os.getenv("DATABASE_URL") or settings().database_url
