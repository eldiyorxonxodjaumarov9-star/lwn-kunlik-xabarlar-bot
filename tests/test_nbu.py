from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lwn_bot.nbu import (  # noqa: E402
    apply_saved_diff,
    fetch_nbu_usd,
    is_nbu_url,
    parse_nbu_body,
    parse_nbu_html,
    parse_nbu_json,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "nbu_home_sample.html"
TODAY = date(2026, 12, 17)


class NbuTests(unittest.TestCase):
    def test_homepage_uses_first_sell_rate_and_matching_date(self) -> None:
        parsed = parse_nbu_html(FIXTURE.read_text(encoding="utf-8"), TODAY)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.rate, 12260.0)
        self.assertEqual(parsed.effective_date, date(2026, 12, 17))
        self.assertEqual(parsed.series, "sell")
        self.assertEqual(parsed.source, "nbu.uz")

    def test_json_payload_stays_on_nbu_fields(self) -> None:
        payload = [
            {
                "code": "USD",
                "cb_price": "12147.71",
                "nbu_buy_price": "12180.00",
                "nbu_cell_price": "12260.00",
                "date": "17.12.2026",
            }
        ]
        parsed = parse_nbu_json(payload, TODAY)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.rate, 12260.0)
        self.assertEqual(parsed.series, "sell")

    def test_json_cb_price_when_sell_missing(self) -> None:
        payload = [{"code": "USD", "cb_price": "12147.71", "Diff": "26.31", "date": "17.12.2026"}]
        parsed = parse_nbu_json(payload, TODAY)
        assert parsed is not None
        self.assertEqual(parsed.rate, 12147.71)
        self.assertEqual(parsed.diff, 26.31)
        self.assertEqual(parsed.series, "cb")

    def test_diff_comes_from_previous_nbu_observation(self) -> None:
        current = parse_nbu_body(FIXTURE.read_text(encoding="utf-8"), TODAY)
        assert current is not None
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "nbu_usd_last.json"
            cache.write_text(
                json.dumps({"date": "2026-12-16", "rate": 12233.69, "series": "sell", "diff": None}),
                encoding="utf-8",
            )
            rated = apply_saved_diff(current, cache)
            self.assertEqual(rated.diff, 26.31)

    def test_fetch_rejects_non_nbu_and_only_calls_nbu(self) -> None:
        self.assertFalse(is_nbu_url("https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/"))
        self.assertFalse(is_nbu_url("https://exchangerates.uz/uz/rates/tashkent"))
        self.assertTrue(is_nbu_url("https://nbu.uz/"))

        seen: list[str] = []

        class Response:
            def __init__(self, url: str) -> None:
                self.url = url
                self.status_code = 200
                self.ok = True
                self.text = FIXTURE.read_text(encoding="utf-8")

        class Session:
            def get(self, url: str, **_kwargs: object) -> Response:
                seen.append(url)
                host = urlparse(url).hostname
                if host != "nbu.uz":
                    raise AssertionError(url)
                return Response(url)

        with tempfile.TemporaryDirectory() as tmp:
            result = fetch_nbu_usd(session=Session(), today=TODAY, cache_path=Path(tmp) / "cache.json")
        self.assertIsNone(result.error)
        self.assertEqual(result.rate, 12260.0)
        self.assertTrue(seen)
        self.assertTrue(all(urlparse(url).hostname == "nbu.uz" for url in seen))


if __name__ == "__main__":
    unittest.main()
