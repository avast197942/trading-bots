# 📊 Haftalık Sinyal Karnesi (TP/SL Takibi)

Setup Tarayıcı tarafından kaydedilen sinyallerin (sinyal_defteri.jsonl) canlı Yahoo Finance mumlarına göre TP1 / SL sonucunu ölçer ve haftalık başarı raporu üretir.

- **Sıfır Grok kotası**, yalnızca Python standart kütüphanesi.
- **Güvenlik kilidi:** KARNE_CANLI_GONDERIM=0 (varsayılan dry-run).
- **Komutlar:**
  - python sinyal_karne.py --dry-run --gun 7
  - python -m unittest test_sinyal_karne.py
