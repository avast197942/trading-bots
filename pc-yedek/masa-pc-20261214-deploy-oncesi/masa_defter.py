"""SANAL İŞLEM DEFTERİ (paper trading). Borsaya/aracı kuruma ASLA emir gitmez; hiçbir hesaba bağlanmaz. Yalnızca botların gün içi
kayıtlarından (state/journal.jsonl) sanal pozisyon üretip 5dk (yoksa 30dk) fiyat mumlarıyla izler.

Kurallar (varsayımlar, kodda sabit):
  Sinyal   : act=AL/SAT veya BEKLE→AL/SAT olan çağrının KENDİ yöndeki planı (giriş/SL/TP1/TP2). Aynı plan (bot,sembol,yön,bölge,SL) bir kez sayılır.
             Aynı bot+sembol+yönde yeni (farklı) plan gelince bekleyen (dolmamış) emir İPTAL edilir; dolu pozisyon varken gelen plan yok sayılır.
             SL/TP'si olmayan botlar (saatlik kırılım, beklenen yön notu) deftere girmez.
  Giriş    : bekleyen limit giriş dolmazsa pozisyon AÇILMAZ ('dolmadı'). Dolum: fiyat girişe değdiğinde (mum alt/üst). Çağrı anında fiyat zaten girişin
             ötesindeyse giriş fiyatından dolmuş sayılır (muhafazakâr). Fiyat çağrı anında SL'nin ötesindeyse 'geçersiz'.
  Çıkış    : TP1'de pozisyonun %50'si kapanır (TP2 yoksa %100), kalan %50 için stop girişe (başa baş) çekilir; kalan TP2'ye ya da başa başa ya da gün sonu
             fiyatına gider. Aynı mumda hem SL hem TP görülürse SL kabul edilir (muhafazakâr). Gün sonu kapanış = tutarlılık analizindeki gün sonu fiyatı.
  Risk     : sanal hesap 10.000 USD, işlem başı %1 risk = 100 USD = 1R (sabit, bileşik değil). R = (çıkış-giriş)/(giriş-SL).
  Maliyet  : yalnızca basit spread varsayımı (gidiş-dönüş, işlem başına bir kez): XAUUSD 0,35 USD · US100 1,5 puan · EURUSD 0,00012 · BTC 30 USD.
             Komisyon spread içinde sayıldı, kayma (slippage) ve swap yok. Net R = brüt R − spread/risk.
Dosyalar: state/sanal_defter.json (gün bazında işlemler), state/sanal_defter.csv (tüm işlemler). --dry-run: *.dry.json (gerçek dosya değişmez).
Kullanım: masa_defter.py [--date YYYY-MM-DD] [--backfill N] [--dry-run] [--selftest]   (normalde masa_tutarlilik.py 23:15'te günceller)"""
import sys, os, json, csv
from datetime import datetime, timedelta
import masa_lib as M

ACCOUNT = 10000.0
RISK_PCT = 1.0
RISK_USD = ACCOUNT * RISK_PCT / 100.0          # 1R = 100 USD
TP1_FRAC = 0.5
SPREAD = {"XAUUSD": 0.35, "US100": 1.5, "EURUSD": 0.00012, "BTC": 30.0}
PATH = os.path.join(M.STATE_DIR, "sanal_defter.json")
CSV_PATH = os.path.join(M.STATE_DIR, "sanal_defter.csv")
OUT_TR = {"SL": "SL", "TP1": "TP1", "TP2": "TP2", "TP1+BE": "TP1 + başa baş", "TP1+GS": "TP1 + gün sonu", "GS": "gün sonu"}
KEEP_DAYS = 120


def side_of(c):
    if c.get("act") == "AL":
        return "long"
    if c.get("act") == "SAT":
        return "short"
    if c.get("wait_side") in ("AL", "SAT"):
        return "long" if c["wait_side"] == "AL" else "short"
    return None


def _valid(side, p):
    try:
        e, sl, t1, t2 = p["entry"], p["sl"], p.get("tp1"), p.get("tp2")
        if e is None or sl is None or t1 is None:
            return False
        if side == "long":
            return sl < e < t1
        return t1 < e < sl
    except Exception:
        return False


def sim_trade(side, entry, sl, tp1, tp2, last, bars, end_px, endep):
    """-> dict(filled, fill_t, exit_t, outcome, r_gross, ...). bars: chronological dicts with t,h,l (>= signal time)."""
    sgn = 1 if side == "long" else -1
    risk = abs(entry - sl)
    long_ = side == "long"
    tp2v = tp2 if (tp2 is not None and ((tp2 > tp1) if long_ else (tp2 < tp1))) else None
    f1 = TP1_FRAC if tp2v is not None else 1.0
    res = {"filled": False, "fill_t": None, "exit_t": None, "outcome": None, "r_gross": 0.0, "ambig": False, "tp1_hit": False}
    if (long_ and last <= sl) or (not long_ and last >= sl):
        res["outcome"] = "geçersiz"; return res
    filled = (last <= entry) if long_ else (last >= entry)
    fill_t = None
    if filled:
        res["filled"] = True; res["fill_t"] = bars[0]["t"] if bars else None
    phase = 0
    R1 = sgn * (tp1 - entry) / risk
    for b in bars:
        sl_hit = (b["l"] <= sl) if long_ else (b["h"] >= sl)
        tp1_hit = (b["h"] >= tp1) if long_ else (b["l"] <= tp1)
        tp2_hit = tp2v is not None and ((b["h"] >= tp2v) if long_ else (b["l"] <= tp2v))
        be_hit = (b["l"] <= entry) if long_ else (b["h"] >= entry)
        if not res["filled"]:
            if (long_ and b["l"] <= entry) or (not long_ and b["h"] >= entry):
                res["filled"] = True; res["fill_t"] = b["t"]
                if sl_hit:                                # dolum mumunda yalnız SL değerlendirilir (mum içi sıra bilinmez)
                    res.update(outcome="SL", exit_t=b["t"], r_gross=-1.0, ambig=True); return res
            continue
        if phase == 0:
            if sl_hit and tp1_hit:
                res.update(outcome="SL", exit_t=b["t"], r_gross=-1.0, ambig=True); return res
            if sl_hit:
                res.update(outcome="SL", exit_t=b["t"], r_gross=-1.0); return res
            if tp1_hit:
                res["tp1_hit"] = True
                if f1 == 1.0:
                    res.update(outcome="TP1", exit_t=b["t"], r_gross=R1); return res
                phase = 1
                if tp2_hit:
                    res.update(outcome="TP2", exit_t=b["t"], r_gross=f1 * R1 + (1 - f1) * sgn * (tp2v - entry) / risk); return res
        else:
            if be_hit and tp2_hit:
                res.update(outcome="TP1+BE", exit_t=b["t"], r_gross=f1 * R1, ambig=True); return res
            if be_hit:
                res.update(outcome="TP1+BE", exit_t=b["t"], r_gross=f1 * R1); return res
            if tp2_hit:
                res.update(outcome="TP2", exit_t=b["t"], r_gross=f1 * R1 + (1 - f1) * sgn * (tp2v - entry) / risk); return res
    if not res["filled"]:
        res["outcome"] = "dolmadı"; return res
    rem = sgn * (end_px - entry) / risk
    if phase == 1:
        res.update(outcome="TP1+GS", exit_t=endep, r_gross=f1 * R1 + (1 - f1) * rem)
    else:
        res.update(outcome="GS", exit_t=endep, r_gross=rem)
    return res


def trades_for_day(day, recs, bars, steps, end_px, end):
    """recs: journal records (with _t). bars/steps/end_px: per symbol. -> list of trade dicts (json-able)."""
    endep = int(end.timestamp())
    sigs, seen = [], set()
    for r in sorted(recs, key=lambda r: r["_t"]):
        if r.get("src", "live") != "live":
            continue
        for c in r["calls"]:
            side = side_of(c)
            if not side or not c.get(side):
                continue
            p = c[side]
            key = (r["bot"], c["symbol"], side, tuple(p.get("zone") or ()), p.get("sl"))
            if key in seen:
                continue
            seen.add(key)
            sigs.append((int(r["_t"].timestamp()), r["bot"], c["symbol"], side, p, c["last"], c.get("atr")))
    groups = {}
    for s in sigs:
        groups.setdefault((s[1], s[2], s[3]), []).append(s)
    out = []
    for (bot, sym, side), gl in groups.items():
        busy_until = -1
        for i, (t, _, _, _, p, last, atr) in enumerate(gl):
            if sym not in end_px:
                continue
            tr = {"day": f"{day}", "bot": bot, "sym": sym, "side": side, "t_sig": t, "zone": p.get("zone"), "entry": p.get("entry"), "sl": p.get("sl"),
                  "tp1": p.get("tp1"), "tp2": p.get("tp2"), "status": "", "outcome": "", "fill_t": None, "exit_t": None,
                  "r_gross": 0.0, "cost_r": 0.0, "r": 0.0, "usd": 0.0, "units": None, "ambig": False}
            if t < busy_until:
                continue                                   # önceki plan hâlâ açık: yeni plan yok sayılır
            if not _valid(side, p):
                tr.update(status="geçersiz", outcome="geçersiz"); out.append(tr); continue
            sub = [b for b in bars.get(sym, []) if b["t"] >= t]
            sr = sim_trade(side, p["entry"], p["sl"], p["tp1"], p.get("tp2"), last, sub, end_px[sym], endep)
            nxt = gl[i + 1][0] if i + 1 < len(gl) else None
            if sr["outcome"] == "geçersiz":
                tr.update(status="geçersiz", outcome="geçersiz"); out.append(tr); continue
            if nxt is not None and (not sr["filled"] or (sr["fill_t"] is not None and sr["fill_t"] >= nxt)):
                tr.update(status="iptal", outcome="plan güncellendi"); out.append(tr); continue
            if not sr["filled"]:
                tr.update(status="dolmadı", outcome="dolmadı"); out.append(tr); continue
            risk = abs(p["entry"] - p["sl"])
            cost = SPREAD.get(sym, 0.0) / risk
            tr.update(status="kapandı", outcome=sr["outcome"], fill_t=sr["fill_t"], exit_t=sr["exit_t"], r_gross=round(sr["r_gross"], 3),
                      cost_r=round(cost, 3), r=round(sr["r_gross"] - cost, 3), ambig=sr["ambig"], units=round(RISK_USD / risk, 4))
            tr["usd"] = round(tr["r"] * RISK_USD, 2)
            busy_until = sr["exit_t"] or endep
            out.append(tr)
    out.sort(key=lambda x: (x["t_sig"], x["bot"], x["sym"]))
    return out


# ------------------------------------------------------------------ state
def load(dry=False):
    p = PATH.replace(".json", ".dry.json") if dry and os.path.exists(PATH.replace(".json", ".dry.json")) else PATH
    st = M.load_json(p, {})
    st.setdefault("v", 1); st.setdefault("days", {})
    st["cfg"] = {"account": ACCOUNT, "risk_pct": RISK_PCT, "risk_usd": RISK_USD, "tp1_frac": TP1_FRAC, "spread": SPREAD}
    return st


def save(st, dry=False):
    keep = sorted(st["days"])[-KEEP_DAYS:]
    st["days"] = {k: st["days"][k] for k in keep}
    M.save_json(PATH.replace(".json", ".dry.json") if dry else PATH, st)
    if not dry:
        export_csv(st)


def export_csv(st):
    cols = ["day", "bot", "sym", "side", "t_sig", "entry", "sl", "tp1", "tp2", "status", "outcome", "fill_t", "exit_t", "r_gross", "cost_r", "r", "usd", "units", "ambig"]
    tmp = CSV_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        for d in sorted(st["days"]):
            for t in st["days"][d].get("trades", []):
                row = []
                for c in cols:
                    v = t.get(c)
                    if c in ("t_sig", "fill_t", "exit_t") and v:
                        v = datetime.fromtimestamp(v, M.TZ).strftime("%Y-%m-%d %H:%M")
                    row.append("" if v is None else v)
                w.writerow(row)
    os.replace(tmp, CSV_PATH)


def update_day(day, recs, ev, end, dry=False, recon=False):
    """Recomputes the day's paper trades (idempotent) and stores them. -> trades list (or None if reconstructed)."""
    if recon:
        return None
    trades = trades_for_day(day, recs, ev["bars"], ev["steps"], ev["end_px"], end)
    st = load(dry)
    st["days"][f"{day}"] = {"end": end.isoformat(timespec="minutes"), "trades": trades}
    save(st, dry)
    return trades


# ------------------------------------------------------------------ özet
def closed(trades):
    return [t for t in trades if t.get("status") == "kapandı"]


def max_drawdown(trades):
    """Kapanan işlemlerin kapanış sırasına göre kümülatif net R eğrisinden en büyük tepeden-dibe düşüş (R)."""
    peak = cum = dd = 0.0
    for t in sorted(closed(trades), key=lambda t: (t.get("exit_t") or 0, t["t_sig"])):
        cum += t["r"]; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dd


def summarize(trades):
    cl = closed(trades)
    n = len(cl)
    wins = sum(1 for t in cl if t["r"] > 0)
    tot = sum(t["r"] for t in cl)
    oc = {}
    for t in cl:
        k = "TP" if t["outcome"] in ("TP1", "TP2") else ("SL" if t["outcome"] == "SL" else ("BE" if t["outcome"] == "TP1+BE" else "GS"))
        oc[k] = oc.get(k, 0) + 1
    return {"signals": sum(1 for t in trades if t["status"] != "geçersiz"), "filled": n, "unfilled": sum(1 for t in trades if t["status"] in ("dolmadı", "iptal")),
            "invalid": sum(1 for t in trades if t["status"] == "geçersiz"), "closed": n, "wins": wins, "win_rate": (wins / n * 100) if n else None,
            "total_r": tot, "avg_r": (tot / n) if n else None, "max_dd_r": max_drawdown(trades), "oc": oc, "tp1_n": sum(1 for t in cl if t["outcome"] in ("TP1", "TP2", "TP1+BE", "TP1+GS"))}


def trades_between(st, d0, d1, bots=None):
    out = []
    for d, v in st["days"].items():
        dd = datetime.strptime(d, "%Y-%m-%d").date()
        if d0 <= dd <= d1:
            out += [t for t in v.get("trades", []) if not bots or t["bot"] in bots]
    return out


def rfmt(x, usd=False):
    s = f"{x:+.2f}".replace(".", ",") + "R"
    return s + (f" ({x * RISK_USD:+,.0f} USD)".replace(",", ".") if usd else "")


# ------------------------------------------------------------------ self test
def selftest():
    B = lambda t, h, l: {"t": t, "o": 0, "h": h, "l": l, "c": 0}
    bad = 0
    def chk(name, ok):
        nonlocal bad
        print(("OK  " if ok else "FAIL"), name); bad += (not ok)
    # long: entry 100, SL 90, TP1 110, TP2 120; last 105 (bekleyen)
    s = lambda bars, last=105, tp2=120: sim_trade("long", 100, 90, 110, tp2, last, bars, 104, 9999)
    r = s([B(1, 106, 101), B(2, 106, 99), B(3, 112, 100), B(4, 121, 110)])
    chk("long TP1 yarım + TP2: 0,5*1 + 0,5*2 = 1,5R", r["outcome"] == "TP2" and abs(r["r_gross"] - 1.5) < 1e-9)
    r = s([B(1, 106, 99), B(2, 112, 101), B(3, 111, 99)])
    chk("long TP1 sonra başa baş: 0,5R", r["outcome"] == "TP1+BE" and abs(r["r_gross"] - 0.5) < 1e-9)
    r = s([B(1, 106, 99), B(2, 106, 89)])
    chk("long SL: -1R", r["outcome"] == "SL" and r["r_gross"] == -1.0)
    r = s([B(1, 106, 99), B(2, 112, 89)])
    chk("aynı mumda TP1+SL -> SL (belirsiz)", r["outcome"] == "SL" and r["ambig"])
    r = s([B(1, 108, 101)])
    chk("dolmadı", r["outcome"] == "dolmadı" and not r["filled"])
    r = s([B(1, 106, 99), B(2, 106, 98)])
    chk("gün sonu kapanış (104): +0,4R", r["outcome"] == "GS" and abs(r["r_gross"] - 0.4) < 1e-9)
    r = s([B(1, 106, 99), B(2, 112, 101)], tp2=None)
    chk("TP2 yok: TP1'de tam kapanış 1R", r["outcome"] == "TP1" and abs(r["r_gross"] - 1.0) < 1e-9)
    r = sim_trade("short", 100, 110, 90, 80, 95, [B(1, 101, 94), B(2, 100, 79)], 95, 9999)
    chk("short: bekleyen giriş dolar, TP2", r["outcome"] == "TP2" and r["filled"])
    r = sim_trade("long", 100, 90, 110, 120, 85, [B(1, 86, 84)], 85, 9999)
    chk("fiyat SL ötesinde: geçersiz", r["outcome"] == "geçersiz")
    # maliyet + iptal + özet
    class T:  # sahte kayıt zamanı
        def __init__(s, t): s.t = t
        def timestamp(s): return s.t
        def __lt__(s, o): return s.t < o.t
    mk = lambda t, entry, sl, tp1: {"_t": T(t), "bot": "forexbot", "src": "live", "calls": [{"symbol": "EURUSD", "act": "BEKLE", "wait_side": "AL", "last": 1.10, "atr": 0.005,
         "long": {"zone": [entry - 0.001, entry], "entry": entry, "sl": sl, "tp1": tp1, "tp2": None}, "short": None}]}
    recs = [mk(100, 1.0950, 1.0900, 1.1050), mk(200, 1.0960, 1.0910, 1.1060)]
    bars = {"EURUSD": [{"t": 150, "o": 0, "h": 1.1, "l": 1.098, "c": 0}, {"t": 250, "o": 0, "h": 1.1, "l": 1.0955, "c": 0}, {"t": 300, "o": 0, "h": 1.1070, "l": 1.0955, "c": 0}]}
    day = datetime(2026, 11, 18).date(); end = datetime(2026, 11, 18, 23, 15, tzinfo=M.TZ)
    tr = trades_for_day(day, recs, bars, {"EURUSD": 300}, {"EURUSD": 1.1}, end)
    chk("ilk plan dolmadan yenisi geldi -> ilki 'iptal', ikincisi kapandı", [t["status"] for t in tr] == ["iptal", "kapandı"])
    t2 = tr[1]
    exp_cost = 0.00012 / 0.0050
    chk("TP1 tam kapanış, net R = brüt − spread/risk", t2["outcome"] == "TP1" and abs(t2["r"] - (t2["r_gross"] - exp_cost)) < 0.002 and abs(t2["cost_r"] - exp_cost) < 0.002)
    sm = summarize(tr)
    chk("özet: 1 kapanan, kazanma %100, maks düşüş 0", sm["closed"] == 1 and sm["win_rate"] == 100 and sm["max_dd_r"] == 0)
    mdd = max_drawdown([{"status": "kapandı", "r": 1.0, "exit_t": 1, "t_sig": 1}, {"status": "kapandı", "r": -1.0, "exit_t": 2, "t_sig": 2}, {"status": "kapandı", "r": -1.0, "exit_t": 3, "t_sig": 3}, {"status": "kapandı", "r": 2.0, "exit_t": 4, "t_sig": 4}])
    chk("maks düşüş = 2R", abs(mdd - 2.0) < 1e-9)
    return 1 if bad else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    import masa_tutarlilik as T
    dry = "--dry-run" in argv
    n = M.now(); day = n.date()
    if "--date" in argv:
        day = datetime.strptime(argv[argv.index("--date") + 1], "%Y-%m-%d").date()
    days = [day - timedelta(days=i) for i in range(int(argv[argv.index("--backfill") + 1]) - 1, -1, -1)] if "--backfill" in argv else [day]
    for d in days:
        end = n if d == n.date() else datetime(d.year, d.month, d.day, tzinfo=M.TZ) + timedelta(days=1)
        recs = [r for r in T.load_records(d) if r["calls"] and r["_t"] < end]
        if not recs:
            print(f"{d}: günlükte kayıt yok"); continue
        ev = T.evaluate_day(d, recs, end)
        tr = update_day(d, recs, ev, end, dry=dry)
        s = summarize(tr)
        print(f"{d}: sinyal {s['signals']}, dolan {s['filled']}, dolmayan/iptal {s['unfilled']}, net {rfmt(s['total_r'], True)}" + (" [dry-run]" if dry else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
