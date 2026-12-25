# 📊 2★-3★ Veri Beklentileri Botu

2★ ve 3★ ekonomik veri günlerinde piyasa beklentilerini **4 ücretsiz, API anahtarsız canlı kaynaktan** (ForexFactory, FXStreet, FXEmpire, Myfxbook) toplayıp karşılaştırır; canlı **DXY, Ons Altın (XAUUSD), US10Y ve Nasdaq (US100)** görünümü ile birlikte senaryo bazlı (yatırım tavsiyesi içermeyen) **Sonuç Kanaati** raporu üretir.

- **Telegram Grubu:** `-1004294339593`
- **Konu (Topic):** `📊 2-3 Veri Beklentileri` (kimlik: `20307`)
- **Güvenlik Kilidi:** Varsayılan olarak `VERI_BEKLENTI_CANLI_GONDERIM=0` (dry-run). Başlatıcı .cmd dosyalarında 25.12.2026 itibarıyla `VERI_BEKLENTI_CANLI_GONDERIM=1` (konu 20307). Python doğrudan çalışınca varsayılan kuru (0).

## Komutlar
```bash
python calistir.py --kaynak-test
python calistir.py --dry-run
python -m unittest test_veri_beklenti.py
```

## Anlık veri izleyici (23.12.2026)
- `anlik_veri_izle.py` + `anlik_veri_izle_calistir.cmd`: Windows görevi "Masa Veri Anlik" her 1 dk tetikler.
- 2★/3★ veri yaklaşınca T-60 sn'den itibaren 4 kaynak paralel yoklanır (6 sn zaman aşımı, 8 sn aralık).
- Gerçekleşen görülünce hemen mesaj: Gerçekleşen | Beklenen | Önceki, sürpriz, DXY/US10Y/Ons/Nasdaq tepkisi. Konu 20307.
- T+5 dk'da hâlâ yoksa bir kez "bekleniyor" notu; T+30 dk'ya kadar gelirse haber yine yayınlanır.
- Aynı veri tekrar bildirilmez (state/anlik_bildirilen.json). Varsayılan kuru çalışma: VERI_BEKLENTI_CANLI_GONDERIM=0.
- Test: `python -m unittest test_anlik_veri_izle`; canlı tek kontrol: `python anlik_veri_izle.py --simdi-kontrol`.

## 25.12.2026 düzeltmeleri
- Veri olmayan günlerde günde bir kez durum notu (state/bos_gun_notu.json).
- Tatil kayıtları (Christmas vb.) veri sayılmaz.
- Ortak güvenli Telegram gönderimi (telegram_gonder.py): düz metin, bölme, yeniden deneme.
- Takvim ve ek kaynaklar paralel, kısa zaman aşımı.
- Ofis kurulumu: kur_pc.cmd
