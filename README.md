# LWN kunlik bot (IjaraAI)

Har kuni ertalab **08:00 Asia/Tashkent** da LWN Telegram guruhiga o‘zbek tilida kunlik hisobot yuboradi:

1. Toshkent ob-havosi (Open-Meteo) — eng past, eng yuqori, yog‘ingarchilik, shamol
2. USD kursi faqat nbu.uz dan

Guruhga manba qatori, API manzili va texnik xato matni chiqmaydi.

Bu LWN uchun alohida bot. IjaraAI davomat botining token/guruh/webhook’idan foydalanilmaydi.

## Tezkor start (Windows CMD)

```bat
cd /d "D:\ijaraAi xabarlar\ijaraai"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py preview
```

## Buyruqlar

| Buyruq | Vazifa |
|--------|--------|
| `python main.py preview` | Token siz lokal hisobot (Telegramga yubormaydi) |
| `python main.py send --fake` | Soxta Telegram mijoz bilan yuborish oqimini sinash |
| `python main.py send --dry-run` | Yubormasdan kunlik holatni belgilash |
| `python main.py send` | Haqiqiy guruhga yuborish (`.env` kerak) |
| `python main.py schedule` | Har kuni 08:00 da yuborish (server jarayoni) |

## Sozlamalar

`.env.example` dan `.env` yarating:

```bat
copy .env.example .env
```

- `TELEGRAM_BOT_TOKEN` — LWN bot tokeni
- `TELEGRAM_CHAT_ID` — LWN guruh ID
- `SCHEDULE_HOUR` / `SCHEDULE_MINUTE` — default 8:00
- `TIMEZONE` — default `Asia/Tashkent`

## Server jadvali

### A) Ichki APScheduler

```bat
python main.py schedule
```

Jarayon doimiy ishlashi kerak (systemd / NSSM / Task Scheduler orqali).

### B) Tashqi cron / Task Scheduler

Har kuni 08:00 Toshkent:

```bat
cd /d "D:\ijaraAi xabarlar\ijaraai"
.venv\Scripts\python.exe main.py send
```

## Testlar

```bat
python -m unittest discover -s tests -v
```

## Izohlar

- Bir kunlik hisobot qayta yuborilmaydi (`data/sent_state.json`).
- Qisman yuborishda tasdiqlangan qismlar saqlanadi.
- Ob-havo yoki USD olinmasa, guruhga faqat qisqa “hozircha mavjud emas” qatori chiqadi.
