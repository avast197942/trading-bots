# 📈 İşlem Kontrol Botu (ücretsiz, PC'de çalışır)

İşlem ekran görüntünüzü (veya yazdığınız işlemi) kontrol eder ve Türkçe yanıt verir:
**öneri** (AL/SAT · UYGUNDUR · BEKLE · UYGUN DEĞİLDİR), **risk seviyesi** (düşük/orta/yüksek/çok yüksek), **günlük ve haftalık destek-direnç**,
**muhtemel iğne seviyeleri** (arkasındaki likidite havuzuyla), **DXY durumu** (teyit/çelişki), gösterge kontrol listesi
(PA, SMC, Fibonacci, Gann, MACD, RSI, EMA/MA, Bollinger, Ichimoku, ADX), risk/getiri ve SL'nin iğneye açık olup olmadığı.
Her parite/enstrüman olur (forex, altın/gümüş, endeksler, petrol, kripto, hisse/BIST). Ana karar çerçevesi **günlük (1G)**, bağlam haftalık.

**Rakamlar uydurulmaz:** tüm seviye/gösterge değerleri Yahoo günlük+haftalık mumlarından kodla hesaplanır. Resim yalnızca işlemi (enstrüman, yön, giriş, SL, TP) okumak içindir (ücretsiz Gemini).
Veri alınamazsa bot bunu açıkça yazar ve "yalnızca görüntüye dayalı yorum" der. Borsaya emir göndermez. Grok kotası/para harcamaz.

## Nasıl kullanılır
**Telegram (@Forexbizimisimizbot):**
1. Özel sohbet: bota bir kez /start yazın, sonra ekran görüntüsünü atın (başlık şart değil). Yalnızca FoReX Bizim İşimiz grubu üyeleri kullanabilir.
2. Grup (FoReX Bizim İşimiz): resmi **"bu işlem nasıl"** başlığıyla atın (veya @Forexbizimisimizbot yazın, veya botun bir mesajına yanıt olarak atın). Bot, resmin altına yanıt verir.
   *Not:* Telegram gizlilik modu yüzünden bot grupta başlıksız resimleri görmez. Botu grupta **yönetici** yaparsanız "bu işlem nasıl" başlığı yeter.
3. Metinle: `/islem XAUUSD long giriş 3750 sl 3730 tp 3800`
**Open WebUI:** http://127.0.0.1:8080 → model olarak **📈 İşlem Kontrol Botu** → resmi yapıştırın → "bu işlem nasıl".

## Kurulum dosyaları (hepsi kurulu)
- `islem_kontrol.py` çekirdek · `islem_kontrol_telegram.py` dinleyici · `islem_kontrol_araci.py` Open WebUI aracı
- Görev: **Islem Kontrol Botu** (oturum açılınca başlar, 15 dk'da canlılık kontrolü, çökerse yeniden başlar; ~35 MB RAM). Kur/kaldır: `islem_kontrol_gorev_kur.ps1 [-Kaldir]`
- Open WebUI ajanı: `islem_kontrol_ajan_kur.py [--remove]` (önce webui.db yedeği alır)
- Elle deneme (Telegram'a göndermez): `uv run --python 3.11 --no-project --with tzdata islem_kontrol.py --foto ornek\ornek_xauusd_long.png --not "bu işlem nasıl"`
  veya `islem_kontrol_telegram.py --test-foto resim.png --dry-run`; metinle: `--sembol EURUSD --yon short --giris 1.0990 --sl 1.1040 --tp 1.09`
- Kayıtlar: `islem_kontrol.log`, `state\islem_kontrol_gecmis.jsonl`. Yetki ekleme: `state\islem_izinli.txt` (satır başına bir Telegram kimliği).

## Sınırlar
- Ücretsiz Yahoo verisi gecikmeli/vadeli olabilir (altın için GC=F vadeli kontrat; grafik fiyatı okunursa seviyeler ona göre kaydırılır). Kaynak sorun çıkarırsa bot "veri alınamadı" der.
- Görüntü okuma hata yapabilir: bot okuduğu işlemi yanıtın başında yazar, yanlışsa metinle düzeltin. Fiyat ölçeği veriyle uyuşmazsa (>%15) değerlendirme yapmaz.
- Günlük 80 analiz sınırı (ücretsiz Gemini kotasını korumak için). Bir analiz ~30-60 sn sürer.
- Araştırma amaçlıdır, yatırım tavsiyesi değildir; karar ve risk size aittir.
