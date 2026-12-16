from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

EXCHANGE_RATES_URL = "https://exchangerates.uz/uz/rates/tashkent"
TZ = ZoneInfo("Asia/Tashkent")


@dataclass(frozen=True)
class BankCashRate:
    name: str
    buy: float | None
    sell: float | None
    checked_text: str
    checked_at: datetime | None
    is_fresh_today: bool


@dataclass(frozen=True)
class CashRatesReport:
    banks: list[BankCashRate]
    best_buy_rate: float | None
    best_buy_banks: list[str]
    best_sell_rate: float | None
    best_sell_banks: list[str]
    source: str = "exchangerates.uz"
    fetched_at: datetime | None = None
    error: str | None = None


_NUM_RE = re.compile(r"[^\d.]")


def parse_optional_number(value: str | None) -> float | None:
    if value is None:
        return None
    raw = value.strip().replace("\xa0", " ").replace(" ", "").replace(",", ".")
    if not raw or raw in {"—", "-", "–", "−"}:
        return None
    cleaned = _NUM_RE.sub("", raw)
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_checked_at(text: str, now: datetime | None = None) -> datetime | None:
    """exchangerates.uz 'Tekshirilgan' matnini Asia/Tashkent vaqtiga aylantiradi."""
    now = now or datetime.now(TZ)
    t = re.sub(r"\s+", " ", (text or "").strip().lower().replace("ʻ", "'").replace("ʼ", "'"))
    if not t:
        return None
    if t in {"hozir", "hozirgina"}:
        return now

    m = re.search(r"(\d+)\s*daqiqa\s*avval", t)
    if m:
        return now - timedelta(minutes=int(m.group(1)))

    m = re.search(r"(\d+)\s*soat\s*avval", t)
    if m:
        return now - timedelta(hours=int(m.group(1)))

    if "kecha" in t:
        return datetime.combine(now.date() - timedelta(days=1), time(12, 0), tzinfo=TZ)

    m = re.search(r"(\d+)\s*kun\s*avval", t)
    if m:
        return datetime.combine(now.date() - timedelta(days=int(m.group(1))), time(12, 0), tzinfo=TZ)

    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{2,4})", t)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        try:
            return datetime(year, month, day, 12, 0, tzinfo=TZ)
        except ValueError:
            return None

    m = re.search(r"(\d{1,2}):(\d{2})", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        candidate = datetime.combine(now.date(), time(hh, mm), tzinfo=TZ)
        if candidate > now:
            candidate -= timedelta(days=1)
        return candidate

    return None


def is_checked_today(checked_at: datetime | None, today: date | None = None) -> bool:
    if checked_at is None:
        return False
    today = today or datetime.now(TZ).date()
    local = checked_at.astimezone(TZ)
    return local.date() == today


def _extract_cash_panel(soup: BeautifulSoup):
    panel = soup.select_one('div.chan-panel[data-channel="cash"]')
    if panel is not None:
        return panel
    # Zaxira: ba'zi sahifalarda faqat mc-root bo‘lishi mumkin
    return soup.select_one('div.mc-root[data-channel="cash"]')


def parse_cash_rates_html(html: str, now: datetime | None = None) -> CashRatesReport:
    now = now or datetime.now(TZ)
    soup = BeautifulSoup(html, "html.parser")
    panel = _extract_cash_panel(soup)
    if panel is None:
        return CashRatesReport(
            banks=[],
            best_buy_rate=None,
            best_buy_banks=[],
            best_sell_rate=None,
            best_sell_banks=[],
            fetched_at=now,
            error="Naqd kassa jadvali topilmadi",
        )

    banks: list[BankCashRate] = []
    for tr in panel.select("tr[data-name]"):
        name_el = tr.select_one("span.bn")
        name = (name_el.get_text(strip=True) if name_el else tr.get("data-name", "")).strip()
        if not name:
            continue
        buy = parse_optional_number(tr.get("data-usd-buy"))
        sell = parse_optional_number(tr.get("data-usd-sell"))
        upd_el = tr.select_one("td.upd")
        checked_text = re.sub(r"\s+", " ", upd_el.get_text(" ", strip=True) if upd_el else "")
        checked_at = parse_checked_at(checked_text, now=now)
        banks.append(
            BankCashRate(
                name=name,
                buy=buy,
                sell=sell,
                checked_text=checked_text or "—",
                checked_at=checked_at,
                is_fresh_today=is_checked_today(checked_at, today=now.date()),
            )
        )

    fresh = [b for b in banks if b.is_fresh_today]
    buy_candidates = [b for b in fresh if b.buy is not None]
    sell_candidates = [b for b in fresh if b.sell is not None]

    best_buy_rate = max((b.buy for b in buy_candidates), default=None)  # type: ignore[type-var]
    best_sell_rate = min((b.sell for b in sell_candidates), default=None)  # type: ignore[type-var]
    best_buy_banks = [b.name for b in buy_candidates if b.buy == best_buy_rate] if best_buy_rate is not None else []
    best_sell_banks = (
        [b.name for b in sell_candidates if b.sell == best_sell_rate] if best_sell_rate is not None else []
    )

    return CashRatesReport(
        banks=banks,
        best_buy_rate=best_buy_rate,
        best_buy_banks=best_buy_banks,
        best_sell_rate=best_sell_rate,
        best_sell_banks=best_sell_banks,
        fetched_at=now,
    )


def fetch_tashkent_cash_rates(
    session: requests.Session | None = None,
    timeout: float = 45.0,
    now: datetime | None = None,
) -> CashRatesReport:
    sess = session or requests.Session()
    now = now or datetime.now(TZ)
    try:
        resp = sess.get(
            EXCHANGE_RATES_URL,
            timeout=timeout,
            headers={
                "User-Agent": "LWN-KunlikBot/1.0 (+IjaraAI; local preview)",
                "Accept-Language": "uz,ru;q=0.8,en;q=0.5",
            },
        )
        resp.raise_for_status()
        return parse_cash_rates_html(resp.text, now=now)
    except Exception as exc:  # noqa: BLE001
        return CashRatesReport(
            banks=[],
            best_buy_rate=None,
            best_buy_banks=[],
            best_sell_rate=None,
            best_sell_banks=[],
            fetched_at=now,
            error=str(exc),
        )
