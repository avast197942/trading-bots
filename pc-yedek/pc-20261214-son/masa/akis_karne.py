"""Akis karnesi ve sanal islem defteri (KA-20 / D). Mevcut masa_defter (ayni simulasyon: 10.000 USD, %1 risk = 1R, spread, TP1/TP2/BE, gun sonu kapanis)
kullanilir; kayitlar ayri dosyada tutulur (mevcut karneyi bozmamak icin): state\\akis_defter.json / .csv
- Saatlik: bugunun sanal islemlerini yeniden hesaplar (birlestirici gunluk zarar siniri / kayip serisi icin).
- --gunsonu (23:30): gun ozeti + 30 gun budama (n>=10 ve toplam R<0 olan sembol 'budandi': yalniz izlenir, sinyal kaydi yapilmaz).
Kullanim: akis_karne.py [--gunsonu] [--gun YYYY-MM-DD]"""
import csv, json, os, sys, time
from datetime import datetime, timedelta, timezone
import akis_lib as A, masa_lib as M, masa_defter as D

YSRC = {"XAGUSD": "SI=F", "GBPUSD": "GBPUSD=X", "USDJPY": "JPY=X"}
PATH = "akis_defter.json"


def kayitlar(gun):
    out = []
    try:
        for line in open(os.path.join(A.STATE, "akis_journal.jsonl"), encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            t = datetime.fromisoformat(r["ts"])
            if t.astimezone(M.TZ).date() == gun:
                r["_t"] = t; out.append(r)
    except FileNotFoundError:
        pass
    return out


def intraday(sym, since):
    if sym in M.SRC:
        b, step = [], 300
        try:
            b, _ = M.bars(sym, "5m")
        except Exception:
            b = []
        if not b or b[0]["t"] > since:
            b, _ = M.bars(sym, "30m"); step = 1800
        return [x for x in b if x["t"] >= since], step
    b, _ = M.yahoo(YSRC[sym], "5m", "5d")
    step = 300
    if not b or b[0]["t"] > since:
        b, _ = M.yahoo(YSRC[sym], "30m", "30d"); step = 1800
    return [x for x in b if x["t"] >= since], step


def gun_hesapla(gun):
    recs = kayitlar(gun)
    st = A.oku(PATH, {"days": {}})
    st.setdefault("days", {})
    if not recs:
        return st, []
    since = int(min(r["_t"] for r in recs).timestamp()) - 60
    end = min(M.now(), datetime(gun.year, gun.month, gun.day, 23, 59, tzinfo=M.TZ))
    syms = sorted({c["symbol"] for r in recs for c in r["calls"]})
    ev = {"bars": {}, "steps": {}, "end_px": {}}
    for s in syms:
        try:
            b, step = intraday(s, since)
            b = [x for x in b if x["t"] <= end.timestamp()]
            if b:
                ev["bars"][s], ev["steps"][s], ev["end_px"][s] = b, step, b[-1]["c"]
        except Exception as e:
            A.log(f"karne veri {s} {type(e).__name__}", "akis_karne")
    trades = D.trades_for_day(gun, recs, ev["bars"], ev["steps"], ev["end_px"], end)
    st["days"][f"{gun}"] = {"end": end.isoformat(timespec="minutes"), "trades": trades}
    keep = f"{(gun - timedelta(days=120))}"
    st["days"] = {k: v for k, v in st["days"].items() if k >= keep}
    A.yaz(PATH, st)
    try:
        with open(os.path.join(A.STATE, "akis_defter.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["gun", "sembol", "yon", "giris", "sl", "tp1", "tp2", "durum", "sonuc", "R", "USD"])
            for d_, v in sorted(st["days"].items()):
                for t in v["trades"]:
                    w.writerow([d_, t["sym"], t["side"], t["entry"], t["sl"], t["tp1"], t["tp2"], t["status"], t["outcome"], t["r"], t["usd"]])
    except Exception:
        pass
    return st, trades


def budama(st):
    a = A.ayar(); g0 = f"{(M.now().date() - timedelta(days=a['budama_gun']))}"
    per = {}
    for d_, v in st.get("days", {}).items():
        if d_ < g0:
            continue
        for t in D.closed(v.get("trades", [])):
            per.setdefault(t["sym"], []).append(t)
    out, ozet = {}, {}
    for s, tr in per.items():
        sm = D.summarize(tr)
        ozet[s] = {"n": sm["closed"], "toplam_R": round(sm["total_r"], 2), "isabet": None if sm["win_rate"] is None else round(sm["win_rate"], 1)}
        if sm["closed"] >= a["budama_min_n"] and sm["total_r"] < 0:
            out[s] = f"son {a['budama_gun']} gün {sm['closed']} işlem, {sm['total_r']:+.2f}R".replace(".", ",")
    A.yaz("akis_budama.json", {"ts": M.now().isoformat(timespec="seconds"), "budanan": out, "ozet_30g": ozet})
    return out, ozet


def guven_ozet(st, gun0):
    """Yuksek / dusuk guven ve akisa aykiri sinyallerin ayri karnesi."""
    recs = []
    try:
        for line in open(os.path.join(A.STATE, "akis_journal.jsonl"), encoding="utf-8"):
            r = json.loads(line)
            for c in r["calls"]:
                recs.append((r["ts"][:10], c["symbol"], (c.get("extra") or {}).get("guven"), (c.get("extra") or {}).get("aykiri")))
    except Exception:
        pass
    g = {}
    for d_, v in st.get("days", {}).items():
        if d_ < gun0:
            continue
        for t in D.closed(v.get("trades", [])):
            m = [x for x in recs if x[0] == d_ and x[1] == t["sym"]]
            k = ("AYKIRI" if m and m[-1][3] else (m[-1][2] if m else "?")) if m else "?"
            g.setdefault(k, []).append(t)
    return {k: D.summarize(v) for k, v in g.items()}


def main(argv):
    gun = M.now().date()
    if "--gun" in argv:
        gun = datetime.strptime(argv[argv.index("--gun") + 1], "%Y-%m-%d").date()
    st, trades = gun_hesapla(gun)
    if "--gunsonu" in argv:
        out, ozet = budama(st)
        sm = D.summarize(trades)
        go = guven_ozet(st, f"{gun - timedelta(days=30)}")
        A.yaz("akis_karne_ozet.json", {"ts": M.now().isoformat(timespec="seconds"), "gun": f"{gun}", "gun_ozet": sm, "son30_sembol": ozet,
                                       "son30_guven": go, "budanan": out})
    A.heartbeat("akis_karne", True, f"{gun}: {len(trades)} sanal işlem")
    A.log(f"akis_karne {gun}: {len(trades)} işlem", "akis")
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_karne", lambda: main(sys.argv[1:])))
