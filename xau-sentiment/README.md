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

## Veri kaynakları (elle giriş gerekmez)

- **Genel oran (XAUUSD, NAS100):** FXSSI current-ratios, canlı (ortalama + firma bazında). tradersentiments.com Vercel bot doğrulaması (429) arkasında olduğu için otomatik çekilemez; `sentiment_xau.py` / `sentiment_nas.py` değerleri yalnızca FXSSI alınamazsa «YEDEK, canlı alınamadı - ESKİ» etiketiyle kullanılır.
- **OANDA Position Book bölgeleri:** FXSSI OANDA «deneme ucu» (`c.fxssi.com/api/order-book`), token gerektirmez; veri ~2 gün gecikmelidir (raporda saat olarak yazılır). Bölgeler fiyat ±%5 içinde kayan pencerelerle (fiyatın %0,5'i genişliğinde) otomatik türetilir. Canlı alınamazsa sabit modül verisi «YEDEK» etiketiyle gösterilir. İsteğe bağlı ek: SS botuna «oanda» başlığıyla OANDA Position Book ekran görüntüsü; ekran görüntüsü kaydı FXSSI verisinden daha yeniyse o kullanılır.
- **Titan FX:** XAUUSD için canlı. NAS100 için ücretsiz veri yok (not düşülür).
- **VIX:** CBOE canlı; alınamazsa modüldeki değer.
- `manual_input.json` zorunlu değildir; yalnızca son çare ve grafikteki «Masa havuzu» bantları içindir.

## NAS100 (ayrıntı)

Raporun sonunda NAS100 bölümü vardır: canlı FXSSI genel oranı, kontrarian yorum, VIX uyarısı. Titan FX için ücretsiz NAS100 verisi yoktur, yalnızca not düşülür. OANDA fiyatı ücretsiz kaynaklarda olmadığından fiyat CME NQ vadelisinden gelir.

NAS100 grafiği (`nas100_zones.png`) zon varsa üretilir. Öncelik: canlı FXSSI defteri (ya da daha yeni SS kaydı) → `manual_input.json` > `NAS100.oanda_position_book` → `sentiment_nas.py` zonları (yalnızca «YEDEK»).

### SS (ekran görüntüsü) ile zon güncelleme (kullanıcının bilgisayarındaki SS botu)

OANDA Position Book ekran görüntüsünü başlığa **oanda** yazarak gönderin. Bot görüntüyü ücretsiz Gemini ile okur, zonları `state/oanda_zones.json` dosyasına zaman damgasıyla kaydeder; sonraki XAUUSD/NAS100 SS blokları bu zonları kullanır. Okuma başarısızsa normal analiz çalışır. Elle: `python forexbot/sentiment_zonlar.py set NAS100 --fiyat 26850 --short 26800-26900:30 --long 26600-26650:40` ve `show`.
