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
| `dunya_takvim.py`, `dunya_takvim_pdf.py` | 🌍 Dünya Ekonomik Takvim konusu: tüm dünyanın 3★/2★ verileri, beklentilerin 5 ücretsiz kaynaktan çapraz teyidi (2★ ≥2, 3★ ≥3 kaynak), Ons/EURUSD/USDJPY/US100 senaryoları, kontrol ajanı oylaması (karar verici akis_birlestirici okur), veri sonrası sonuç ve 3★ günlerinde Long/Short likidite PDF'i. |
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

## 🌍 Dünya Ekonomik Takvim konusu (13.12.2026)

ForexBot grubunda ayrı bir konu sayfası ("🌍 Dünya Ekonomik Takvim"). Bot konuyu ilk çalışmada kendisi açar (createForumTopic), kimliği
state/konular.json -> konular.dunya_takvim içine yazar ve konuyu kapatır (yalnız yöneticiler yazar). Haber akışı bu konuya gitmez.

- Kaynaklar (ücretsiz, anahtarsız): ForexFactory (JSON/XML), FXStreet takvim API, FXEmpire takvim API, Nasdaq ekonomik takvim API,
  Myfxbook takvim RSS. Investing.com, Myfxbook sayfası, Babypips 403 (bot koruması); TradingEconomics misafir hesabı kapandı.
- Teyit: 2★ için en az 2, 3★ için en az 3 kaynakta beklenti. Az ise "⚠️ teyit yetersiz (N kaynak)"; kaynaklar farklıysa "⚠️ farklı".
  Rakam uydurulmaz: beklenti yalnız kaynaklardaki değerlerin ortancasıdır.
- 🎯 Doğrudan etki: USD -> Ons, EURUSD, USDJPY, US100; EUR -> EURUSD; JPY -> USDJPY.
- Senaryolar: beklentiye uygun / yüksek / düşük / sabit kalırsa -> yükseliş / düşüş / nötr + Long / Short / İşlem yok.
  Kurallar kodda YON_KURALLARI metninde (para birimi gücü, getiri, risk iştahı).
- Kontrol ajanları: akış ajanı (akis_fx / akis_emtia / akis_endeks), bağlam ajanı (akis_baglam), faiz ajanı (faiz_bot), rejim
  beklenti yönünü oylar. Sonuç state/dunya_takvim_karar.json; karar verici akis_birlestirici.py bunu bilgi satırı olarak gösterir.
  Mevcut 3★ işlem kuralları değişmedi.
- PDF: 3★ günlerinde etkilenen enstrümanlar için yalnız Long / Short likidite (iğne) bölgeleri (FXSSI OANDA defteri + Titan FX). Veri yoksa "veri yok".
- Zamanlama: dunya_takvim.py --oto 15 dk'da bir: hafta içi 08:30 günlük, pazartesi 08:00 haftalık, 3★ 🎯 veriden 45-75 dk önce
  güncelleme + PDF, açıklandıktan 5-120 dk sonra sonuç (ilk piyasa tepkisi dahil).
- Deneme (Telegram'a göndermez): python dunya_takvim.py --dry-run --gunluk --cikti ornek/ ; python dunya_takvim.py --kaynak-test
- Test: python -m unittest testler.test_dunya_takvim -v
