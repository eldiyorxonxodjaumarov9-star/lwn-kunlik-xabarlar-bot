from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import requests


class TelegramClient(Protocol):
    def send_message(self, chat_id: str, text: str, parse_mode: str = "HTML") -> int: ...


@dataclass
class HttpTelegramClient:
    token: str
    session: requests.Session | None = None
    timeout: float = 30.0

    def send_message(self, chat_id: str, text: str, parse_mode: str = "HTML") -> int:
        if not self.token or "REPLACE" in self.token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN sozlanmagan")
        sess = self.session or requests.Session()
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        resp = sess.post(
            url,
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True,
            },
            timeout=self.timeout,
        )
        data = resp.json()
        if not resp.ok or not data.get("ok"):
            desc = data.get("description") if isinstance(data, dict) else resp.text
            raise RuntimeError(f"Telegram xatosi: {desc}")
        return int(data["result"]["message_id"])


@dataclass
class FakeTelegramClient:
    """Lokal sinov uchun soxta Telegram mijoz."""

    sent: list[dict] = field(default_factory=list)
    fail_on_index: int | None = None
    _next_id: int = 1

    def send_message(self, chat_id: str, text: str, parse_mode: str = "HTML") -> int:
        idx = len(self.sent)
        if self.fail_on_index is not None and idx == self.fail_on_index:
            raise RuntimeError("Simulyatsiya: yuborish muvaffaqiyatsiz")
        msg_id = self._next_id
        self._next_id += 1
        self.sent.append({"chat_id": chat_id, "text": text, "parse_mode": parse_mode, "message_id": msg_id})
        return msg_id
