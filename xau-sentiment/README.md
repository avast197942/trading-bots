# XAUUSD / EURUSD / NAS100 retail pozisyonlanma raporu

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

## NAS100

Raporun sonunda NAS100 bölümü vardır: genel oran (`forexbot/sentiment_nas.py`, 12 saatten eskiyse «eski» uyarısı + FXSSI canlı ortalama), kontrarian yorum, VIX uyarısı. Titan FX için ücretsiz NAS100 verisi yoktur (API yalnızca USDJPY/EURUSD/XAUUSD), bu yüzden yalnızca not düşülür. OANDA fiyatı ücretsiz kaynaklarda olmadığından fiyat CME NQ vadelisinden gelir.

OANDA Position Book zonları yalnızca varsa gösterilir ve grafik (`nas100_zones.png`) yalnızca o zaman üretilir. Öncelik: `manual_input.json` > `NAS100.oanda_position_book` → yerel `state/oanda_zones.json` (SS botu yazar; Actions bu dosyayı görmez) → `sentiment_nas.py` zonları (doluysa).

### SS (ekran görüntüsü) ile zon güncelleme (kullanıcının bilgisayarındaki SS botu)

OANDA Position Book ekran görüntüsünü başlığa **oanda** yazarak gönderin. Bot görüntüyü ücretsiz Gemini ile okur, zonları `state/oanda_zones.json` dosyasına zaman damgasıyla kaydeder; sonraki XAUUSD/NAS100 SS blokları bu zonları kullanır. Okuma başarısızsa normal analiz çalışır. Elle: `python forexbot/sentiment_zonlar.py set NAS100 --fiyat 26850 --short 26800-26900:30 --long 26600-26650:40` ve `show`.
