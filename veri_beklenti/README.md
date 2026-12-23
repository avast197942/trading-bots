# 📊 2★-3★ Veri Beklentileri Botu

2★ ve 3★ ekonomik veri günlerinde piyasa beklentilerini **4 ücretsiz, API anahtarsız canlı kaynaktan** (ForexFactory, FXStreet, FXEmpire, Myfxbook) toplayıp karşılaştırır; canlı **DXY, Ons Altın (XAUUSD), US10Y ve Nasdaq (US100)** görünümü ile birlikte senaryo bazlı (yatırım tavsiyesi içermeyen) **Sonuç Kanaati** raporu üretir.

- **Telegram Grubu:** `-1004294339593`
- **Konu (Topic):** `📊 2-3 Veri Beklentileri` (kimlik: `20307`)
- **Güvenlik Kilidi:** Varsayılan olarak `VERI_BEKLENTI_CANLI_GONDERIM=0` (dry-run). Canlı gönderim yalnızca Mehmet onayıyla `1` yapılarak açılır.

## Komutlar
```bash
python calistir.py --kaynak-test
python calistir.py --dry-run
python -m unittest test_veri_beklenti.py
```
