# Masa – PC (DESKTOP-DH2G64F) ücretsiz botlar (Grok kotası 0)
Kopyala: bu klasörün tamamı -> C:\Users\ad\kaya\masa\ ; ../veri_takip.py (haber bloğu çıkarıldı) -> C:\Users\ad\kaya\veri_takip.py ; ../litellm.yaml -> C:\Users\ad\kaya\litellm.yaml (LiteLLM'i yeniden başlat; gemini-2.5-* modelleri emekli oldu).
Kullanıcı ortam değişkenleri (setx, değer dosyada tutulmaz): TELEGRAM_BOT_TOKEN (levels2 kanalı -1004294339593), MAIN_TELEGRAM_BOT_TOKEN (ana grup -1002497758371), LITELLM_MASTER_KEY, GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY.
Kurulum: install_masa.cmd (7 görev). Kaldırma: install_masa.cmd remove. Elle test: masa_run.cmd masa_move --dry-run  (--dry-run Telegram'a göndermez).
Görevler: Haber 2dk (schtasks 'Masa Haber 5dk', 2 dakikada bir, masa_news --always; gün boyu, yalnız ana grup FoReX Bizim İşimiz -1002497758371; levels2'ye gitmez), Veri Notları (5dk), Hareket (5dk, ≥%2), Alarm (5dk), Sabah Listesi (15dk, hafta içi 09:00-12:00 arası, günde 1), Forexbot (30dk, levels2 kanalı), Tutarlilik (her gün 23:15).
Haber akışı ilk kurulumda eski haberleri basmasın diye: masa_run.cmd masa_news --seed (bir kez).
Loglar: kaya\masa\logs\*.out ve masa.log. LLM hepsi çökerse yalnız-veri (facts-only) metin gider; sayıları LLM yazamaz (sayı koruması).
Gün sonu tutarlılık (Masa Tutarlilik, her gün 23:15 TSİ): botlar çağrılarını state\journal.jsonl'e yazar (forexbot, masa_sabah, masa_move, masa_data, ../saatlik_rapor.py); masa_tutarlilik.py bunları aynı günün 5dk/30dk fiyatıyla karşılaştırır (bölge dokunuşu, giriş dolumu, TP1/TP2/SL sırası, yön isabeti, dönüş/çelişki), state\tutarlilik.json'a 7/30 günlük skor yazar, her bota kendi kanalına kısa Türkçe özet gönderir. Elle test: masa_run.cmd masa_tutarlilik --dry-run [--reconstruct] [--date YYYY-MM-DD] [--no-llm]  |  masa_run.cmd masa_tutarlilik --selftest
DXY (günlük, bağlam; işlem önerilmez): her işlem/seviye mesajında bir 'DXY:' satırı (kapanış, günlük %, durum güçleniyor/zayıflıyor/yatay, EMA20/50/200, RSI14, pivot ve en yakın S/R). Kaynak: Yahoo DX-Y.NYB, yoksa ICE ^NYICDX, yoksa yakın vadeli ICE vadeli, yoksa majörlerden hesaplanan sepet. XAUUSD ve EURUSD DXY ile ters, US100 ve BTC çoğunlukla ters; güçlü çelişkide kod kararı BEKLE'ye çeker ve 'DXY teyit ediyor / DXY çelişiyor' yazar. Tutarlılık günlüğü her çağrıda DXY durumunu kaydeder.
Haber teyit etiketi (sıfır yapay zekâ, ek istek veya ücretli servis yok): her başlığın yanında '✅ teyitli (n kaynak)', '🏛 resmi kaynak' (Fed / ECB / ABD Hazinesi) veya '⚠️ teyitsiz (tek kaynak)' yazılır. 'iddia', 'kaynaklara göre', 'reportedly', 'sources say' gibi söylenti dili '⚠️ teyitsiz (söylenti)' olur. Aynı haber 24 saat içinde başka bağımsız kaynakta (veya resmî kaynakta) görünürse, daha önce tek kaynaklı giden önemli (🔴) habere yanıt olarak '✅ Teyit edildi' mesajı düşer. state\news.json hem eski (unix sayacı) hem yeni (başlık/kaynak/message_id) kayıtlarla çalışır; görev tanımı değişmez. Teyit güncellemesi için PC'ye masa_news.py ve masa_lib.py yeter (masa_lib.py Telegram gönderiminde reply_to ve message_id döndürür). Elle test: masa_run.cmd masa_news --always --dry-run  |  uv run --python 3.11 --no-project test_masa_news.py

📈 İşlem Kontrol Botu (ekran görüntüsü / işlem kontrolü, Telegram + Open WebUI): ayrıntı islem_kontrol_README.md
Yön isabeti (19.11 eklendi): masa_tutarlilik her bot/sinyal için ilk 4 saat + gün sonu DOĞRU/YANLIŞ, BEKLE için kaçırılan hareket, hatalı yön listesi + olası neden (DXY ters, 3★ veri, skor eşikte...), bugün/7g/30g yön %'si verir; mesaj iki parçadır (seviye+tutarlılık, 🧭 YÖN İSABETİ). Geriye dönük skor: masa_run.cmd masa_tutarlilik --no-send --date YYYY-MM-DD (göndermez).
Beklenen yön notu (19.11): masa_yon.py, 'Masa Beklenen Yon' görevi, her sabah 10:00 TSİ (15 dk arayla 11:00'e kadar yakalar, günde bir kez) -> ana grup. Günlük+haftalık D/R dahil oylama, LLM yok. Hafta sonu yalnız BTC. Elle: masa_run.cmd masa_yon --dry-run [--debug]
Bot karnesi + sanal işlem defteri (19.11): masa_defter.py (sanal pozisyonlar, emir YOK, state/sanal_defter.json+csv; 23:15'te masa_tutarlilik güncellar), masa_karne.py (haftalık karne, görev 'Masa Haftalik Karne' cuma 23:30; günlük mesajda kısa defter+karne satırı; çelişkide 'öne çıkan görüş'). masa_yon.py artık günlüğe 'yon' kaydı yazar (tutarlılıkta 'Beklenen yön notu'). Elle: masa_run.cmd masa_karne --dry-run ; masa_run.cmd masa_defter --date YYYY-MM-DD --dry-run

## 📊 Grafik SS Analiz Botu (26.11.2026)
| Bot | Ne zaman | Ne yapar | Nerede |
|---|---|---|---|
| **Grafik SS Analiz Botu** ⭐ | Bilgisayar açılınca, sürekli açık (görev: "Grafik SS Analiz Botu") | Grafik ekran görüntüsünü (parite, emtia, endeks, kripto) analiz eder: para akışı, günlük D/R, PA (yapı, BOS/CHoCH, mum), EMA/RSI/MACD/ATR, likidite havuzları, iğne seviyeleri, takvim/faiz, yön-giriş-SL-TP-R:R | @avast1979bot (ForexBot yayın botu): **ForexBot grubu** (birincil, resme yanıt olarak) + özel sohbet (yedek) |
- Başlığa ufuk yazın: `2h` → 30m grafikle, `4h` → 4 saatlik, `1D` → günlük. Yazılmazsa görseldeki zaman dilimi kullanılır.
- Yetki: Mehmet Bey, akis_ayar "yetkili" listesi, state\islem_izinli.txt ve ForexBot grubu yöneticileri. Diğer üyelerin resimleri yok sayılır.
- Dosyalar: masa\grafik_ss_telegram.py, masa\grafik_tf.py, masa\grafik_ss_calistir.cmd, masa\grafik_ss_gizli.vbs. Log: masa\grafik_ss.log, masa\logs\grafik_ss_telegram.out. Heartbeat: masa\state\heartbeat_grafik_ss.txt.
- Kuru test: `uv run --python 3.11 --no-project --with tzdata grafik_ss_telegram.py --test-foto resim.png --not "4h"` (Telegram'a bir şey göndermez).
- Durdurmak: `schtasks /end /tn "Grafik SS Analiz Botu"` ve `schtasks /change /tn "Grafik SS Analiz Botu" /disable`. Yedek: C:\Users\ad\kaya\yedek_grafik_20261126\
- İşlem Kontrol Botu'ndan ayrı token kullanır; onun akışı değişmedi.

## 🧭 Ek botlar: senaryo, takvim uyarısı, COT, long/short yoğunlaşma (27.11.2026)
| Bot / ek | Ne zaman | Ne yapar | Nerede |
|---|---|---|---|
| **SS analizine ek blok** | Her grafik SS analizinde | Kontrol listesi (trend 1G + seçilen TF, D/R, EMA, hacim, mum), 2–3 senaryo (yüzde = skor tabanlı tahmin, tetik, hedef, **GEÇERSİZ KILMA** seviyesi), "Olay riski" (4 saat, ABD 3★), "COT durumu", long/short yoğunlaşma satırları + PNG grafik (analize yanıt olarak) | Grafik SS Analiz Botu ile aynı yer (ForexBot grubu + özel sohbet) |
| **Takvim uyarısı** | 5 dk'da bir kontrol (görev: "Masa Ek Takvim COT Yogunlasma") | Yüksek etkili ABD verisinden **60 ve 15 dk önce** kısa uyarı. Aynı saatteki veriler tek mesaj, günde en fazla 8, tekrar yok. Takvim: masa botlarının ortak FF önbelleği | ForexBot grubu |
| **COT haftalık** | **Cumartesi 09:00 TSİ**'den itibaren (Pzt 23:59'a kadar, saatte en fazla 1 CFTC sorgusu) | CFTC büyük spekülatör net pozisyonu + 3 yıllık COT endeksi; aşırı long/short uyarısı. CFTC tarihi değişmediyse ya da 10 günden eskiyse **göndermez** | ForexBot grubu |
| **Yoğunlaşma özet grafiği** | Hafta içi 09:05 TSİ (günlük), Pazar 20:00 TSİ (haftalık); günde 1 | Takip listesindeki 8 enstrüman (XAUUSD, XAGUSD, US100, EURUSD, GBPUSD, USDJPY, BTC, ETH) için tek PNG + kısa başlık | ForexBot grubu |
- Kaynaklar (ücretsiz): FX/altın/gümüş = OANDA pozisyon defteri (FXSSI, ~24 saat gecikmeli; altın/gümüş GC=F/SI=F vadeli ölçeğine çevrilir, çevrilemezse "SPOT ölçeğinde" yazar). BTC/ETH = Binance/Bybit açık pozisyondan **TAHMİN** (Coinglass anahtarı ve PROFESSIONAL plan varsa Coinglass haritası). US100 = yalnız masa iğne bölgesi. COT = CFTC. Takvim = ForexFactory (ortak önbellek).
- Coinglass: `COINGLASS_API_KEY` kullanıcı ortam değişkeni varsa plan kontrol edilir; anahtar hiçbir yere yazılmaz (redact listesinde). Anahtar yoksa sessizce tahmin kullanılır.
- Binance/Bybit erişilemezse bot kendi içinde DoH (Cloudflare/Google) ile çözer; sistem DNS'i değişmez.
- Dosyalar: masa\senaryo_lib.py, takvim_lib.py, cot_lib.py, yogunlasma_lib.py, ek_ortak.py, ek_dongu.py, ek_calistir.cmd, ek_gizli.vbs, ek_gorev_kur.ps1. Log: masa\ek_dongu.log, masa\logs\ek_dongu.out. Heartbeat: masa\state\heartbeat_ek_dongu.txt.
- Kuru test (göndermez): `ek_calistir.cmd --dry-run --zorla takvim` / `--zorla cot` / `--zorla ozet`.
- Durdurmak: `schtasks /change /tn "Masa Ek Takvim COT Yogunlasma" /disable` (SS ekini kaldırmak için grafik_ss_telegram.py.bak-20261127 geri konur). Yedekler: *.bak-20261127.
- Emir yok, Grok kotası yok, para harcamaz.

## 🌍 Dünya Ekonomik Takvim konusu (13.12.2026)
| Bot | Ne zaman | Ne yapar | Nerede |
|---|---|---|---|
| **Dünya Takvim** | Görev 'Masa Dunya Takvim', 15 dk'da bir (dunya_takvim_calistir.cmd) | Tüm dünya 3★/2★ verileri, 2-3 kaynak teyitli beklenti, Ons/EURUSD/USDJPY/US100 senaryoları + ajan oylaması, veri sonrası sonuç, 3★ günü Long/Short likidite PDF'i | ForexBot grubu -> "🌍 Dünya Ekonomik Takvim" konusu (bot ilk çalışmada açar, kapalı konu) |
- Kurulum (yalnız bu görev): dunya_takvim_kur.cmd (kaldırma: dunya_takvim_kur.cmd remove). install_masa.cmd de bu görevi içerir.
- Dosyalar: masa\dunya_takvim.py, masa\dunya_takvim_pdf.py, masa\dunya_takvim_calistir.cmd (uv --with fpdf2). Karar verici: masa\akis_birlestirici.py (bilgi satırı).
- Kuru test: dunya_takvim_calistir.cmd --dry-run --gunluk --cikti ornek (Telegram'a göndermez; çıktı logs\dunya_takvim.out ve ornek\).
- State: state\dunya_takvim_karar.json (ajanlar), state\dunya_takvim_durum.json (gönderilenler), state\dunya_takvim_onbellek.json.
