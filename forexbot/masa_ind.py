"""Deterministic 1D analysis for XAUUSD, US100, EURUSD, BTC (pure Python, no deps). Every number comes from code.
Bars: list of dicts {t,o,h,l,c}; the LAST bar may be the live (unfinished) day.
Provides: EMA 20/50/200, SMA 50/200, RSI(14), MACD(12,26,9), ATR(14), classic pivots, Fibonacci retracement,
price action (candle + structure/BOS/CHoCH), SMT divergence, Gann Square of 9, liquidity pools, iğne zones, entry/SL/TP, decision."""
import math
from datetime import datetime, timezone


# ------------------------------------------------------------------ basic indicators
def ema(v, n):
    if not v:
        return []
    k = 2 / (n + 1); out = [v[0]]
    for x in v[1:]:
        out.append(out[-1] + k * (x - out[-1]))
    return out


def sma(v, n):
    return sum(v[-n:]) / n if len(v) >= n else None


def rsi(c, n=14):
    if len(c) < n + 2:
        return None
    g = l = 0.0
    for i in range(1, n + 1):
        d = c[i] - c[i - 1]; g += max(d, 0); l += max(-d, 0)
    g /= n; l /= n
    for i in range(n + 1, len(c)):
        d = c[i] - c[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n; l = (l * (n - 1) + max(-d, 0)) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def macd(c, f=12, s=26, sig=9):
    if len(c) < s + sig:
        return None
    m = [a - b for a, b in zip(ema(c, f), ema(c, s))]
    sg = ema(m, sig)
    return m[-1], sg[-1], m[-1] - sg[-1]


def atr(b, n=14):
    if len(b) < n + 2:
        return None
    tr = [max(b[i]["h"] - b[i]["l"], abs(b[i]["h"] - b[i - 1]["c"]), abs(b[i]["l"] - b[i - 1]["c"])) for i in range(1, len(b))]
    a = sum(tr[:n]) / n
    for x in tr[n:]:
        a = (a * (n - 1) + x) / n
    return a


def pivots(h, l, c):
    p = (h + l + c) / 3
    return {"P": p, "R1": 2 * p - l, "S1": 2 * p - h, "R2": p + (h - l), "S2": p - (h - l), "R3": h + 2 * (p - l), "S3": l - 2 * (h - p)}


def swings(b, k=3):
    hs, ls = [], []
    for i in range(k, len(b) - k):
        if all(b[i]["h"] >= b[j]["h"] for j in range(i - k, i + k + 1)):
            hs.append((i, b[i]["h"]))
        if all(b[i]["l"] <= b[j]["l"] for j in range(i - k, i + k + 1)):
            ls.append((i, b[i]["l"]))
    return hs, ls


def fib(b, look=60):
    """Retracement of the dominant swing in the last `look` closed bars: hi/lo order decides direction."""
    w = b[-look:]
    hi = max(range(len(w)), key=lambda i: w[i]["h"]); lo = min(range(len(w)), key=lambda i: w[i]["l"])
    H, L = w[hi]["h"], w[lo]["l"]
    down = hi < lo  # high first, then low -> down move, retracements go UP from the low
    lv = {}
    for r in (0.236, 0.382, 0.5, 0.618, 0.786):
        lv[r] = (L + (H - L) * r) if down else (H - (H - L) * r)
    return {"hi": H, "lo": L, "dir": "aşağı (tepe→dip)" if down else "yukarı (dip→tepe)", "lv": lv}


# ------------------------------------------------------------------ price action
def candle(b, prev=None):
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]
    rng = h - l or 1e-9; body = abs(c - o)
    up, lo_w = h - max(o, c), min(o, c) - l
    kind = "boğa" if c > o else "ayı" if c < o else "nötr"
    if body / rng < 0.1:
        return "doji"
    if lo_w >= 2 * body and up <= 0.35 * body + 0.1 * rng:
        return "pin bar (alt fitil, boğa)"
    if up >= 2 * body and lo_w <= 0.35 * body + 0.1 * rng:
        return "pin bar (üst fitil, ayı)"
    if prev:
        po, pc = prev["o"], prev["c"]
        if c > o and pc < po and c >= po and o <= pc:
            return "yutan boğa"
        if c < o and pc > po and c <= po and o >= pc:
            return "yutan ayı"
        if h <= prev["h"] and l >= prev["l"]:
            return "iç bar"
    if body / rng > 0.8:
        return f"güçlü {kind} mum"
    return f"{kind} mum"


def structure(b, k=3):
    hs, ls = swings(b[:-1], k)
    if len(hs) < 2 or len(ls) < 2:
        return "belirsiz", None, None
    h1, h2 = hs[-2][1], hs[-1][1]; l1, l2 = ls[-2][1], ls[-1][1]
    last = b[-1]["c"]
    if h2 > h1 and l2 > l1:
        st = "yükseliş (HH-HL)"
    elif h2 < h1 and l2 < l1:
        st = "düşüş (LH-LL)"
    else:
        st = "yatay/karışık"
    ev = None
    if last > hs[-1][1]:
        ev = f"BOS↑ {hs[-1][1]}" if st.startswith("yüks") else f"CHoCH↑ {hs[-1][1]}"
    elif last < ls[-1][1]:
        ev = f"BOS↓ {ls[-1][1]}" if st.startswith("düş") else f"CHoCH↓ {ls[-1][1]}"
    return st, ev, (hs[-1][1], ls[-1][1])


# ------------------------------------------------------------------ SMT divergence
def smt(a, b, inv=False, look=10):
    """a,b daily bars (aligned by tail). inv=True: b is inversely correlated (DXY vs XAU/EUR).
    Returns (code, text). Bearish SMT: a makes new look-high, b (corr-adjusted) does not; bullish: new low, b does not."""
    if len(a) < look + 2 or len(b) < look + 2:
        return "yok", "veri yok"
    ah = a[-1]["h"] > max(x["h"] for x in a[-look - 1:-1]); al = a[-1]["l"] < min(x["l"] for x in a[-look - 1:-1])
    if inv:
        bh = -b[-1]["l"] > max(-x["l"] for x in b[-look - 1:-1]); bl = -b[-1]["h"] < min(-x["h"] for x in b[-look - 1:-1])
    else:
        bh = b[-1]["h"] > max(x["h"] for x in b[-look - 1:-1]); bl = b[-1]["l"] < min(x["l"] for x in b[-look - 1:-1])
    if ah and not bh:
        return "ayı", "ayı SMT (yeni tepe teyitsiz)"
    if al and not bl:
        return "boğa", "boğa SMT (yeni dip teyitsiz)"
    if (ah and bh) or (al and bl):
        return "uyumlu", "uyumlu (teyitli kırılım)"
    return "yok", "sapma yok"


# ------------------------------------------------------------------ Gann Square of 9
def gann(price, sym):
    """Levels at +/-45,90,135,180 degrees from `price` (last daily close) on the Square of 9: (sqrt(P) +/- deg/180)^2.
    EURUSD is scaled x10000 before the root (and back after)."""
    sc = 10000.0 if (sym == "EURUSD" or (sym not in ("XAUUSD", "US100", "BTC") and price < 10)) else 1.0
    r = math.sqrt(price * sc)
    out = {}
    for deg in (45, 90, 135, 180):
        out[f"+{deg}"] = (r + deg / 180) ** 2 / sc
        out[f"-{deg}"] = max(r - deg / 180, 0) ** 2 / sc
    return out


# ------------------------------------------------------------------ aggregation
def weekly(b):
    out = {}
    for x in b:
        d = datetime.fromtimestamp(x["t"], timezone.utc); k = d.isocalendar()[:2]
        if k not in out:
            out[k] = dict(x)
        else:
            y = out[k]; y["h"] = max(y["h"], x["h"]); y["l"] = min(y["l"], x["l"]); y["c"] = x["c"]
    return [out[k] for k in sorted(out)]


def monthly(b):
    out = {}
    for x in b:
        d = datetime.fromtimestamp(x["t"], timezone.utc); k = (d.year, d.month)
        if k not in out:
            out[k] = dict(x)
        else:
            y = out[k]; y["h"] = max(y["h"], x["h"]); y["l"] = min(y["l"], x["l"]); y["c"] = x["c"]
    return [out[k] for k in sorted(out)]


# ------------------------------------------------------------------ pools / zones / plan
PAD_ZONE, PAD_SL, MAXD = 0.15, 0.08, 1.5


def _round(x, sym):
    step = {"XAUUSD": 1, "US100": 5, "EURUSD": 0.0001, "BTC": 10}.get(sym)
    if step is None:  # any other instrument (islem_kontrol): step by price magnitude
        ax = abs(x)
        step = 10 if ax >= 20000 else 1 if ax >= 1000 else 0.1 if ax >= 100 else 0.01 if ax >= 10 else 0.0001 if ax >= 1 else 0.00001
    return round(round(x / step) * step, 6)


def pools(d, sym, a, mode):
    """mode 'normal' = daily+weekly pools; 'data' = weekly+monthly. -> list of (px, name) sorted."""
    w, m = weekly(d), monthly(d)
    P = []
    if mode == "normal":
        P += [(d[-2]["h"], "PDH"), (d[-2]["l"], "PDL")]
        hs, ls = swings(d[-40:-1], 2)
        tol = 0.1 * a
        for i, (_, px) in enumerate(hs[-6:]):
            for _, px2 in hs[-6:][i + 1:]:
                if abs(px - px2) <= tol:
                    P.append(((px + px2) / 2, "EQH"))
        for i, (_, px) in enumerate(ls[-6:]):
            for _, px2 in ls[-6:][i + 1:]:
                if abs(px - px2) <= tol:
                    P.append(((px + px2) / 2, "EQL"))
    if len(w) >= 2:
        P += [(w[-2]["h"], "PWH"), (w[-2]["l"], "PWL")]
    P += [(w[-1]["h"], "CWH"), (w[-1]["l"], "CWL")]
    if mode == "data" and len(m) >= 2:
        P += [(m[-2]["h"], "PMH"), (m[-2]["l"], "PML"), (m[-1]["h"], "CMH"), (m[-1]["l"], "CML")]
    P.sort()
    merged = []
    for px, nm in P:  # merge pools closer than 0.1 ATR
        if merged and px - merged[-1][0] <= 0.1 * a:
            merged[-1] = ((merged[-1][0] + px) / 2, merged[-1][1] + "+" + nm if nm not in merged[-1][1] else merged[-1][1])
        else:
            merged.append((px, nm))
    return merged


def zones(d, sym, last, a, data_day):
    """-> dict with igne_long/short zones, SL, pools used, far notes."""
    notes = []
    mode = "data" if data_day else "normal"
    P = pools(d, sym, a, mode)
    up = [p for p in P if p[0] > last + 0.05 * a]
    dn = [p for p in P if p[0] < last - 0.05 * a]
    at = [p for p in P if abs(p[0] - last) <= 0.05 * a]   # a pool being tested right now
    upn = [p for p in up if p[0] - last <= MAXD * a]; dnn = [p for p in dn if last - p[0] <= MAXD * a]
    if data_day and (not upn or not dnn):
        P2 = pools(d, sym, a, "normal")
        if not upn:
            upn = [p for p in P2 if p[0] > last + 0.05 * a and p[0] - last <= MAXD * a]
            notes.append("⚠️ Uzak seviye: yukarıda haftalık/aylık havuz uzak (>1,5 ATR), haftalık+günlük havuz kullanıldı")
        if not dnn:
            dnn = [p for p in P2 if p[0] < last - 0.05 * a and last - p[0] <= MAXD * a]
            notes.append("⚠️ Uzak seviye: aşağıda haftalık/aylık havuz uzak (>1,5 ATR), haftalık+günlük havuz kullanıldı")
        P = sorted(set(P) | set(P2))
    far_up = [p for p in P if p[0] - last > MAXD * a]; far_dn = [p for p in P if last - p[0] > MAXD * a]
    upn.sort(); dnn.sort(reverse=True)
    res = {"notes": notes}
    # short zone (above)
    if upn:
        p1 = upn[0]; p2 = next((p for p in upn[1:] if p[0] - p1[0] <= 1.0 * a), None)
        lo = p1[0]; hi = p2[0] if p2 else p1[0] + PAD_ZONE * a
        nxt = next((p for p in sorted(P) if p[0] > hi + 0.05 * a and p[0] - hi <= 1.0 * a), None)
        sl = (nxt[0] if nxt else hi + 0.5 * a) + PAD_SL * a
        res["short"] = {"zone": [_round(lo, sym), _round(hi, sym)], "sl": _round(sl, sym), "pools": p1[1] + ((" / " + p2[1]) if p2 else "")}
    if dnn:
        p1 = dnn[0]; p2 = next((p for p in dnn[1:] if p1[0] - p[0] <= 1.0 * a), None)
        hi = p1[0]; lo = p2[0] if p2 else p1[0] - PAD_ZONE * a
        nxt = next((p for p in sorted(P, reverse=True) if p[0] < lo - 0.05 * a and lo - p[0] <= 1.0 * a), None)
        sl = (nxt[0] if nxt else lo - 0.5 * a) - PAD_SL * a
        res["long"] = {"zone": [_round(lo, sym), _round(hi, sym)], "sl": _round(sl, sym), "pools": p1[1] + ((" / " + p2[1]) if p2 else "")}
    elif at:   # price sits on a pool: sweep zone just under it
        p1 = at[0]
        res["long"] = {"zone": [_round(p1[0] - 0.5 * a, sym), _round(p1[0], sym)], "sl": _round(p1[0] - 0.5 * a - PAD_SL * a - 0.3 * a, sym), "pools": p1[1] + " (süpürme)"}
    if "short" not in res and at:
        p1 = at[0]
        res["short"] = {"zone": [_round(p1[0], sym), _round(p1[0] + 0.5 * a, sym)], "sl": _round(p1[0] + 0.5 * a + PAD_SL * a + 0.3 * a, sym), "pools": p1[1] + " (süpürme)"}
    res["far_up"] = far_up; res["far_dn"] = far_dn
    res["all_pools"] = P
    return res


def tps(side, entry, a, levels):
    cands = sorted(set(levels))
    if side == "short":
        below = [x for x in cands if x <= entry - 0.5 * a]; below.sort(reverse=True)
        t1 = below[0] if below else None
        t2 = next((x for x in below[1:] if t1 is not None and t1 - x >= 0.3 * a), None)
    else:
        above = [x for x in cands if x >= entry + 0.5 * a]; above.sort()
        t1 = above[0] if above else None
        t2 = next((x for x in above[1:] if t1 is not None and x - t1 >= 0.3 * a), None)
    return t1, t2


# ------------------------------------------------------------------ full analysis
def analyze(sym, d, data_day=False, live=None, smt_pairs=None):
    """d: daily bars (last = live day). Returns dict (numbers only) or {'error':..}."""
    if len(d) < 60:
        return {"symbol": sym, "error": "yetersiz veri"}
    last = float(live) if live else d[-1]["c"]
    closed = d[:-1]                       # fully closed days
    cl = [x["c"] for x in d[:-1]] + [last]
    a = atr(closed)
    prev = closed[-1]
    out = {"symbol": sym, "last": last, "prev_close": prev["c"], "chg_pct": (last / prev["c"] - 1) * 100, "atr": a}
    e20, e50, e200 = (ema(cl, n)[-1] for n in (20, 50, 200))
    out.update(ema20=e20, ema50=e50, ema200=e200 if len(cl) >= 200 else None, sma50=sma(cl, 50), sma200=sma(cl, 200),
               rsi=rsi(cl), macd=macd(cl))
    out["pivot"] = pivots(prev["h"], prev["l"], prev["c"])
    w = weekly(d)
    out["pivot_w"] = pivots(w[-2]["h"], w[-2]["l"], w[-2]["c"]) if len(w) >= 2 else None
    out["fib"] = fib(d)
    out["candle"] = candle(prev, closed[-2]); out["candle_today"] = candle(d[-1], prev)
    out["structure"], out["struct_event"], out["swing_hl"] = structure(d)
    out["gann"] = gann(prev["c"], sym)
    out["pdh"], out["pdl"] = prev["h"], prev["l"]
    out["smt"] = {}
    for name, bb, inv in (smt_pairs or []):
        out["smt"][name] = smt(d, bb, inv)
    # decision
    sc = 0
    sc += 1 if last > e20 else -1; sc += 1 if last > e50 else -1
    sc += 1 if e20 > e50 else -1
    if out["rsi"] is not None:
        sc += 1 if out["rsi"] > 55 else -1 if out["rsi"] < 45 else 0
    if out["macd"]:
        sc += 1 if out["macd"][2] > 0 else -1
    sc += 1 if out["structure"].startswith("yüks") else -1 if out["structure"].startswith("düş") else 0
    out["score"] = sc
    out["bias"] = "boğa" if sc >= 3 else "ayı" if sc <= -3 else "yatay"
    z = zones(d, sym, last, a, data_day); out["zones"] = z
    lv = [p[0] for p in z["all_pools"]] + [out["pivot"][k] for k in ("S1", "S2", "R1", "R2")] + list(out["fib"]["lv"].values())
    for side in ("short", "long"):
        if side in z:
            zz = z[side]; entry = zz["zone"][0] if side == "short" else zz["zone"][1]
            t1, t2 = tps(side, entry, a, lv)
            zz.update(entry=entry, tp1=_round(t1, sym) if t1 is not None else None, tp2=_round(t2, sym) if t2 is not None else None)
            zz["inside"] = zz["zone"][0] - 0.05 * a <= last <= zz["zone"][1] + 0.05 * a
            zz["dist_atr"] = abs(entry - last) / a
    return out


def decision(r):
    """-> (karar, aciklama) from bias + zones."""
    from masa_lib import fmt
    b = r["bias"]; z = r["zones"]; rsi_v = r.get("rsi"); sym = r["symbol"]
    if b == "ayı" and "short" in z:
        s = z["short"]
        if s["inside"]:
            return "İŞLEM AL: SAT", "fiyat short iğne bölgesinde; 30dk gövde kapanışı teyidiyle"
        extra = " (aşırı satım, aşağıda kovalama yok)" if rsi_v is not None and rsi_v < 30 else ""
        return f"BEKLE → SAT {fmt(s['entry'], sym)}'ten", "bekleyen emir" + extra
    if b == "boğa" and "long" in z:
        s = z["long"]
        if s["inside"]:
            return "İŞLEM AL: AL", "fiyat long iğne bölgesinde; 30dk gövde kapanışı teyidiyle"
        extra = " (aşırı alım, yukarıda kovalama yok)" if rsi_v is not None and rsi_v > 70 else ""
        return f"BEKLE → AL {fmt(s['entry'], sym)}'ten", "bekleyen emir" + extra
    return "BEKLE", "yön net değil"



# ------------------------------------------------------------------ DXY context (not a traded instrument; daily only)
DXY_INVERSE = frozenset(("XAUUSD", "EURUSD", "US100", "BTC", "ETH"))


def dxy_from_bars(d, live=None):
    """Daily DXY snapshot from bars (last bar may be the live day). Numbers only; None if too short."""
    if not d or len(d) < 25:
        return None
    last = float(live) if live else d[-1]["c"]
    closed = d[:-1] if len(d) >= 2 else d
    if not closed:
        return None
    prev = closed[-1]
    cl = [x["c"] for x in closed] + [last]
    e20 = ema(cl, 20)[-1]
    e50 = ema(cl, 50)[-1] if len(cl) >= 50 else None
    e200 = ema(cl, 200)[-1] if len(cl) >= 200 else None
    rsi14 = rsi(cl)
    pv = pivots(prev["h"], prev["l"], prev["c"])
    lv = [(k, pv[k]) for k in ("P", "S1", "S2", "S3", "R1", "R2", "R3")]
    near_s = max(((k, v) for k, v in lv if v < last), key=lambda x: x[1], default=(None, None))
    near_r = min(((k, v) for k, v in lv if v > last), key=lambda x: x[1], default=(None, None))
    chg = (last / prev["c"] - 1) * 100
    if e50 is not None and last > e20 > e50:
        ema_trend = "yükseliş"
    elif e50 is not None and last < e20 < e50:
        ema_trend = "düşüş"
    else:
        ema_trend = "yatay"
    sc = 0
    sc += 1 if last > e20 else -1
    if e50 is not None:
        sc += 1 if last > e20 > e50 else -1 if last < e20 < e50 else 0
    sc += 1 if last > pv["P"] else -1
    if rsi14 is not None:
        sc += 1 if rsi14 > 55 else -1 if rsi14 < 45 else 0
    if chg > 0.15:
        sc += 1
    elif chg < -0.15:
        sc -= 1
    state = "güçleniyor" if sc >= 3 else "zayıflıyor" if sc <= -3 else "yatay"
    strong_up = last > e20 and last > pv["P"] and rsi14 is not None and rsi14 > 55 and state == "güçleniyor"
    strong_down = last < e20 and last < pv["P"] and rsi14 is not None and rsi14 < 45 and state == "zayıflıyor"
    return {"px": last, "prev_close": prev["c"], "chg": chg, "ema20": e20, "ema50": e50, "ema200": e200,
            "rsi": rsi14, "pivot": pv, "near_s": near_s, "near_r": near_r, "ema_trend": ema_trend,
            "state": state, "strong_up": strong_up, "strong_down": strong_down}


def apply_dxy(karar, aciklama, sym, dxy):
    """Deterministic DXY filter for inverse (or mostly inverse) symbols.
    -> (karar, aciklama, rel, overrode). rel: teyit | celisiyor | notr | yok.
    Strong contradiction (above/below EMA20 and daily pivot, RSI><55, state güçleniyor/zayıflıyor)
    turns AL/SAT and BEKLE→AL/SAT into BEKLE. Mild mismatch only labels the call."""
    if not dxy or sym not in DXY_INVERSE:
        return karar, aciklama, "yok", False
    side = None
    if "İŞLEM AL: SAT" in karar or karar.startswith("BEKLE → SAT"):
        side = "SAT"
    elif "İŞLEM AL: AL" in karar or karar.startswith("BEKLE → AL"):
        side = "AL"
    if side is None:
        return karar, aciklama, "notr", False
    # Inverse: rising DXY is bearish for the symbol (US100/BTC: mostly inverse / risk).
    strong_contra = (side == "AL" and dxy.get("strong_up")) or (side == "SAT" and dxy.get("strong_down"))
    strong_conf = (side == "AL" and dxy.get("strong_down")) or (side == "SAT" and dxy.get("strong_up"))
    mild_contra = (side == "AL" and dxy.get("state") == "güçleniyor") or (side == "SAT" and dxy.get("state") == "zayıflıyor")
    mild_conf = (side == "AL" and dxy.get("state") == "zayıflıyor") or (side == "SAT" and dxy.get("state") == "güçleniyor")
    if strong_conf or mild_conf:
        rel = "teyit"
    elif strong_contra or mild_contra:
        rel = "celisiyor"
    else:
        rel = "notr"
    over = False
    if strong_contra:
        karar, aciklama, over = "BEKLE", "DXY çelişiyor, işlem alınmadı", True
    elif rel == "celisiyor":
        aciklama = (aciklama + "; " if aciklama else "") + "DXY çelişiyor"
    elif rel == "teyit":
        aciklama = (aciklama + "; " if aciklama else "") + "DXY teyit ediyor"
    return karar, aciklama, rel, over
