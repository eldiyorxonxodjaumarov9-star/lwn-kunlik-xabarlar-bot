from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


@dataclass
class DaySendState:
    report_date: str
    sections_sent: list[str] = field(default_factory=list)
    message_ids: list[int] = field(default_factory=list)
    completed: bool = False

    def mark_section(self, section: str, message_id: int | None = None) -> None:
        if section not in self.sections_sent:
            self.sections_sent.append(section)
        if message_id is not None:
            self.message_ids.append(message_id)


class SendStateStore:
    """Kunlik hisobotning qayta yuborilishini oldini oladi."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> DaySendState | None:
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return DaySendState(
                report_date=str(data["report_date"]),
                sections_sent=list(data.get("sections_sent", [])),
                message_ids=[int(x) for x in data.get("message_ids", [])],
                completed=bool(data.get("completed", False)),
            )
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

    def save(self, state: DaySendState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "report_date": state.report_date,
            "sections_sent": state.sections_sent,
            "message_ids": state.message_ids,
            "completed": state.completed,
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            delete=False,
            dir=str(self.path.parent),
            prefix=".sent_state_",
            suffix=".tmp",
        ) as tmp:
            tmp.write(text)
            tmp_path = Path(tmp.name)
        tmp_path.replace(self.path)

    def for_date(self, report_date: date) -> DaySendState:
        key = report_date.isoformat()
        existing = self.load()
        if existing and existing.report_date == key:
            return existing
        return DaySendState(report_date=key)
