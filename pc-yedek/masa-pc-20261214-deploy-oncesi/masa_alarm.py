"""İğne/plan seviye alarmı PC sürümü (ana grup): state/levels_<tarih>.json (masa_sabah.py yazar) seviyelerine fiyat girince tek satır.
Her seviye günde bir kez. 08:00-24:00 TSİ, hafta sonu yalnız BTC. schtasks 5 dk'da bir. Yapay zekâ yok.  Kullanım: masa_alarm.py [--dry-run]"""
import sys
import masa_lib as M
from masa_lib import fmt


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"
    n = M.now(); day = f"{n:%Y-%m-%d}"
    if n.hour < 8 and not dry:
        return 0
    doc = M.load_json(M.os.path.join(M.STATE_DIR, f"levels_{day}.json"), None)
    if not doc:
        return 0
    sp = M.os.path.join(M.STATE_DIR, "alarm.dry.json" if dry else "alarm.json"); st = M.load_json(sp, {"day": day, "done": []})
    if st.get("day") != day:
        st = {"day": day, "done": []}
    lines = []
    for sym, d in doc["instruments"].items():
        if n.weekday() >= 5 and sym != "BTC":
            continue
        try:
            b, live = M.bars(sym, "5m"); px = live or b[-1]["c"]; hi = max(x["h"] for x in b[-3:]); lo = min(x["l"] for x in b[-3:])
        except Exception:
            continue
        for side, key in (("Long", "igne_long"), ("Short", "igne_short")):
            z = d.get(key)
            if z and lo <= z[1] and hi >= z[0] and f"{sym}|{key}" not in st["done"]:
                st["done"].append(f"{sym}|{key}")
                lines.append(f"📍 {sym} {side} iğne bölgesine girdi: {fmt(z[0], sym)}–{fmt(z[1], sym)} (SL {fmt(d.get(key + '_sl'), sym)}). Fiyat {fmt(px, sym)}. Teyit: 30 dk gövde kapanışı; bölgeye gelişte işlem yok.")
        for side, p in (d.get("plans") or {}).items():
            e = p.get("entry")
            if e is not None and lo <= e <= hi and f"{sym}|plan_{side}" not in st["done"]:
                st["done"].append(f"{sym}|plan_{side}")
                lines.append(f"🎯 {sym} {'AL' if side == 'long' else 'SAT'} plan girişi görüldü: {fmt(e, sym)} (SL {fmt(p.get('sl'), sym)}, TP1 {fmt(p.get('tp1'), sym)}, TP2 {fmt(p.get('tp2'), sym)}). Fiyat {fmt(px, sym)}.")
    ok = True
    if lines:
        dxy_txt = "DXY: veri yok"
        try:
            import masa_report as R, masa_ind as I
            dd, dl, src = M.dxy_bars(log=lambda m: M.log(m, "alarm"))
            dxy = I.dxy_from_bars(dd, dl) if dd else None
            if dxy:
                dxy["src"] = src
            dxy_txt = R.dxy_line(dxy)
        except Exception as e:
            M.log("DXY error " + type(e).__name__, "alarm")
        ok = M.tg_send("\n".join(lines[:6] + [dxy_txt]), "main", dry=dry)
        M.log(f"alarm {len(lines)} lines sent={ok}", "alarm")
    if ok:
        M.save_json(sp, st)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
