import os, sys, json, glob
ISO = r"C:\Users\ad\kaya\setup_tarayici"; MASA = r"C:\Users\ad\kaya\masa"
os.environ["MASA_HOME"] = MASA
sys.path.insert(0, ISO); import forexbot; sys.path.append(MASA)
import ekonomik_takvim as EK
ol, k = EK.olaylar_al(); ol = ol or []
print("TAKVIM kaynak=%s olay=%d yuksek_etkili=%d" % (k, len(ol), sum(1 for e in ol if e.get("etki") == "High")))
for f in sorted(glob.glob(os.path.join(MASA, "state", "setup_cache", "*1wk*"))):
    d = json.load(open(f, encoding="utf-8")).get("data", {})
    print("HAFTALIK", os.path.basename(f), "bar=%d" % len(d.get("bars") or []))

