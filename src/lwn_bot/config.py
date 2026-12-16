from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str | None
    telegram_chat_id: str | None
    timezone: str
    schedule_hour: int
    schedule_minute: int
    state_path: Path
    root: Path


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or (ROOT / ".env"), override=False)
    state_raw = os.getenv("STATE_PATH", "data/sent_state.json")
    state_path = Path(state_raw)
    if not state_path.is_absolute():
        state_path = ROOT / state_path
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID") or None,
        timezone=os.getenv("TIMEZONE", "Asia/Tashkent"),
        schedule_hour=int(os.getenv("SCHEDULE_HOUR", "8")),
        schedule_minute=int(os.getenv("SCHEDULE_MINUTE", "0")),
        state_path=state_path,
        root=ROOT,
    )
