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
| [`forexbot/`](forexbot/) | Yerel, sırları ayıklanmış kopya. GitHub'daki [forexbot](https://github.com/avast197942/forexbot) deposu boştu; buraya o boş depodan kod alınamadı. | Kural bazlı piyasa seviyesi ve grafik analizi Telegram botu |
| [`hyperliquid/`](hyperliquid/) | Yerel masa notları (kimlikler ve sırlar olmadan) | Hyperliquid araştırma masası yapılandırması ve çalışma kuralları |

Hyperliquid tarafındaki **çerçeve kodu** (HyperGrok Trading Desk, Galleon Labs, MIT)
bu depoya kopyalanmamıştır. Atıf ve kurulum kaynağı: [hyperliquid/README.md](hyperliquid/README.md).

Eski depolar (`telegram-seviyeler`, boş `forexbot`) silinmedi ve arşivlenmedi.

## Kurulum

Her alt projenin kendi README dosyasına bakın. Gizli bilgiler (Telegram bot jetonu,
sohbet kimliği, yapay zekâ anahtarları, cüzdan sırları) yalnızca ortam değişkenlerinde
veya yerel `.env` dosyasında tutulur; depoya eklenmez. Örnek için `forexbot/.env.example`
dosyasına bakın.

## Lisans

- `telegram-seviyeler/` ve `forexbot/` bu hesabın kendi çalışmalarıdır; ayrı bir lisans
  dosyası yoksa tüm hakları saklıdır.
- HyperGrok çerçevesi MIT lisanslıdır ve resmi deposunda durur. Bu monorepodaki
  `hyperliquid/` klasörü yalnızca atıf ve masa notları içerir.
