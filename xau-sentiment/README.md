# XAUUSD / EURUSD retail pozisyonlanma raporu

Kağıt işlem / araştırma amaçlıdır, **yatırım tavsiyesi değildir**.

Telegram'a grafik (OANDA long/short yoğunlaşma) ve kısa metin raporu gönderir. Kotadan bağımsız çalışır: GitHub Actions, TSİ 01:00 (günlük mum açılışı), 05:00, 09:00, 13:00, 17:00 ve 21:00.

## Yerel deneme (Telegram'a göndermez)

```bash
cd xau-sentiment
python3 -m pip install -r requirements.txt
python3 trading_report.py --manual manual_input.json --chart xauusd_zones.png --out report.txt
```

OANDA fiyat seviyeleri ve «Masa havuzu» bantları `manual_input.json` veya `forexbot/sentiment_xau.py` içinden okunur. Canlı kaynak (Titan FX, CBOE VIX, FXSSI, fiyat) ulaşılmazsa o bölüm atlanır, rapor yine üretilir.

## Telegram'a gönderme

Ortam değişkenleri (repoya yazılmaz):

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

```bash
python3 trading_report.py --manual manual_input.json --chart xauusd_zones.png --send
```

İş akışı: `.github/workflows/xau-sentiment.yml`. Secret adları seviye botuyla aynıdır.
