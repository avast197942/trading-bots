# ForexBot grubu: konu (Topics) kurulumu

Bu kurulum ForexBot grubunda üç konu açar ve botları bu konulara göre yönlendirir.

| Konu | İçerik | Kim SS atar | Bot mesajı |
|------|--------|-------------|------------|
| 📰 Haberler | Yalnızca haberler | — | Korumasız |
| 📊 İşlem Analizi | Sinyaller, kâğıt işlemler, 2 saatlik seviye raporu, sentiment raporu, kurucunun SS analizleri | Yalnızca kurucu | **Korumalı** (iletilemez, kaydedilemez) |
| 💬 Sohbet | Sohbet ve analiz talepleri | Herkes (üye başına günde 10 analiz) | Korumasız |

- Kurucu kimliği `KURUCU_ID` değişkeninden alınır. Bu değişken yoksa `FOREXBOT_YETKILI_ID` içindeki ilk kimlik kullanılır. Anonim yönetici olarak atılan SS de kurucu sayılır; bunu kapatmak için `KONU_ANONIM_KURUCU=0` yazın.
- Üye, Sohbet dışındaki bir konuya SS atarsa SS silinir. Üyeye 6 saatte bir kez "Sohbet'e atın" notu gider. Kurucunun SS'i silinmez, yalnızca not düşülür.
- Özel sohbet ve başka gruplar eskisi gibi çalışır. `state\konular.json` yoksa hiçbir davranış değişmez.
- Korumalı mesajlar iletilemez ve kaydedilemez. Ekran görüntüsünü ise Telegram yalnızca bazı istemcilerde (çoğunlukla mobil) engeller.

## Telegram'da yapılacaklar (bir kez)

1. ForexBot grubunda Konular (Topics) açık olmalı.
2. @avast1979bot yönetici olmalı ve şu yetkileri almalı: **Konuları yönet**, **Mesajları sil**, **Mesajları sabitle**.

## Kurulum (masa klasöründe, PowerShell)

```powershell
cd C:\Users\ad\kaya\masa
$b='https://raw.githubusercontent.com/avast197942/trading-bots/main/forexbot/'
foreach($f in 'telegram_konular.py','kurulum_konular.py','yama_konular.py'){ Invoke-WebRequest -UseBasicParsing ($b+$f) -OutFile $f }
uv run --python 3.11 python yama_konular.py --deneme      # ne değişeceğini gösterir
uv run --python 3.11 python yama_konular.py               # kancaları ekler, yedek: yedek-konular-<zaman>\
uv run --python 3.11 python kurulum_konular.py --deneme   # yetki ve grup kontrolü
uv run --python 3.11 python kurulum_konular.py --sabitle  # 3 konuyu açar, kimlikleri state\konular.json'a yazar
```

Sonra dinleyicileri yeniden başlatın: `grafik_ss_telegram` ve `islem_kontrol_telegram` python süreçlerini durdurun, döngü 20 saniye içinde yeniden başlatır.

Son olarak GitHub'da sentiment raporunu İşlem Analizi'ne yönlendirin. Bunun için depoya bir secret ekleyin. Değeri, kurulum çıktısındaki `TELEGRAM_THREAD_ID` değeridir:

`gh secret set TELEGRAM_THREAD_ID -R avast197942/trading-bots -b <kimlik>`

### Notlar

- Haberler ve İşlem Analizi konuları kapalı açılır, yani bu konulara yalnızca yöneticiler yazabilir. Açık kalmalarını isterseniz kurulumu `--acik-birak` ile çalıştırın.
- Konuları elle açtıysanız kimlikleri şöyle kaydedin: `python kurulum_konular.py --elle haberler=12 islem_analizi=14 sohbet=16`. Kimlik, konu bağlantısındaki son sayıdır.
- Haber gönderen kod `M.tg_send(metin, "levels", konu="haberler")` ya da `telegram_konular.send_to_topic("haberler", metin)` kullanır. Dosya adında `haber` veya `news` geçen betikler kendiliğinden Haberler konusuna gider.
- Test (çevrimdışı, gönderim yok): `python -m unittest testler.test_konular -v`

## Haber akışı ve otomatik temizlik

- `yama_konular.py` ayrıca `masa_news.py` içindeki haber gönderimlerini Haberler konusuna yönlendirir (`konu="haberler"`).
- Haberler konusuna giden her mesajın kimliği `state\konular_giden.jsonl` dosyasına yazılır. Bot, kendi mesajlarını 47 saat sonra siler (Telegram, botun 48 saatten eski mesajı silmesine izin vermez). Süre `KONU_HABER_SAAT` ile değişir.
- Silme işi saatlik zamanlanmış görevdir (kullanıcı hesabıyla):
  `schtasks /create /f /tn "ForexBot Konu Temizle" /sc hourly /mo 1 /tr "C:\Users\ad\kaya\masa\konu_temizle.cmd"`
- Elle deneme: `python telegram_konular.py --temizle --deneme` (silmez, sadece sayar).
- Sohbet ve İşlem Analizi'ne dokunulmaz. İşlem Analizi için 1 hafta temizliği bot ile yapılamaz; ayrı karar bekliyor.
- Grup ve kurucu kimliği ortam değişkeni yoksa şuradan alınır: `TELEGRAM_CHAT_ID` ve `state\akis_ayar.json` içindeki `yetkili` (ilk kimlik).

## Geri alma

```powershell
uv run --python 3.11 python yama_konular.py --geri-al   # yamalı dosyaları en son yedekten geri yükler
Remove-Item state\konular.json                          # konu yönlendirmesi kapanır, her şey eski davranışa döner
gh secret delete TELEGRAM_THREAD_ID -R avast197942/trading-bots
```

Dinleyicileri yeniden başlatın. Konuları Telegram'dan silmek isteğe bağlıdır.
