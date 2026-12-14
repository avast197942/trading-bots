# -*- coding: utf-8 -*-
"""
Para Akışı state dosyaları için örnek üretici.

Kullanım:
  python ornek_state_uret.py
  python ornek_state_uret.py --hedef /path/to/state

Ürettiği dosyalar (MASA_HOME/state veya --hedef):
  - faiz.json   → net likidite (WALCL - TGA - RRP)
  - cot_son.json → COT Commercials net pozisyon serileri
"""
import argparse, json, random
from datetime import datetime, timedelta, timezone
from pathlib import Path

TSI = timezone(timedelta(hours=3))

def uret_faiz(hedef: Path):
    """Örnek faiz.json (likidite)."""
    # Gerçekçi aralıklar (milyar USD)
    walcl = random.randint(7_200_000, 7_800_000) * 1_000_000   # ~7.2-7.8T
    tga   = random.randint(700_000, 900_000) * 1_000_000
    rrp   = random.randint(400_000, 700_000) * 1_000_000
    net_degisim_5g = random.randint(-120, 180)  # milyar

    data = {
        "likidite": {
            "walcl": {"son": walcl, "tarih": datetime.now(TSI).isoformat()},
            "tga":   {"son": tga,   "tarih": datetime.now(TSI).isoformat()},
            "rrp":   {"son": rrp,   "tarih": datetime.now(TSI).isoformat()},
            "net_degisim_5g": net_degisim_5g,
            "kaynak": "ornek_uretildi"
        },
        "not": "Bu dosya ornek_state_uret.py tarafından üretildi. Gerçek veri için kendi kaynaklarınızı kullanın."
    }
    (hedef / "faiz.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✅ faiz.json → net ≈ {(walcl-tga-rrp)/1e9:.0f}B, 5g değişim {net_degisim_5g:+d}B")

def uret_cot(hedef: Path):
    """Örnek cot_son.json (Commercials net)."""
    kodlar = ["XAU", "EUR", "JPY", "CAD", "AUD"]
    data = {}
    for kod in kodlar:
        # Son 8 hafta için örnek seri
        seri = []
        base = random.randint(-80000, 80000)
        for i in range(8):
            net = base + random.randint(-15000, 15000)
            seri.append({
                "hafta": (datetime.now(TSI) - timedelta(weeks=7-i)).strftime("%Y-%m-%d"),
                "net": net
            })
        data[kod] = {"seri": seri, "kaynak": "ornek_uretildi"}
    (hedef / "cot_son.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"✅ cot_son.json → {len(kodlar)} kod, her biri 8 haftalık seri")

def main():
    parser = argparse.ArgumentParser(description="Para akışı state dosyaları örnek üretici")
    parser.add_argument("--hedef", type=str, default=None, help="state klasörü (varsayılan: MASA_HOME/state veya ./state)")
    args = parser.parse_args()

    import os
    masa = os.environ.get("MASA_HOME", ".")
    hedef = Path(args.hedef) if args.hedef else Path(masa) / "state"
    hedef.mkdir(parents=True, exist_ok=True)

    print(f"📁 Hedef: {hedef.resolve()}")
    uret_faiz(hedef)
    uret_cot(hedef)
    print("\n🎉 Örnek state dosyaları hazır. para_akisi.py bunları okuyabilir.")
    print("   Gerçek veri için bu dosyaları kendi kaynaklarınızla güncelleyin.")

if __name__ == "__main__":
    main()
