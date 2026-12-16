from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lwn_bot.cash_rates import (  # noqa: E402
    parse_cash_rates_html,
    parse_checked_at,
    parse_optional_number,
)

TZ = ZoneInfo("Asia/Tashkent")
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "tashkent_cash_sample.html"


SAMPLE_HTML = """
<html><body>
<div class="chan-panel" data-channel="cash">
<table>
<tr data-name="alpha" data-usd-buy="12100" data-usd-sell="12200">
  <td class="bankc"><span class="bn">Alpha Bank</span></td>
  <td class="upd">10 daqiqa avval</td>
</tr>
<tr data-name="beta" data-usd-buy="12150" data-usd-sell="12180">
  <td class="bankc"><span class="bn">Beta Bank</span></td>
  <td class="upd">15 daqiqa avval</td>
</tr>
<tr data-name="gamma" data-usd-buy="12150" data-usd-sell="12250">
  <td class="bankc"><span class="bn">Gamma Bank</span></td>
  <td class="upd">20 daqiqa avval</td>
</tr>
<tr data-name="delta" data-usd-buy="13000" data-usd-sell="11900">
  <td class="bankc"><span class="bn">Delta Eski</span></td>
  <td class="upd">2 kun avval</td>
</tr>
<tr data-name="epsilon" data-usd-buy="" data-usd-sell="12190">
  <td class="bankc"><span class="bn">Epsilon</span></td>
  <td class="upd">5 daqiqa avval</td>
</tr>
<tr data-name="zeta" data-usd-buy="12000" data-usd-sell="">
  <td class="bankc"><span class="bn">Zeta</span></td>
  <td class="upd">5 daqiqa avval</td>
</tr>
</table>
</div>
<div class="chan-panel" data-channel="app" hidden>
<table>
<tr data-name="app-only" data-usd-buy="99999" data-usd-sell="1">
  <td class="bankc"><span class="bn">App Only</span></td>
  <td class="upd">1 daqiqa avval</td>
</tr>
</table>
</div>
</body></html>
"""


class CashRatesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 10, 8, 0, tzinfo=TZ)

    def test_parse_optional_number(self) -> None:
        self.assertEqual(parse_optional_number("12 100"), 12100.0)
        self.assertIsNone(parse_optional_number("—"))
        self.assertIsNone(parse_optional_number(""))

    def test_checked_today_vs_stale(self) -> None:
        fresh = parse_checked_at("21 daqiqa avval", now=self.now)
        stale = parse_checked_at("2 kun avval", now=self.now)
        self.assertEqual(fresh.date(), self.now.date())
        self.assertNotEqual(stale.date(), self.now.date())

    def test_best_rates_and_ties(self) -> None:
        report = parse_cash_rates_html(SAMPLE_HTML, now=self.now)
        names = [b.name for b in report.banks]
        self.assertIn("Alpha Bank", names)
        self.assertNotIn("App Only", names)

        # Stale Delta eng yaxshi hisobdan chiqadi
        self.assertEqual(report.best_buy_rate, 12150.0)
        self.assertEqual(report.best_buy_banks, ["Beta Bank", "Gamma Bank"])
        self.assertEqual(report.best_sell_rate, 12180.0)
        self.assertEqual(report.best_sell_banks, ["Beta Bank"])

        by_name = {b.name: b for b in report.banks}
        self.assertFalse(by_name["Delta Eski"].is_fresh_today)
        self.assertIsNone(by_name["Epsilon"].buy)
        self.assertIsNone(by_name["Zeta"].sell)

    def test_fixture_if_present(self) -> None:
        if not FIXTURE.exists():
            self.skipTest("live fixture yo‘q")
        html = FIXTURE.read_text(encoding="utf-8")
        report = parse_cash_rates_html(html, now=self.now)
        self.assertGreaterEqual(len(report.banks), 5)


if __name__ == "__main__":
    unittest.main()
