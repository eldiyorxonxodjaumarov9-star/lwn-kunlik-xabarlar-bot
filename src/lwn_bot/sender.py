from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

from .report import DailyBundle, build_report_parts
from .state import DaySendState, SendStateStore
from .telegram_client import TelegramClient

TZ = ZoneInfo("Asia/Tashkent")


@dataclass
class SendResult:
    report_date: date
    already_completed: bool
    parts_total: int
    parts_sent_now: int
    sections_sent: list[str]
    dry_run: bool = False


def _section_key(index: int) -> str:
    return f"part:{index}"


def send_daily_report(
    bundle: DailyBundle,
    *,
    client: TelegramClient,
    chat_id: str,
    store: SendStateStore,
    force: bool = False,
    dry_run: bool = False,
) -> SendResult:
    report_date = bundle.generated_at.astimezone(TZ).date()
    state = store.for_date(report_date)
    parts = build_report_parts(bundle)

    if state.completed and not force:
        return SendResult(
            report_date=report_date,
            already_completed=True,
            parts_total=len(parts),
            parts_sent_now=0,
            sections_sent=list(state.sections_sent),
            dry_run=dry_run,
        )

    if force:
        state = DaySendState(report_date=report_date.isoformat())

    sent_now = 0
    for idx, text in enumerate(parts):
        key = _section_key(idx)
        if key in state.sections_sent and not force:
            continue
        if dry_run:
            # Dry-run ham holatni yangilaydi — qayta ishga tushirishni sinash uchun
            state.mark_section(key, message_id=None)
            sent_now += 1
            store.save(state)
            continue
        message_id = client.send_message(chat_id, text)
        state.mark_section(key, message_id=message_id)
        sent_now += 1
        store.save(state)

    if len(state.sections_sent) >= len(parts):
        state.completed = True
        store.save(state)

    return SendResult(
        report_date=report_date,
        already_completed=False,
        parts_total=len(parts),
        parts_sent_now=sent_now,
        sections_sent=list(state.sections_sent),
        dry_run=dry_run,
    )
