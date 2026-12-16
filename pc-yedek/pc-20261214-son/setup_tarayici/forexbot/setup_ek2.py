# -*- coding: utf-8 -*-
"""Setup Tarayıcı ek göstergeler (2. tur): genel işlem analizinde kullanılan ama Setup Tarayıcı'da olmayanlar.
Bollinger, Ichimoku, ADX, FVG, likidite süpürme (sweep) mantığı islem_kontrol.py'den SALT OKUNUR kopyadır (o dosya değiştirilmez).
Ayrıca EMA200, SMA50/200, haftalık eğilim, aylık seviyeler, 52 hafta tepe/dip. Katkı toplamı -12..+15 ile sınırlıdır."""
import math, os, sys

def _ind():
    try:
        import masa_ind as I
        return I
    except Exception:
        mh = os.environ.get("MASA_HOME")
        if mh and mh not in sys.path: sys.path.append(mh)
        try:
            import masa_ind as I
            return I
        except Exception:
            return None

def _fp(x, sembol):
    if x is None: return "?"
    try:
        import masa_lib as M
        return M.fmt(x, sembol)
    except Exception:
        return f"{x:.2f}"

# ---------------- islem_kontrol.py kopyaları (salt okunur) ----------------
def bollinger(c, n=20, k=2.0):
    if len(c) < n + 5:
        return None
    def one(w):
        m = sum(w) / n; sd = math.sqrt(sum((x - m) ** 2 for x in w) / n); return m, sd
    m, sd = one(c[-n:]); up, lo = m + k * sd, m - k * sd
    bws = []
    for i in range(n, len(c) + 1):
        mm, ss = one(c[i - n:i]); bws.append(2 * k * ss / mm if mm else 0)
    bw = bws[-1]; last = bws[-120:]
    return {"mid": m, "up": up, "lo": lo, "pb": (c[-1] - lo) / (up - lo) if up > lo else 0.5, "bw": bw, "rank": sum(1 for x in last if x <= bw) / len(last)}

def ichimoku(b):
    n = len(b)
    if n < 80:
        return None
    def mid(i, p):
        seg = b[i - p + 1:i + 1]
        return (max(x["h"] for x in seg) + min(x["l"] for x in seg)) / 2
    i = n - 1; t, k = mid(i, 9), mid(i, 26); j = i - 26
    sa, sb = (mid(j, 9) + mid(j, 26)) / 2, mid(j, 52)
    c = b[-1]["c"]
    pos = "bulutun üstünde" if c > max(sa, sb) else "bulutun altında" if c < min(sa, sb) else "bulutun içinde"
    return {"tenkan": t, "kijun": k, "pos": pos, "tk": "Tenkan>Kijun" if t > k else "Tenkan<Kijun"}

def adx(b, n=14):
    if len(b) < 2 * n + 3:
        return None
    tr, pd, md = [], [], []
    for i in range(1, len(b)):
        up = b[i]["h"] - b[i - 1]["h"]; dn = b[i - 1]["l"] - b[i]["l"]
        pd.append(up if up > dn and up > 0 else 0.0); md.append(dn if dn > up and dn > 0 else 0.0)
        tr.append(max(b[i]["h"] - b[i]["l"], abs(b[i]["h"] - b[i - 1]["c"]), abs(b[i]["l"] - b[i - 1]["c"])))
    st, sp, sm = sum(tr[:n]), sum(pd[:n]), sum(md[:n]); dx = []
    for i in range(n, len(tr) + 1):
        if i > n:
            st = st - st / n + tr[i - 1]; sp = sp - sp / n + pd[i - 1]; sm = sm - sm / n + md[i - 1]
        dip, dim = 100 * sp / st if st else 0, 100 * sm / st if st else 0
        dx.append((100 * abs(dip - dim) / (dip + dim) if dip + dim else 0, dip, dim))
    a = sum(x[0] for x in dx[:n]) / n
    for x in dx[n:]:
        a = (a * (n - 1) + x[0]) / n
    return {"adx": a, "dip": dx[-1][1], "dim": dx[-1][2]}

def fvg(b, last, look=40):
    bull = bear = None
    n = len(b)
    for i in range(max(2, n - look), n - 1):
        lo_gap, hi_gap = b[i - 2]["h"], b[i]["l"]
        if hi_gap > lo_gap and min(x["l"] for x in b[i + 1:]) > lo_gap and hi_gap < last:
            bull = (lo_gap, hi_gap)
        lo2, hi2 = b[i]["h"], b[i - 2]["l"]
        if hi2 > lo2 and max(x["h"] for x in b[i + 1:]) < hi2 and lo2 > last:
            if bear is None:
                bear = (lo2, hi2)
    return bull, bear

def sweep(d):
    if len(d) < 14:
        return None
    x = d[-2]; prev = d[-12:-2]
    ph, pl = max(p["h"] for p in prev), min(p["l"] for p in prev)
    if x["h"] > ph and x["c"] < ph:
        return ("ayı", "dünkü mum üst likiditeyi süpürüp döndü")
    if x["l"] < pl and x["c"] > pl:
        return ("boğa", "dünkü mum alt likiditeyi süpürüp döndü")
    return None

def haftalik_egilim(w, live):
    """islem_kontrol.haftalik_analiz skor mantığı (EMA20/50, RSI, MACD, yapı)."""
    I = _ind()
    if not I or not w or len(w) < 30 or not live:
        return None
    cl = [x["c"] for x in w[:-1]] + [live]
    e20 = I.ema(cl, 20)[-1]; e50 = I.ema(cl, 50)[-1] if len(cl) >= 50 else None
    r, m = I.rsi(cl), I.macd(cl)
    st, _, _ = I.structure(w)
    sc = 1 if live > e20 else -1
    if e50 is not None: sc += 1 if e20 > e50 else -1
    if r is not None: sc += 1 if r > 52 else -1 if r < 48 else 0
    if m: sc += 1 if m[2] > 0 else -1
    sc += 1 if st.startswith("yüks") else -1 if st.startswith("düş") else 0
    return {"score": sc, "bias": "boğa" if sc >= 2 else "ayı" if sc <= -2 else "yatay"}

def gostergeleri_hesapla(d, live, haftalik):
    """d: günlük barlar. -> dict (hesaplanamayan None)."""
    out = {}
    if not d or len(d) < 30 or not live:
        return out
    cl = [x["c"] for x in d[:-1]] + [live]
    dd = d[:-1] + [dict(d[-1], c=live)]
    for ad, fn in (("bb", lambda: bollinger(cl)), ("ichi", lambda: ichimoku(dd)), ("adx", lambda: adx(d[:-1])),
                   ("fvg", lambda: fvg(d[:-1], live)), ("sweep", lambda: sweep(d)),
                   ("haftalik", lambda: haftalik_egilim(haftalik, live))):
        try: out[ad] = fn()
        except Exception: out[ad] = None
    I = _ind()
    try:
        w = I.weekly(d) if I else []
        out["h52"] = max(x["h"] for x in w[-52:]) if w else None
        out["l52"] = min(x["l"] for x in w[-52:]) if w else None
    except Exception:
        out["h52"] = out["l52"] = None
    try:
        m = I.monthly(d) if I else []
        lv = []
        if len(m) >= 2:
            pm = I.pivots(m[-2]["h"], m[-2]["l"], m[-2]["c"])
            lv += [(pm[k], "A-" + k) for k in ("S1", "R1", "P")] + [(m[-2]["h"], "PMH"), (m[-2]["l"], "PML"), (m[-1]["o"], "Aylık açılış")]
        out["aylik"] = lv
    except Exception:
        out["aylik"] = []
    return out

def _isaret(x):
    return " ✅" if x > 0 else " ❌" if x < 0 else ""

def ek_gostergeler(sembol, yon, tf, g):
    """-> (puan, [satirlar], {gosterge: puan})"""
    satir, det = [], {}
    fiyat, atr = tf.get("last"), tf.get("atr")
    if not fiyat or not atr:
        return 0, ["📚 Ek göstergeler: veri yok"], {}
    lng = yon == "long"; h = 1 if lng else -1
    g = g or {}

    # EMA200 / SMA50 / SMA200 (uzun vadeli ortalamalar)
    p = 0; par = []
    for ad, key in (("EMA200", "ema200"), ("SMA50", "sma50"), ("SMA200", "sma200")):
        v = tf.get(key)
        if v:
            ust = fiyat > v; p += 1 if ust == lng else -1
            par.append(f"{ad} {'üstü' if ust else 'altı'}")
        else:
            par.append(f"{ad} veri yok")
    p = max(-3, min(3, p)); det["uzun_ortalama"] = p
    satir.append("📈 " + " · ".join(par) + _isaret(p))

    # Haftalık eğilim
    hf = g.get("haftalik")
    if hf:
        s = hf["score"]
        p = 3 if s * h >= 2 else -3 if s * h <= -2 else 0
        satir.append(f"🗓️ Haftalık eğilim {hf['bias']} ({s:+d})" + _isaret(p))
    else:
        p = 0; satir.append("🗓️ Haftalık eğilim: veri yok")
    det["haftalik_egilim"] = p

    # Ichimoku
    ic = g.get("ichi")
    if ic:
        s = 0
        if ic["pos"] == "bulutun üstünde": s = 1 + (1 if ic["tk"] == "Tenkan>Kijun" else 0)
        elif ic["pos"] == "bulutun altında": s = -1 - (1 if ic["tk"] == "Tenkan<Kijun" else 0)
        p = s * h
        satir.append(f"☁️ Ichimoku: fiyat {ic['pos']}, {ic['tk']}" + _isaret(p))
    else:
        p = 0; satir.append("☁️ Ichimoku: veri yok")
    det["ichimoku"] = p

    # Bollinger
    bb = g.get("bb")
    if bb:
        pb = bb["pb"]; p = 0; ek = ""
        if (lng and pb > 1.0) or ((not lng) and pb < 0.0):
            p = -2; ek = " – bant dışında, geri çekilme riski"
        elif (lng and pb < 0.0) or ((not lng) and pb > 1.0):
            p = 1; ek = " – karşı bant dışında (tepki alanı)"
        if bb.get("rank") is not None and bb["rank"] <= 0.2: ek += " – bantlar dar (sıkışma)"
        satir.append(f"📏 Bollinger %B {pb * 100:.0f}" + ek + _isaret(p))
    else:
        p = 0; satir.append("📏 Bollinger: veri yok")
    det["bollinger"] = p

    # ADX
    ax = g.get("adx")
    if ax:
        p = 0
        if ax["adx"] < 18: p = -1
        elif ax["adx"] >= 25: p = 2 if ((ax["dip"] > ax["dim"]) == lng) else -2
        satir.append(f"💪 ADX {ax['adx']:.0f} (+DI {ax['dip']:.0f} / -DI {ax['dim']:.0f})" + (" – trend zayıf" if ax["adx"] < 18 else "") + _isaret(p))
    else:
        p = 0; satir.append("💪 ADX: veri yok")
    det["adx"] = p

    # FVG
    fv = g.get("fvg")
    p = 0
    if fv:
        bull, bear = fv
        if lng and bull and fiyat - bull[1] <= 0.5 * atr: p = 2; satir.append(f"🕳️ FVG destek {_fp(bull[0], sembol)}–{_fp(bull[1], sembol)} yakın ✅")
        elif (not lng) and bear and bear[0] - fiyat <= 0.5 * atr: p = 2; satir.append(f"🕳️ FVG direnç {_fp(bear[0], sembol)}–{_fp(bear[1], sembol)} yakın ✅")
        elif lng and bear and bear[0] - fiyat <= 0.3 * atr: p = -1; satir.append("🕳️ Üstte yakın FVG direnci ❌")
        elif (not lng) and bull and fiyat - bull[1] <= 0.3 * atr: p = -1; satir.append("🕳️ Altta yakın FVG desteği ❌")
    det["fvg"] = p

    # Likidite süpürme
    sw = g.get("sweep")
    p = 0
    if sw:
        p = 3 if ((sw[0] == "boğa") == lng) else -3
        satir.append("💧 " + sw[1] + _isaret(p))
    det["sweep"] = p

    # Aylık seviyeler
    ay = g.get("aylik") or []
    p = 0
    if ay:
        alt = max([x for x in ay if x[0] <= fiyat], key=lambda x: x[0], default=None)
        ust = min([x for x in ay if x[0] > fiyat], key=lambda x: x[0], default=None)
        if lng and alt and fiyat - alt[0] <= 0.3 * atr: p = 2; satir.append(f"📆 Aylık {alt[1]} {_fp(alt[0], sembol)} destek yakın ✅")
        elif (not lng) and ust and ust[0] - fiyat <= 0.3 * atr: p = 2; satir.append(f"📆 Aylık {ust[1]} {_fp(ust[0], sembol)} direnç yakın ✅")
        elif lng and ust and ust[0] - fiyat <= 0.2 * atr: p = -1; satir.append(f"📆 Aylık {ust[1]} {_fp(ust[0], sembol)} direnç hemen üstte ❌")
        elif (not lng) and alt and fiyat - alt[0] <= 0.2 * atr: p = -1; satir.append(f"📆 Aylık {alt[1]} {_fp(alt[0], sembol)} destek hemen altta ❌")
    det["aylik"] = p

    # 52 hafta tepe/dip
    h52, l52 = g.get("h52"), g.get("l52")
    p = 0
    if h52 and l52:
        if lng and h52 - fiyat <= 0.3 * atr and fiyat <= h52: p = -1; satir.append("🏔️ 52 hf. tepe yakın (direnç) ❌")
        elif (not lng) and fiyat - l52 <= 0.3 * atr and fiyat >= l52: p = -1; satir.append("🏔️ 52 hf. dip yakın (destek) ❌")
    det["h52"] = p

    toplam = max(-12, min(15, sum(det.values())))
    satir.insert(0, f"📚 <b>Ek göstergeler (ort./haftalık/Ichimoku/Bollinger/ADX/FVG):</b> {toplam:+d}")
    return toplam, satir, det
