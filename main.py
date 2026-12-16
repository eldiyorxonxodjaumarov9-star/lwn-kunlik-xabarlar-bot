"""LWN kunlik bot — CLI kirish nuqtasi.

Misollar:
  python main.py preview
  python main.py send --dry-run
  python main.py schedule
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from lwn_bot.config import load_settings
from lwn_bot.report import collect_daily, render_preview_text
from lwn_bot.scheduler import build_morning_scheduler
from lwn_bot.sender import send_daily_report
from lwn_bot.state import SendStateStore
from lwn_bot.telegram_client import FakeTelegramClient, HttpTelegramClient


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s")


def cmd_preview(_: argparse.Namespace) -> int:
    bundle = collect_daily()
    text = render_preview_text(bundle)
    print(text)
    print()
    print("--- meta ---")
    print(f"banklar: {len(bundle.cash.banks)}")
    print(f"ob-havo xato: {bundle.weather.error or 'yo‘q'}")
    print(f"USD xato: {bundle.usd.error or 'yo‘q'}")
    print(f"kassa xato: {bundle.cash.error or 'yo‘q'}")
    if bundle.cash.best_buy_rate is not None:
        print(
            "eng yuqori xarid:",
            bundle.cash.best_buy_rate,
            "->",
            ", ".join(bundle.cash.best_buy_banks),
        )
    if bundle.cash.best_sell_rate is not None:
        print(
            "eng past sotuv:",
            bundle.cash.best_sell_rate,
            "->",
            ", ".join(bundle.cash.best_sell_banks),
        )
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    settings = load_settings()
    bundle = collect_daily()
    # --fake haqiqiy sent_state.json ga tegmasin (bugungi real yuborishni to‘smasin)
    if args.fake and not args.dry_run:
        store = SendStateStore(settings.root / "data" / "sent_state.fake.json")
    else:
        store = SendStateStore(settings.state_path)

    if args.fake or args.dry_run:
        client = FakeTelegramClient()
        chat_id = settings.telegram_chat_id or "dry-run-chat"
        result = send_daily_report(
            bundle,
            client=client,
            chat_id=chat_id,
            store=store,
            force=args.force,
            dry_run=bool(args.dry_run),
        )
        if args.fake and not args.dry_run:
            print(f"fake yuborilgan xabarlar: {len(client.sent)}")
            for i, msg in enumerate(client.sent, 1):
                preview = msg["text"] if len(msg["text"]) <= 800 else msg["text"][:800] + "..."
                print(f"\n===== fake message {i} =====\n{preview}")
        print(
            f"natija: date={result.report_date} already={result.already_completed} "
            f"sent_now={result.parts_sent_now}/{result.parts_total} dry_run={result.dry_run}"
        )
        return 0

    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        print("TELEGRAM_BOT_TOKEN va TELEGRAM_CHAT_ID .env da bo‘lishi shart.", file=sys.stderr)
        return 2

    client = HttpTelegramClient(token=settings.telegram_bot_token)
    result = send_daily_report(
        bundle,
        client=client,
        chat_id=settings.telegram_chat_id,
        store=store,
        force=args.force,
        dry_run=False,
    )
    print(
        f"natija: date={result.report_date} already={result.already_completed} "
        f"sent_now={result.parts_sent_now}/{result.parts_total}"
    )
    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    settings = load_settings()
    _setup_logging(args.verbose)

    def job() -> None:
        logging.info("08:00 jadval ishga tushdi")
        ns = argparse.Namespace(dry_run=False, fake=False, force=False)
        # Haqiqiy yuborish — token bo‘lmasa xato chiqadi
        code = cmd_send(ns)
        if code != 0:
            logging.error("Kunlik yuborish muvaffaqiyatsiz, kod=%s", code)

    scheduler = build_morning_scheduler(
        job,
        timezone=settings.timezone,
        hour=settings.schedule_hour,
        minute=settings.schedule_minute,
    )
    print(
        f"Jadval faol: har kuni {settings.schedule_hour:02d}:{settings.schedule_minute:02d} "
        f"({settings.timezone}). To‘xtatish: Ctrl+C"
    )
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("Jadval to‘xtatildi.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LWN kunlik Telegram bot")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p_preview = sub.add_parser("preview", help="Token siz lokal hisobot chiqarish")
    p_preview.set_defaults(func=cmd_preview)

    p_send = sub.add_parser("send", help="Hisobotni Telegramga yuborish")
    p_send.add_argument("--dry-run", action="store_true", help="Haqiqiy yubormasdan holatni yangilash")
    p_send.add_argument("--fake", action="store_true", help="Soxta Telegram mijoz bilan yuborish")
    p_send.add_argument("--force", action="store_true", help="Shu kun uchun qayta yuborish")
    p_send.set_defaults(func=cmd_send)

    p_sched = sub.add_parser("schedule", help="Har kuni 08:00 (Asia/Tashkent) ishga tushirish")
    p_sched.set_defaults(func=cmd_schedule)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(getattr(args, "verbose", False))
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
