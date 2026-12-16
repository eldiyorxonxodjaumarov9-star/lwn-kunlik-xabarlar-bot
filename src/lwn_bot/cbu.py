from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import requests

CBU_USD_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/"


@dataclass(frozen=True)
class CbuUsdRate:
    rate: float
    diff: float
    effective_date: date
    source: str = "cbu.uz"
    error: str | None = None


def _parse_cbu_date(value: str) -> date:
    return datetime.strptime(value.strip(), "%d.%m.%Y").date()


def fetch_cbu_usd(session: requests.Session | None = None, timeout: float = 30.0) -> CbuUsdRate:
    sess = session or requests.Session()
    try:
        resp = sess.get(CBU_USD_URL, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        if not payload:
            raise ValueError("CBU javobi bo‘sh")
        row = payload[0]
        return CbuUsdRate(
            rate=float(str(row["Rate"]).replace(",", ".")),
            diff=float(str(row.get("Diff", "0")).replace(",", ".")),
            effective_date=_parse_cbu_date(str(row["Date"])),
        )
    except Exception as exc:  # noqa: BLE001
        return CbuUsdRate(
            rate=0.0,
            diff=0.0,
            effective_date=date.today(),
            error=str(exc),
        )
