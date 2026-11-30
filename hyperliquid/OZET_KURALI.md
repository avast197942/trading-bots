# Özet kutusu kuralı (Mehmet, 2026-11-10 07:57)
Her enstrüman açıklamasının HEMEN ALTINA, tüm teknik araçların ortak/ortalama sonucundan kısa bir ÖZET kutusu (sohbet, Telegram metni, PDF):

ÖZET – <ENSTRÜMAN>
Karar: BEKLE / AL / SAT  (bekleyen emir ise "BEKLE → AL 2062'den" gibi)
Güvenli giriş: X (bekleyen emir / 30dk teyitli)
SL: X
TP1: X | TP2: X
Lot: 0.05 (maks. 0.10)
Muhtemel iğne: yukarı X–Y, aşağı X–Y
(ETH için ek satır) BTC durumu: ...
Para akışı: <giriş/çıkış/nötr> – <kısa neden> (canlı / tahmini)

- 00:00–08:00 TSİ: Karar BEKLE, "Seviyeler 08:00'den sonra", sadece iğne satırları.
- DXY: "Referans (işlem yok)", 2s dolar yönü ve iğne.
- Seviyeler metindeki planla birebir aynı; uydurma fiyat yok. En fazla 9 satır (para akışı dahil).

- Para akışı satırı `python3 flow/flow.py --sym <SYM>` (veya `from flow import flow_line`) ile alınır. ETH canlı Hyperliquid; XAU/XAG/US100/US30 tahmini (dolaylı gösterge: vadeli hacim/VWAP, ETF, DXY, US10Y, COT). Kaynak kırılırsa uydurma yok, hangi kaynağın düştüğü yazılır.
- DXY'de bu satır isteğe bağlıdır (dolar bağlamı; işlem kutusu yine "Referans (işlem yok)").
- 30dk kontrolünde yön giriş↔çıkış değiştiyse (önceki kayıt `flow/state.json`) uyarı metnine "Para akışı yön değiştirdi" eklenir; ayrı bir spam uyarı gönderilmez.

## ETH + DXY KURALI (Mehmet, 2026-11-11 11:29)
Her ETH incelemesinde ve ETH ÖZET kutusunda DXY'nin günlük (1D) durumu ZORUNLU olarak değerlendirilir ve kutuya "DXY durumu:" satırı eklenir (fiyat, günlük trend, destek/direnç konumu, ETH için destek mi engel mi).
Karar DXY'ye göre filtrelenir:
- DXY yükseliyor / günlük direnci kırıyor → ETH AL fikri BEKLE'ye çekilir veya lot düşürülür; ETH SAT tarafı güçlenir.
- DXY düşüyor / günlük dirençten ret yiyor veya desteği kırıyor → ETH AL tarafı güçlenir; ETH SAT fikri BEKLE'ye çekilir veya lot düşürülür.
- DXY yatay / aralık ortasında → nötr, ETH kendi yapısına ve BTC durumuna göre değerlendirilir.
Bu durumda ETH ÖZET kutusu en fazla 9 satır olabilir (BTC durumu + DXY durumu).

## İĞNE SEVİYELERİ ZORUNLU (Mehmet, 2026-11-13 09:39)
Her PDF'te (sabah listesi, günlük hareket uyarısı, veri sonrası, hafta sonu) İSTİSNASIZ her enstrüman için (DXY ve BEKLE olanlar dahil) ayrı ve açık başlıklı bir "Muhtemel iğne seviyeleri (likidite bölgelerine göre, tahmini)" tablosu olacak: yukarı iğne bölgesi X–Y ve aşağı iğne bölgesi X–Y, her biri hangi likidite havuzuna dayandığıyla (buy-side/sell-side havuz, EQH/EQL, PDH/PDL, Asya tepe/dip, ETH için Hyperliquid likidasyon kümeleri). Mehmet bu bölgelere emir koymayı planlıyor; seviyeler grafikle ve ÖZET bloğuyla aynı olmalı. Hesaplanamazsa o enstrüman için "veri yok" yazılır, asla uydurulmaz.

## İĞNE SATIRI FORMATI (Mehmet, 2026-11-13 09:41)
PDF'te her enstrümanın hemen altına (ÖZET bloğunun altında, ayrı kutu) tek satır, açıklamasız: "📍 İğne – <ENSTRÜMAN>: Long X–Y | Short X–Y" (Long = aşağı iğne bölgesi, Short = yukarı iğne bölgesi; DXY için "Aşağı X–Y | Yukarı X–Y (referans)"). Ayrıca PDF'in sonunda (veya ilk sayfada) tüm enstrümanların bu satırlarını toplayan "📍 MUHTEMEL İĞNE SEVİYELERİ" tablosu. Telegram'daki kısa iğne mesajıyla birebir aynı rakamlar.

## İĞNE SATIRINA SL (Mehmet, 2026-11-13 09:46)
İğne satırı artık her bölge için SL de içerir: "📍 İğne – <ENSTRÜMAN>: Long X–Y (SL Z) | Short X–Y (SL Z)". SL, iğne bölgesinin hemen ötesinde, bölgenin arkasındaki bir sonraki likidite havuzunun / swing'in biraz dışına konur (Long için bölgenin altı, Short için üstü). Hesaplanamıyorsa "SL veri yok" yazılır, uydurulmaz. PDF'teki kutularda, toplu iğne tablosunda ve kısa Telegram iğne mesajında aynı format kullanılır. DXY referans olduğu için SL yazılmaz.

## HAFTALIK + GÜNLÜK HAVUZLAR (Mehmet, 2026-11-13 09:47)
İğne bölgeleri ve SL'ler hem günlük hem haftalık likidite havuzlarına bakılarak belirlenir. Günlük: önceki gün yüksek/düşük, eşit tepe/dipler, Asya seansı yüksek/düşük, ETH için HL likidasyon kümeleri. Haftalık: geçen hafta yüksek/düşük (PWH/PWL), bu hafta şu ana kadarki yüksek/düşük, haftalık eşit tepe/dipler ve haftalık swing'ler. İğne ve SL arasında haftalık bir havuz varsa SL onun ötesine konur.

## VERİ GÜNÜ / NORMAL GÜN HAVUZ SEÇİMİ (Mehmet, 2026-11-13 09:56) — önceki "haftalık+günlük" kuralını günlere göre ayırır
- 3★ veri olan günlerde: iğne bölgeleri ve SL'ler HAFTALIK + AYLIK likidite havuzlarına göre belirlenir (geçen hafta/bu hafta yüksek-düşük, geçen ay/bu ay yüksek-düşük PMH/PML, haftalık-aylık eşit tepe/dipler ve swing'ler). Günlük havuzlar kullanılmaz.
- 3★ veri olmayan günlerde: HAFTALIK + GÜNLÜK havuzlar (önceki gün yüksek/düşük, eşit tepe/dipler, Asya seansı, ETH için HL likidasyon kümeleri + haftalık havuzlar).
Veri günü olup olmadığı o günün takvim dosyasından (3★ ABD/Avrupa) belirlenir.

## UZAK SEVİYE UYARISI VE GERİ DÖNÜŞ (Mehmet, 2026-11-13 10:15)
Veri günlerinde haftalık/aylık havuzdan çıkan bir iğne bölgesi fiyata çok uzaksa (kabaca günlük ATR'nin ~1,5 katından fazla, tek bir veri iğnesinin ulaşması gerçekçi değilse), o enstrüman/yönde iğne ve SL HAFTALIK + GÜNLÜK havuzlara göre belirlenir. Bu durum hem chat'te hem Telegram'da kısa bir "⚠️ Uzak seviye" notuyla açıklanır: aylık/haftalık havuzun nerede olduğu, neden uzak sayıldığı ve kullanılan haftalık/günlük havuz. Uzak seviye uyarısı her zaman (veri günü olsun olmasın) yapılır; veri günlerinde Telegram mesajında mutlaka yer alır.

## VERİ GÜNÜ BEKLENTİ DEĞERLENDİRMESİ (Mehmet, 2026-11-13 11:49)
3★ veri günlerinde (veri öncesi, T-15 ve sabah listesi) her veri için: konsensüs (beklenti), önceki değer, beklenti aralığı ve piyasanın neyi fiyatladığı (yüksek mi düşük mü bekleniyor; Fed fiyatlaması, verim/DXY tepkisi gibi). Ardından açıkça "Kanaatimce:" diye başlayan kendi değerlendirmemiz: verinin beklentinin üstünde mi altında mı gelme ihtimalinin daha yüksek olduğu, gerekçesi (öncü göstergeler, alt kalemler, önceki sürprizler) ve iki senaryoda XAU/US100/EURUSD/ETH/DXY için olası tepki. Rakamlar kaynaktan alınır, uydurulmaz; yorum ile olgu ayrı tutulur.

## BEKLENTİ NOTU TELEGRAM'A (Mehmet, 2026-11-13 11:54)
3★ veri günlerinde beklenti notu (konsensüs/önceki, piyasanın fiyatlaması, "Kanaatimce:" yorumu, iki senaryo) HER ZAMAN Telegram grubuna da gönderilir (kısa, sade Türkçe; sabah/veri öncesi). Sadece 3★ veriler.

## KAPSAM DEĞİŞİKLİĞİ (Mehmet, 2026-11-13 12:38) — önceki tüm kapsam kurallarını geçersiz kılar
Standart enstrümanlar artık SADECE: XAUUSD, US100 (Nasdaq), EURUSD, BTC. Analizler, uyarılar, sabah listesi, veri günü raporları, iğne mesajları, PDF'ler, haber botu ve hafta sonu kontrolü bu dördüyle sınırlı.
- XAGUSD, US30, ETH ve DXY enstrüman olarak çıkarıldı (bölüm, grafik, ÖZET, iğne satırı, plan, uyarı yok).
- DXY yalnızca XAUUSD, EURUSD ve BTC bölümlerinde tek satırlık "DXY durumu" bağlamı olarak geçebilir; ayrı DXY bölümü yok.
- BTC tam standart enstrüman: Hyperliquid BTC verisi (1D, 00:00 UTC kapanış), Para akışı canlı HL verisinden (CVD, OI, funding, defter), likidite havuzları ve HL likidasyon kümeleri. ÖZET'te "DXY durumu" satırı. Eski ETH kuralları BTC'ye uygulanır.
- Eşikler: günlük hareket uyarısı XAUUSD, US100, EURUSD %2, BTC %4 (önceki kapanışa göre); veri günü tepki eşiği XAUUSD, US100, EURUSD %1, BTC %2.
