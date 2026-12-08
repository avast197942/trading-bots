# -*- coding: utf-8 -*-
"""Coinfuty US100 'tahmini likidasyon' modeli (Coinfuty modeli tahmini).

Coinfuty haritayı tarayıcıda, kendi PUBLIC API'sinden (giriş/token yok) aldığı fiyat + açık pozisyon (OI) + long/short oranı
mumlarından hesaplıyor. Bu dosya o hesabın (Coinfuty'nin herkese açık sayfa JS'indeki buildLiqHeatmap) Python karşılığıdır:
OI artışı -> kaldıraç merdiveniyle (3x..100x) likidasyon fiyatlarına dağıtılır, fiyat o bölgeden geçince temizlenir.
Son sütun = şu anki tahmini likidasyon yoğunluğu. Başsız tarayıcı gerekmez; saf Python, ~0.1 sn hesap.
Veri yoksa / hata varsa None döner (rapor bozulmaz).
"""
import json
import math
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.coinfuty.com/functions/v1/api/v1"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

LADDER = [(3, .10), (5, .15), (10, .20), (25, .25), (50, .15), (100, .15)]  # 'balanced' (4h ve üstü, 'Auto')
P = dict(mmr=.005, churn=.03, churn_cap=.02, ls_clamp=(.35, .65), clear=.7, oi_glitch=.25, bins=480, pad=.15,
         vol_fb=.1, oi_pin=2.0)


def _get(path, timeout=10):
    req = urllib.request.Request(API + "/" + path, headers={"User-Agent": UA, "x-region": "us-west-1", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _rows(d):
    cols = d["meta"]["columns"]
    return [dict(zip(cols, r)) for r in d["data"]]


def _add(w, lo, step, nb, plo, phi, amt):
    """Tutarı fiyat aralığına (plo..phi) kutulara yay; sığmayan kısmı döndür."""
    if amt <= 0:
        return 0.0
    if not phi > plo:
        i = math.floor((plo - lo) / step)
        if 0 <= i < nb:
            w[i] += amt
            return 0.0
        return amt
    o = (plo - lo) / step
    s = (phi - lo) / step
    u = amt / (s - o)
    placed = 0.0
    for t in range(max(0, math.floor(o)), min(nb - 1, math.floor(s)) + 1):
        ln = min(s, t + 1) - max(o, t)
        if ln <= 0:
            continue
        x = u * ln
        w[t] += x
        placed += x
    return amt - placed


def build(price, oi, ls, seed_price, seed_oi, ladder=LADDER, p=P):
    """price/seed_price: [{ts,open,high,low,close,volume_usd}], oi/seed_oi: [{ts,close}], ls: [{ts,ratio}]. -> (lo, step, bins)"""
    nb = p["bins"]
    pad = p["pad"]
    umin = min(l for l, _ in ladder)
    c = pad if pad is not None else 1 / umin + p["mmr"] + .01
    hmin = min(x["low"] for x in price)
    hmax = max(x["high"] for x in price)
    lo = hmin * (1 - c)
    step = (hmax * (1 + c) - lo) / nb
    if not step > 0:
        return None
    oim = {x["ts"]: x["close"] for x in (seed_oi or [])}
    oim.update({x["ts"]: x["close"] for x in oi})
    lsm = {x["ts"]: x["ratio"] for x in ls if x.get("ratio") is not None}
    w = [0.0] * nb
    st = {"k": None, "v": 0.0}  # v: kutu aralığı dışına taşan tutar

    def R(cd):
        i = max(0, math.floor((cd["low"] - lo) / step))
        o = min(nb - 1, math.floor((cd["high"] - lo) / step))
        for j in range(i, o + 1):
            w[j] *= (1 - p["clear"])
        vol = cd.get("volume_usd") or 0.0
        u = oim.get(cd["ts"])
        k = st["k"]
        cflag = False
        if u is not None and k is not None and k > 0:
            e = u - k
            glitch = abs(e) > p["oi_glitch"] * k
            if glitch:
                e = 0
            cflag = not glitch
            n = p["churn"] * vol
            if p["churn_cap"] is not None and u > 0:
                n = min(n, p["churn_cap"] * u)
            new = max(e, 0) + n
        else:
            new = p["vol_fb"] * vol
            cflag = u is not None
        if u is not None:
            st["k"] = u
        h = lsm.get(cd["ts"])
        f = min(max(h / (1 + h), p["ls_clamp"][0]), p["ls_clamp"][1]) if (h is not None and h > 0) else .5

        def M(t):
            lg = t * f
            sh = t - lg
            for lev, wt in ladder:
                inv = 1 / lev
                st["v"] += _add(w, lo, step, nb, cd["low"] * (1 - inv + p["mmr"]), cd["high"] * (1 - inv + p["mmr"]), lg * wt)
                st["v"] += _add(w, lo, step, nb, cd["low"] * (1 + inv - p["mmr"]), cd["high"] * (1 + inv - p["mmr"]), sh * wt)

        if new > 0:
            M(new)
        if p["oi_pin"] is not None and u is not None and cflag:
            cap = max(0.0, p["oi_pin"] * u)
            tot = st["v"] + sum(w)
            if tot > cap and tot > 0:
                r = cap / tot
                for j in range(nb):
                    w[j] *= r
                st["v"] *= r
            elif tot < cap:
                M(cap - tot)

    # tohum (günlük mumlar, pencere öncesi)
    t0 = price[0]["ts"]
    sp = seed_price or []
    for i, n in enumerate(sp):
        gaps = [g for g in ((n["ts"] - sp[i - 1]["ts"]) if i > 0 else None, (sp[i + 1]["ts"] - n["ts"]) if i + 1 < len(sp) else None) if g is not None]
        gap = min(gaps) if gaps else 0
        dt = gap if gap > 0 else 864e5
        if n["ts"] + dt <= t0:
            R(n)
    for cd in price:
        R(cd)
    return lo, step, w


def _smooth(w, r=2):
    n = len(w)
    out = [0.0] * n
    for i in range(n):
        a, b = max(0, i - r), min(n, i + r + 1)
        out[i] = sum(w[a:b]) / (2 * r + 1)
    return out


def top_zones(lo, step, w, last, n=3, min_sep=.005):
    """Fiyatın altında (long) ve üstünde (short) en güçlü n bölge: [(fiyat, güç 0..1)] (güç = gösterilen en büyük bölgeye göre)."""
    sm = _smooth(w)
    peaks = [(sm[i], lo + (i + .5) * step) for i in range(1, len(sm) - 1) if sm[i] > 0 and sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1]]
    peaks.sort(reverse=True)

    def pick(cond):
        got = []
        for v, px in peaks:
            if not cond(px) or abs(px - last) / last < .001:
                continue
            if all(abs(px - g[1]) / last >= min_sep for g in got):
                got.append((v, px))
            if len(got) >= n:
                break
        return got
    lg, sh = pick(lambda x: x < last), pick(lambda x: x > last)
    mx = max([v for v, _ in lg + sh] or [1])
    return ([(px, v / mx) for v, px in lg], [(px, v / mx) for v, px in sh])


def hesapla():
    """Canlı veriyle tahmini US100 likidasyon bölgeleri: {'fiyat','long':[(fiyat,güç)],'short':[...],'zaman'} veya None."""
    try:
        now = int(time.time() * 1000)
        f = now - 3110400000   # 36 gün 4s pencere
        s = now - 10368000000  # 120 gün 1g tohum
        jobs = {
            "p4": f"ohlc/price/US100?tf=4h&limit=1000&from={f}",
            "o4": f"ohlc/oi/US100?tf=4h&limit=1000&from={f}&margin=total",
            "l4": f"ohlc/long_short/US100?tf=4h&limit=1000&from={f}",
            "p1": f"ohlc/price/US100?tf=1d&limit=1000&from={s}&to={f}",
            "o1": f"ohlc/oi/US100?tf=1d&limit=1000&from={s}&to={f}&margin=total",
        }
        with ThreadPoolExecutor(5) as ex:
            futs = {k: ex.submit(_get, v) for k, v in jobs.items()}
            d = {k: _rows(v.result(timeout=15)) for k, v in futs.items()}
        price = [r for r in d["p4"] if r["high"] and r["low"] and r["close"]]
        if len(price) < 30 or not d["o4"]:
            return None
        res = build(price, d["o4"], d["l4"], [r for r in d["p1"] if r["high"] and r["low"] and r["close"]], d["o1"])
        if not res:
            return None
        lo, step, w = res
        last = price[-1]["close"]
        lg, sh = top_zones(lo, step, w, last)
        if not lg and not sh:
            return None
        return {"fiyat": last, "long": lg, "short": sh, "zaman": price[-1]["ts"]}
    except Exception:
        return None
