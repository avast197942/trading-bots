# trading-bots

Mehmet Ünver'in araştırma amaçlı trading araçlarını tek yerde toplayan monorepo.

> **Yatırım tavsiyesi değildir.** Bu depodaki yazılımlar ve notlar yalnızca araştırma
> amaçlıdır. Otomatik işlem yoktur; hiçbir borsaya emir gönderilmez. Üretilen
> seviyeler, giriş / SL / TP ve öneriler kural bazlı veya araştırma niteliğindedir.
> Kullanımdan doğan sorumluluk kullanıcıya aittir.

## İçerik

| Klasör | Kaynak | Ne |
|--------|--------|----|
| [`telegram-seviyeler/`](telegram-seviyeler/) | [avast197942/telegram-seviyeler](https://github.com/avast197942/telegram-seviyeler) (git geçmişi korundu) | Python Telegram seviye botu |
| [`forexbot/`](forexbot/) | Yerel, sırları ayıklanmış kopya. GitHub'daki [forexbot](https://github.com/avast197942/forexbot) deposu boştu; buraya o boş depodan kod alınamadı. | Kural bazlı piyasa seviyesi ve grafik analizi Telegram botu + Setup Tarayıcı |
| [`hyperliquid/`](hyperliquid/) | Yerel masa notları (kimlikler ve sırlar olmadan) | Hyperliquid araştırma masası yapılandırması ve çalışma kuralları |

Hyperliquid tarafındaki **çerçeve kodu** (HyperGrok Trading Desk, Galleon Labs, MIT)
bu depoya kopyalanmamıştır. Atıf ve kurulum kaynağı: [hyperliquid/README.md](hyperliquid/README.md).

Eski depolar (`telegram-seviyeler`, boş `forexbot`) silinmedi ve arşivlenmedi.

## Kurulum

Her alt projenin kendi README dosyasına bakın. Gizli bilgiler (Telegram bot jetonu,
sohbet kimliği, yapay zekâ anahtarları, cüzdan sırları) yalnızca ortam değişkenlerinde
veya yerel `.env` dosyasında tutulur; depoya eklenmez. Örnek için `forexbot/.env.example`
dosyasına bakın.

## Setup Tarayıcı

`forexbot/setup_tarayici.py` çoklu zaman dilimli (1D / 2H / 30dk + haftalık) skorlama ile setup tarar ve yüksek skorlu (varsayılan ≥75) sinyalleri Telegram'a gönderir.

### Özellikler
- 7 sembol: USDJPY, XAUUSD, EURUSD, CADCHF, AUDCAD, US100, GER40
- Destek/Direnç yakınlığı, iğne (likidite) bölgeleri, 3TF uyumu, RSI/yapı, R:R, haftalık seviyeler
- DXY korelasyon teyidi / çelişkisi
- Para Akışı (Smart Money Flow) bonusu: Net Likidite, COT Commercials, Retail Contrarian (TitanFX), VIX
- Session çarpanı (Londra/NY/Tokyo saatleri)
- Ekonomik takvim risk penceresi (3★ veri ±30 dk)
- Tekrar engeli ve güncelleme (mesaj edit)

### Çalıştırma
```bash
cd forexbot
# Ortam değişkenlerini yükle (.env veya sistem)
export TELEGRAM_BOT_TOKEN=...
export FOREXBOT_KANAL_ID=...
export SETUP_CHAT_ID=...   # thread/topic id (isteğe bağlı)
export MASA_HOME=.         # state/ burada oluşur

# Tek seferlik tarama (dry-run önerilir)
python setup_tarayici.py --dry-run

# Belirli sembol
python setup_tarayici.py --sembol XAUUSD

# Cron / Task Scheduler örneği (her 15 dk)
# */15 * * * * cd /path/to/forexbot && python setup_tarayici.py
```

### Ortam değişkenleri (ek)
- `SETUP_SKOR_ESIK=75` (minimum session skor)
- `SETUP_TARAMA_DK=15`
- `SETUP_GUNCELLEME_SAAT=4` (bu saatten kısa sürede aynı sembol için mesaj edit)
- `SETUP_TEKRAR_ENGEL_SAAT=2`
- `MASA_DRYRUN=1` (Telegram'a gönderme, sadece log)

### State dosyaları (para akışı için)
- `state/faiz.json` → `likidite` altında `walcl`, `tga`, `rrp` ve `net_degisim_5g`
- `state/cot_son.json` → sembol kodları (XAU, EUR, JPY, CAD, AUD) altında `seri` listesi (`net` alanı)

Bunlar başka bir süreçle üretilmezse para akışı skoru nötr kalır (diğer kriterler çalışır).

### Notlar
- Otomatik emir yoktur; yalnızca araştırma amaçlı sinyal üretir.
- Yahoo Finance ve TitanFX kaynakları best-effort'tur; rate limit ve geçici hatalar cache ile yönetilir.
- 2H barları 1H'leri çiftleyerek üretir (eksik bar durumunda dikkat).

## Lisans

MIT License. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

- `telegram-seviyeler/` ve `forexbot/` bu hesabın kendi çalışmalarıdır.
- HyperGrok çerçevesi MIT lisanslıdır ve resmi deposunda durur. Bu monorepodaki
  `hyperliquid/` klasörü yalnızca atıf ve masa notları içerir.
