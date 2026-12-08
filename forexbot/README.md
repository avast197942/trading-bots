# ForexBot

Telegram için kural bazlı piyasa seviyesi ve grafik analizi botu. Parite, emtia, endeks ve kripto için günlük/haftalık destek-direnç, likidite havuzları, olası iğne seviyeleri, para akışı yönü, 3★ ekonomik takvim ve faiz bilgisini bir araya getirir. Yapay zekâ yalnızca kısa bir yorum paragrafı yazar; seviyeler ve işlem planı koddan hesaplanır.

> **Yatırım tavsiyesi değildir.** Bu yazılım araştırma ve kâğıt işlem amaçlıdır. Üretilen seviyeler, giriş/SL/TP ve iğne bölgeleri kural bazlı ve tahminidir. Hiçbir borsaya emir göndermez. Kullanımdan doğan sorumluluk kullanıcıya aittir.

## Ne yapar?

| Modül | Görev |
|-------|-------|
| `forexbot.py` | Her 2 saatte bir kanala kısa seviye + gösterge raporu gönderir (TSİ 10–22, hafta sonu yalnız BTC). |
| `grafik_ss_telegram.py` | Telegram'dan atılan grafik ekran görüntüsünü okur ve tam analiz döner. Fotoğraf altına `30m`/`2h`, `4h`, `1D` yazılırsa o zaman dilimine göre analiz eder; yazılmazsa görseldeki zaman dilimi kullanılır. |
| `islem_kontrol_telegram.py` | Ana grupta "bu işlem nasıl" başlığıyla atılan grafiği analiz eden ikinci dinleyici (isteğe bağlı). |
| `islem_kontrol.py` | Görsel okuma, günlük teknik veriler ve işlem kontrol raporu. |
| `akis_islem.py`, `akis_lib.py`, `akis_birlestirici.py` | Para akışı, iğne seviyeleri, işlem planı, takvim ve faiz eki. |
| `grafik_tf.py` | Seçilen zaman diliminde yapı (BOS/CHoCH), EMA/RSI/MACD/ATR, likidite havuzları. |
| `masa_lib.py`, `masa_ind.py`, `masa_net.py`, `masa_report.py` | Veri (Yahoo, Hyperliquid, ForexFactory), göstergeler, ağ ve rapor yardımcıları. |
| `sentiment_xau.py` | XAUUSD retail long/short yoğunlaşma (OANDA/Titan FX fiyat seviyeleri + aggregate %), VIX eşik uyarısı. |
| `sentiment_nas.py` | NAS100/US100 retail long/short yoğunlaşma (aggregate % + OANDA/Titan FX notları). SS analizinde de kullanılır. |
| `heatmap_coinfuty.py` | Coinfuty US100 / XAU liquidation heatmap yardımcısı (ücretsiz, login yok). |
| `heatmap_pumpglass.py` | PumpGlass QQQUSDT / XAUUSDT liquidation heatmap yardımcısı (liquidation + order book + whale entry). Ücretsiz, login yok. |
| `heatmap_coinperps.py` | Coinperps XAU liquidation heatmap yardımcısı (Binance+Bybit+OKX). Ücretsiz, login yok. |
| `heatmap_aggregator.py` | PumpGlass + Coinperps + Coinfuty + mevcut kaynaklardan ortalama Long/Short ve 1D/4H muhtemel iğne tahmini. |
| `free_llm.py` | Ücretsiz modeller arasında sıralı yedekli yorum üretimi (Gemini, OpenRouter, Groq, yerel LiteLLM). |

Veri kaynakları ücretsizdir. Alınamayan veri uydurulmaz, "alınamadı" yazılır. Saatler Türkiye saatidir (TSİ, Europe/Istanbul).

## Kurulum

Python 3.11 veya üstü gerekir. Çekirdek kod yalnızca standart kütüphaneyi kullanır.

```bash
git clone <depo-adresi> forexbot
cd forexbot
python -m pip install -r requirements.txt   # tzdata, truststore, certifi (isteğe bağlı)
cp .env.example .env                         # doldurun; .env depoya eklenmez
set -a; source .env; set +a                  # Windows'ta: setx DEGISKEN "deger"
```

Önce güvenli deneme (Telegram'a hiçbir şey göndermez):

```bash
python forexbot.py --dry-run
python grafik_ss_telegram.py --test-foto resim.png --not "4h"
```

Gerçek çalıştırma:

```bash
python forexbot.py            # slot başına bir kez gönderir; zamanlayıcı ile her 30 dk çağırın
python grafik_ss_telegram.py  # grafik dinleyicisi (sürekli çalışır)
```

Zamanlama için cron (Linux) veya Görev Zamanlayıcı (Windows) kullanın. `forexbot.py` kendi içinde slot kontrolü yapar, sık çağrılması mesajı tekrarlamaz.

## Ortam değişkenleri

Tam liste `.env.example` içindedir. Değerleri asla depoya, ekran görüntüsüne veya günlüklere yazmayın.

| Değişken | Açıklama |
|----------|----------|
| `TELEGRAM_BOT_TOKEN` | ForexBot kanal botu anahtarı (BotFather). |
| `MAIN_TELEGRAM_BOT_TOKEN` | Ana grup botu anahtarı (isteğe bağlı). |
| `FOREXBOT_KANAL_ID` | ForexBot kanal / süper grup kimliği. |
| `FOREXBOT_ANA_GRUP_ID` | Ana grup kimliği (isteğe bağlı). |
| `FOREXBOT_YETKILI_ID` | Yetkili kullanıcı kimlikleri, virgülle ayrılmış. Boşsa yalnızca grup yöneticileri analiz isteyebilir. |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `LITELLM_MASTER_KEY` | Ücretsiz yapay zekâ sağlayıcıları; hepsi isteğe bağlı. Görsel okuma için `GEMINI_API_KEY` (veya yerel LiteLLM) gerekir. |
| `MASA_HOME` | Çalışma klasörü; `state/` burada oluşur. |
| `MASA_DRYRUN=1` | Mesajı yazdırır, göndermez. |

Windows'ta kod, ortamda bulamadığı anahtarları kullanıcı ortam değişkenlerinden (kayıt defteri `HKCU\Environment`) okur.

## Güvenlik notları

- Bot anahtarları yalnızca ortam değişkenlerinde tutulur; kodda anahtar veya kimlik yoktur.
- `.env`, `state/` ve `logs/` `.gitignore` ile dışarıda bırakılmıştır.
- Anahtarlar günlüklerde `redact` ile maskelenir.
- Bir anahtar yanlışlıkla paylaşılırsa BotFather'dan hemen yenileyin.

## Sınırlar

- Altın ve US100 vadeli fiyattır; spot/nakit fiyattan farklı olabilir.
- Yahoo, Hyperliquid veya ForexFactory erişilemezse ilgili satır "alınamadı" olur.
- Görselden okunan veriler hata içerebilir; analizden önce grafiği kontrol edin.
