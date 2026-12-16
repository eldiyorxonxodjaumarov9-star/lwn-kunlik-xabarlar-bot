from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from unittest.mock import patch

from lwn_bot.cash_rates import CashRatesReport, BankCashRate  # noqa: E402
from lwn_bot.nbu import NbuUsdRate  # noqa: E402
from lwn_bot.report import (  # noqa: E402
    DailyBundle,
    build_report_parts,
    format_cash_lines,
    format_usd_section,
    format_weather_section,
    split_preserving_lines,
    weekday_uz,
)
from lwn_bot.sender import send_daily_report  # noqa: E402
from lwn_bot.state import SendStateStore  # noqa: E402
from lwn_bot.telegram_client import FakeTelegramClient  # noqa: E402
from lwn_bot.weather import WeatherReport  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")


def _bundle(banks: list[BankCashRate] | None = None) -> DailyBundle:
    banks = banks or [
        BankCashRate("A", 100.0, 110.0, "1 daqiqa avval", datetime.now(TZ), True),
        BankCashRate("B", 105.0, 109.0, "1 daqiqa avval", datetime.now(TZ), True),
        BankCashRate("C", 105.0, 120.0, "1 daqiqa avval", datetime.now(TZ), True),
        BankCashRate("Old", 200.0, 90.0, "3 kun avval", datetime.now(TZ), False),
        BankCashRate("EmptyBuy", None, 115.0, "1 daqiqa avval", datetime.now(TZ), True),
    ]
    cash = CashRatesReport(
        banks=banks,
        best_buy_rate=105.0,
        best_buy_banks=["B", "C"],
        best_sell_rate=109.0,
        best_sell_banks=["B"],
    )
    return DailyBundle(
        generated_at=datetime(2026, 12, 10, 8, 0, tzinfo=TZ),
        weather=WeatherReport(
            forecast_date=date(2026, 12, 10),
            temp_min_c=1.3,
            temp_max_c=5.6,
            precip_probability_pct=40,
            wind_max_ms=3.4,
        ),
        usd=NbuUsdRate(rate=12147.71, diff=26.31, effective_date=date(2026, 12, 17), series="sell"),
        cash=cash,
    )


class ReportSendTests(unittest.TestCase):
    def test_direction_labels(self) -> None:
        cash_lines = format_cash_lines(_bundle().cash)
        lines = "\n".join(cash_lines)
        self.assertIn("Dollar sotsangiz (eng yuqori xarid): 105", lines)
        self.assertIn("B, C", lines)
        self.assertIn("Dollar olsangiz (eng past sotuv): 109", lines)
        self.assertIn("bugun tasdiqlanmagan", lines.lower())
        self.assertTrue(any("EmptyBuy" in ln and "xarid —" in ln for ln in cash_lines))

    def test_daily_message_matches_requested_shape(self) -> None:
        bundle = DailyBundle(
            generated_at=datetime(2026, 12, 17, 8, 0, tzinfo=TZ),
            weather=WeatherReport(
                forecast_date=date(2026, 12, 17),
                temp_min_c=-0.2,
                temp_max_c=6.9,
                precip_probability_pct=100,
                wind_max_ms=3.0,
            ),
            usd=NbuUsdRate(rate=12147.71, diff=26.31, effective_date=date(2026, 12, 17), series="sell"),
            cash=CashRatesReport([], None, [], None, []),
        )
        parts = build_report_parts(bundle)
        self.assertEqual(len(parts), 1)
        text = parts[0]
        self.assertEqual(weekday_uz(date(2026, 12, 17)), "Payshanba")
        self.assertEqual(weekday_uz(date(2026, 12, 16)), "Chorshanba")
        self.assertIn("17.12.2026 · Payshanba · 08:00 (Toshkent)", text)
        self.assertIn("Eng past: -0,2°C", text)
        self.assertIn("Eng yuqori: 6,9°C", text)
        self.assertIn("Yog‘ingarchilik ehtimoli: 100%", text)
        self.assertIn("Maksimal shamol: 3,0 m/s", text)
        self.assertIn("1 USD = 12 147,71 so‘m (+26,31, oshgan)", text)
        self.assertIn("Amal qiladi: 17.12.2026", text)
        self.assertNotIn("Manba", text)
        self.assertNotIn("http", text.lower())
        self.assertNotIn("Markaziy bank", text)
        self.assertNotIn("Naqd", text)
        lowered = format_usd_section(
            NbuUsdRate(rate=100.0, diff=-1.5, effective_date=date(2026, 12, 17))
        )
        self.assertIn("(-1,50, pasaygan)", lowered)

    def test_weather_and_usd_errors_stay_short(self) -> None:
        long_error = (
            "HTTPSConnectionPool(host='api.open-meteo.com', port=443): "
            "Max retries exceeded url=https://api.open-meteo.com/v1/forecast HTTP 503"
        )
        weather = format_weather_section(
            WeatherReport(
                forecast_date=date(2026, 12, 17),
                temp_min_c=0,
                temp_max_c=0,
                precip_probability_pct=None,
                wind_max_ms=0,
                error=long_error,
            )
        )
        self.assertEqual(
            weather,
            "🌤 <b>Ob-havo (Toshkent)</b>\nOb-havo ma'lumoti hozircha mavjud emas",
        )
        self.assertNotIn("503", weather)
        self.assertNotIn("http", weather.lower())
        usd = format_usd_section(
            NbuUsdRate(
                rate=0,
                diff=None,
                effective_date=date(2026, 12, 17),
                error="404 Client Error for url: https://nbu.uz/exchange-rates/json/",
            )
        )
        self.assertEqual(usd, "💵 <b>USD kursi</b>\nUSD kursi hozircha mavjud emas")
        self.assertNotIn("nbu.uz/", usd)
        self.assertNotIn("404", usd)

    def test_split_helper_and_daily_message_has_no_cash(self) -> None:
        parts = build_report_parts(_bundle())
        self.assertEqual(len(parts), 1)
        self.assertNotIn("Bank", parts[0])
        self.assertNotIn("Manba", parts[0])
        chunks = split_preserving_lines(["a" * 5000], limit=1000)
        self.assertEqual(len(chunks), 5)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 1000)

    def test_idempotent_daily_send_and_partial_resume(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SendStateStore(Path(tmp) / "state.json")
            client = FakeTelegramClient(fail_on_index=1)
            bundle = _bundle()
            chunks = ["birinchi qism " + ("A" * 20), "ikkinchi qism " + ("B" * 20)]
            with patch("lwn_bot.sender.build_report_parts", return_value=chunks):
                with self.assertRaises(RuntimeError):
                    send_daily_report(bundle, client=client, chat_id="-1", store=store)

                state = store.load()
                self.assertIsNotNone(state)
                self.assertIn("part:0", state.sections_sent)
                self.assertFalse(state.completed)

                client2 = FakeTelegramClient()
                result = send_daily_report(bundle, client=client2, chat_id="-1", store=store)
                self.assertFalse(result.already_completed)
                self.assertEqual(result.parts_sent_now, 1)
                self.assertTrue(store.load().completed)
                self.assertEqual(client2.sent[0]["text"], chunks[1])

                client3 = FakeTelegramClient()
                result2 = send_daily_report(bundle, client=client3, chat_id="-1", store=store)
                self.assertTrue(result2.already_completed)
                self.assertEqual(result2.parts_sent_now, 0)
                self.assertEqual(len(client3.sent), 0)


if __name__ == "__main__":
    unittest.main()
