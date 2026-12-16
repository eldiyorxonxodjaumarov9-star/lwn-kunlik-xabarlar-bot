"""USD kursi — faqat https://nbu.uz/ manbasi."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

NBU_HOME_URL = "https://nbu.uz/"
# Eski JSON manzillari ham shu saytda. 404 bo‘lsa o‘tkazib yuboriladi.
NBU_JSON_URLS = (
    "https://nbu.uz/en/exchange-rates/json/",
    "https://nbu.uz/exchange-rates/json/",
    "https://nbu.uz/uz/exchange-rates/json/",
)
NBU_PAGE_URLS = (
    NBU_HOME_URL,
    "https://nbu.uz/jismoniy-shaxslar-valyutalar-kursi",
    "https://nbu.uz/en/for-individuals-exchange-rates",
)

_DATE_RE = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b")
_NUM_RE = re.compile(r"\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")
_DIFF_RE = re.compile(r"([+-]\s*\d+(?:[.,]\d+)?)")


@dataclass(frozen=True)
class NbuUsdRate:
    rate: float
    diff: float | None
    effective_date: date
    series: str = "sell"
    source: str = "nbu.uz"
    error: str | None = None


def is_nbu_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"nbu.uz", "www.nbu.uz"}


def _require_nbu(url: str) -> None:
    if not is_nbu_url(url):
        raise ValueError("USD manbasi faqat nbu.uz bo‘lishi kerak")


def _parse_number(value: object) -> float | None:
    if value is None:
        return None
    raw = str(value).strip().replace("\xa0", " ").replace(" ", "").replace(",", ".")
    if not raw or raw in {"—", "-", "–", "−", "null"}:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _parse_date(value: str) -> date | None:
    text = (value or "").strip()
    match = _DATE_RE.search(text)
    if match:
        day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            return date(year, month, day)
        except ValueError:
            return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        head = text[:10]
        try:
            return datetime.strptime(head, fmt).date()
        except ValueError:
            continue
    slashed = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if slashed:
        month, day, year = int(slashed.group(1)), int(slashed.group(2)), int(slashed.group(3))
        try:
            return date(year, month, day)
        except ValueError:
            return None
    return None


def _row_rate(row: dict) -> tuple[float, float | None, str] | None:
    """NBU qatoridan bitta USD narxi.

    Sayt jadvalidagi sotuv (1 dollar narxi) ustun. JSON dagi markaziy bank
    `cb_price` faqat sotuv bo‘lmasa ishlatiladi — u ham nbu.uz javobidan.
    """
    sell = _parse_number(row.get("nbu_cell_price") or row.get("nbu_sell_price") or row.get("sell"))
    if sell:
        return sell, None, "sell"
    buy = _parse_number(row.get("nbu_buy_price") or row.get("buy"))
    official = _parse_number(row.get("cb_price") or row.get("Rate") or row.get("rate"))
    official_diff = _parse_number(row.get("Diff") if "Diff" in row else row.get("diff"))
    if official:
        return official, official_diff, "cb"
    if buy:
        return buy, None, "buy"
    return None


def parse_nbu_json(payload: object, today: date) -> NbuUsdRate | None:
    rows: list
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        nested = payload.get("data") or payload.get("rates") or payload.get("exchangeRates")
        rows = nested if isinstance(nested, list) else [payload]
    else:
        return None

    for row in rows:
        if not isinstance(row, dict):
            continue
        code = str(row.get("code") or row.get("Ccy") or row.get("ccy") or "").upper()
        if code != "USD":
            continue
        picked = _row_rate(row)
        if picked is None:
            continue
        rate, diff, series = picked
        raw_date = str(row.get("date") or row.get("Date") or "")
        effective = _parse_date(raw_date) or today
        return NbuUsdRate(rate=rate, diff=diff, effective_date=effective, series=series)
    return None


def _date_before(lines: list[str], index: int) -> date | None:
    start = max(0, index - 12)
    for line in reversed(lines[start : index + 1]):
        found = _parse_date(line)
        if found:
            return found
    return None


def _usd_from_lines(lines: list[str], today: date) -> NbuUsdRate | None:
    for index, line in enumerate(lines):
        if not re.search(r"\bUSD\b", line, flags=re.IGNORECASE):
            continue
        window = lines[index : index + 6]
        numbers: list[float] = []
        for chunk in window:
            for match in _NUM_RE.finditer(chunk):
                value = _parse_number(match.group())
                # USD/so‘m minglikda. Yil (2026) va mayda sonlar tushib qoladi.
                if value is None or value < 1000:
                    continue
                if 1900 <= value <= 2100 and value == int(value):
                    continue
                numbers.append(value)
        if not numbers:
            continue
        # Birinchi jadval: Sotib olish, keyin Sotish. 1 USD narxi — sotuv.
        rate = numbers[1] if len(numbers) >= 2 else numbers[0]
        series = "sell" if len(numbers) >= 2 else "single"
        diff = None
        signed = _DIFF_RE.search(" ".join(window))
        if signed:
            diff = _parse_number(signed.group(1).replace(" ", ""))
        effective = _date_before(lines, index) or today
        return NbuUsdRate(rate=rate, diff=diff, effective_date=effective, series=series)
    return None


def parse_nbu_html(html: str, today: date) -> NbuUsdRate | None:
    soup = BeautifulSoup(html, "html.parser")
    lines = [line.strip() for line in soup.get_text("\n", strip=True).splitlines() if line.strip()]
    return _usd_from_lines(lines, today)


def parse_nbu_body(body: str, today: date) -> NbuUsdRate | None:
    text = (body or "").strip()
    if not text:
        return None
    if text[0] in "[{":
        try:
            return parse_nbu_json(json.loads(text), today)
        except json.JSONDecodeError:
            pass
    return parse_nbu_html(text, today)


def _cache_file(cache_path: Path | None) -> Path | None:
    if cache_path is None:
        return None
    return cache_path


def _read_cache(path: Path | None) -> dict | None:
    if path is None or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _write_cache(path: Path | None, payload: dict) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def apply_saved_diff(rate: NbuUsdRate, cache_path: Path | None) -> NbuUsdRate:
    """O‘zgarishni faqat oldingi nbu.uz kuzatuvidan hisoblaydi."""
    previous = _read_cache(cache_path)
    diff = rate.diff
    if (
        diff is None
        and previous
        and previous.get("series") == rate.series
        and previous.get("date")
        and previous.get("date") != rate.effective_date.isoformat()
    ):
        old = _parse_number(previous.get("rate"))
        if old is not None:
            diff = round(rate.rate - old, 2)
    elif (
        diff is None
        and previous
        and previous.get("series") == rate.series
        and previous.get("date") == rate.effective_date.isoformat()
        and previous.get("diff") is not None
    ):
        diff = _parse_number(previous.get("diff"))

    _write_cache(
        cache_path,
        {
            "date": rate.effective_date.isoformat(),
            "rate": rate.rate,
            "series": rate.series,
            "diff": diff,
        },
    )
    if diff == rate.diff:
        return rate
    return NbuUsdRate(
        rate=rate.rate,
        diff=diff,
        effective_date=rate.effective_date,
        series=rate.series,
        source=rate.source,
        error=rate.error,
    )


def _get_nbu(session: requests.Session, url: str, timeout: float) -> requests.Response | None:
    _require_nbu(url)
    try:
        response = session.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={
                "User-Agent": "LWN-KunlikBot/1.0",
                "Accept": "application/json,text/html;q=0.9",
                "Accept-Language": "uz,ru;q=0.8,en;q=0.5",
            },
        )
    except requests.RequestException:
        logger.warning("NBU so‘rovi muvaffaqiyatsiz")
        return None
    if not is_nbu_url(response.url):
        logger.warning("NBU javobi boshqa manzilga yo‘naltirildi")
        return None
    if response.status_code == 404:
        return None
    if not response.ok:
        logger.warning("NBU javobi muvaffaqiyatsiz, holat=%s", response.status_code)
        return None
    return response


def fetch_nbu_usd(
    session: requests.Session | None = None,
    timeout: float = 12.0,
    today: date | None = None,
    cache_path: Path | None = None,
) -> NbuUsdRate:
    sess = session or requests.Session()
    current = today or datetime.now().date()
    urls = (NBU_HOME_URL, *NBU_JSON_URLS, *NBU_PAGE_URLS[1:])
    for url in urls:
        response = _get_nbu(sess, url, timeout)
        if response is None:
            continue
        parsed = parse_nbu_body(response.text, current)
        if parsed is None:
            continue
        return apply_saved_diff(parsed, cache_path)
    return NbuUsdRate(
        rate=0.0,
        diff=None,
        effective_date=current,
        error="unavailable",
    )
