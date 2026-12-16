from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .cash_rates import CashRatesReport
from .nbu import NbuUsdRate
from .weather import WeatherReport

TZ = ZoneInfo("Asia/Tashkent")
TELEGRAM_LIMIT = 4096
WEEKDAYS_UZ = (
    "Dushanba",
    "Seshanba",
    "Chorshanba",
    "Payshanba",
    "Juma",
    "Shanba",
    "Yakshanba",
)
WEATHER_UNAVAILABLE = "Ob-havo ma'lumoti hozircha mavjud emas"
USD_UNAVAILABLE = "USD kursi hozircha mavjud emas"


def fmt_num(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    # so‘m ko‘rinishi: 12 121,40
    formatted = f"{value:,.{digits}f}"
    return formatted.replace(",", " ").replace(".", ",")


def fmt_int_money(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}".replace(",", " ")
    return fmt_num(value, 2)


def fmt_diff(diff: float) -> str:
    sign = "+" if diff > 0 else ""
    return f"{sign}{fmt_num(diff, 2)}"


@dataclass(frozen=True)
class DailyBundle:
    generated_at: datetime
    weather: WeatherReport
    usd: NbuUsdRate
    cash: CashRatesReport


def weekday_uz(day: date) -> str:
    return WEEKDAYS_UZ[day.weekday()]


def collect_daily(session=None) -> DailyBundle:
    from .nbu import fetch_nbu_usd
    from .weather import fetch_tashkent_weather

    now = datetime.now(TZ)
    root = Path(__file__).resolve().parents[2]
    return DailyBundle(
        generated_at=now,
        weather=fetch_tashkent_weather(session=session),
        usd=fetch_nbu_usd(session=session, today=now.date(), cache_path=root / "data" / "nbu_usd_last.json"),
        cash=CashRatesReport(
            banks=[],
            best_buy_rate=None,
            best_buy_banks=[],
            best_sell_rate=None,
            best_sell_banks=[],
            fetched_at=now,
        ),
    )


def _header(generated_at: datetime) -> str:
    local = generated_at.astimezone(TZ)
    report_day = local.date()
    return (
        "📋 <b>LWN kunlik hisobot</b>\n"
        f"🗓 {report_day.strftime('%d.%m.%Y')} · {weekday_uz(report_day)} · "
        f"{local.strftime('%H:%M')} (Toshkent)"
    )


def format_weather_section(weather: WeatherReport, report_date: date | None = None) -> str:
    del report_date  # sana sarlavhada; ob-havo matniga qo‘shilmaydi
    title = "🌤 <b>Ob-havo (Toshkent)</b>"
    if weather.error:
        return f"{title}\n{WEATHER_UNAVAILABLE}"
    precip = "—" if weather.precip_probability_pct is None else f"{weather.precip_probability_pct}%"
    return (
        f"{title}\n"
        f"Eng past: {fmt_num(weather.temp_min_c, 1)}°C\n"
        f"Eng yuqori: {fmt_num(weather.temp_max_c, 1)}°C\n"
        f"Yog‘ingarchilik ehtimoli: {precip}\n"
        f"Maksimal shamol: {fmt_num(weather.wind_max_ms, 1)} m/s"
    )


def format_usd_section(usd: NbuUsdRate) -> str:
    title = "💵 <b>USD kursi</b>"
    if usd.error:
        return f"{title}\n{USD_UNAVAILABLE}"
    line = f"1 USD = {fmt_num(usd.rate, 2)} so‘m"
    if usd.diff is not None:
        if usd.diff > 0:
            direction = "oshgan"
        elif usd.diff < 0:
            direction = "pasaygan"
        else:
            direction = "o‘zgarmagan"
        line += f" ({fmt_diff(usd.diff)}, {direction})"
    return (
        f"{title}\n"
        f"{line}\n"
        f"Amal qiladi: {usd.effective_date.strftime('%d.%m.%Y')}"
    )


def format_cash_lines(cash: CashRatesReport) -> list[str]:
    lines: list[str] = ["🏦 <b>Naqd dollar — Toshkent kassalari</b>"]
    if cash.error:
        lines.append(f"Ma’lumot olinmadi: {cash.error}")
        lines.append(f"Manba: {cash.source}")
        return lines

    if not cash.banks:
        lines.append("Banklar topilmadi.")
        lines.append(f"Manba: {cash.source}")
        return lines

    for bank in cash.banks:
        buy = fmt_int_money(bank.buy)
        sell = fmt_int_money(bank.sell)
        mark = "" if bank.is_fresh_today else " ⚠️ bugun tasdiqlanmagan"
        lines.append(
            f"• <b>{bank.name}</b>: xarid {buy} / sotuv {sell} · {bank.checked_text}{mark}"
        )

    lines.append("")
    if cash.best_buy_rate is not None and cash.best_buy_banks:
        banks = ", ".join(cash.best_buy_banks)
        lines.append(
            f"✅ Dollar sotsangiz (eng yuqori xarid): {fmt_int_money(cash.best_buy_rate)} — {banks}"
        )
    else:
        lines.append("✅ Dollar sotsangiz: bugun tasdiqlangan xarid kursi yo‘q")

    if cash.best_sell_rate is not None and cash.best_sell_banks:
        banks = ", ".join(cash.best_sell_banks)
        lines.append(
            f"✅ Dollar olsangiz (eng past sotuv): {fmt_int_money(cash.best_sell_rate)} — {banks}"
        )
    else:
        lines.append("✅ Dollar olsangiz: bugun tasdiqlangan sotuv kursi yo‘q")

    stale = [b.name for b in cash.banks if not b.is_fresh_today]
    if stale:
        lines.append("⚠️ Bugun tasdiqlanmaganlar eng yaxshi kurs hisobidan chiqarilgan.")

    lines.append(f"Manba: {cash.source}")
    return lines


def build_report_parts(bundle: DailyBundle) -> list[str]:
    header = _header(bundle.generated_at)
    weather = format_weather_section(bundle.weather)
    usd = format_usd_section(bundle.usd)
    message = f"{header}\n\n{weather}\n\n{usd}"
    return split_preserving_lines(message, TELEGRAM_LIMIT)


def split_preserving_lines(lines: list[str] | str, limit: int = TELEGRAM_LIMIT) -> list[str]:
    if isinstance(lines, str):
        lines = lines.split("\n")

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if current:
            chunks.append("\n".join(current))
            current = []
            current_len = 0

    for line in lines:
        # Bitta qator limitdan uzun bo‘lsa — majburiy bo‘lish (kam uchraydi)
        if len(line) > limit:
            flush()
            for i in range(0, len(line), limit):
                chunks.append(line[i : i + limit])
            continue
        extra = len(line) + (1 if current else 0)
        if current and current_len + extra > limit:
            flush()
        current.append(line)
        current_len += extra
    flush()
    return chunks or [""]


def render_preview_text(bundle: DailyBundle) -> str:
    return "\n\n———\n\n".join(build_report_parts(bundle))
