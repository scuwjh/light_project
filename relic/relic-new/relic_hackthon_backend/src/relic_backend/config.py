from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AppSettings:
    charaboard_base_url: str
    charaboard_api_key: str | None
    charaboard_app_id: int
    charaboard_platform_id: int
    charaboard_quality: str | None
    charaboard_max_time: int | None
    charaboard_timeout_seconds: float
    identify_gpt_type: int
    single_chat_gpt_type: int
    stage_manager_gpt_type: int
    charaboard_image_api_key: str | None
    charaboard_image_base_url: str
    image_prompt_gpt_type: int


def _read_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer") from exc


def _read_optional_int(name: str) -> int | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer") from exc


def _read_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a number") from exc


def load_settings() -> AppSettings:
    return AppSettings(
        charaboard_base_url=os.getenv("CHARABOARD_BASE_URL", "https://api-chat.charaboard.com"),
        charaboard_api_key=os.getenv("CHARABOARD_API_KEY"),
        charaboard_app_id=_read_int("CHARABOARD_APP_ID", 4),
        charaboard_platform_id=_read_int("CHARABOARD_PLATFORM_ID", 5),
        charaboard_quality=os.getenv("CHARABOARD_QUALITY", "speed"),
        charaboard_max_time=_read_optional_int("CHARABOARD_MAX_TIME"),
        charaboard_timeout_seconds=_read_float("CHARABOARD_TIMEOUT_SECONDS", 180.0),
        identify_gpt_type=_read_int("LLM_IDENTIFY_GPT_TYPE", 8114),
        single_chat_gpt_type=_read_int("LLM_SINGLE_CHAT_GPT_TYPE", 8602),
        stage_manager_gpt_type=_read_int("LLM_STAGE_MANAGER_GPT_TYPE", 8602),
        charaboard_image_api_key=os.getenv("CHARABOARD_IMAGE_API_KEY"),
        charaboard_image_base_url=os.getenv("CHARABOARD_IMAGE_BASE_URL", "https://api-image.charaboard.com"),
        image_prompt_gpt_type=_read_int("IMAGE_PROMPT_GPT_TYPE", 8602),
    )
