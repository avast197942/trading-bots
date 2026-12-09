"""XAUUSD / NAS100 için 'Ortalama Long/Short (canlı kaynaklar)' + '1D/4H iğne tahmini'. Yalnızca standart kütüphane.
Kullanıcının heatmap_aggregator.py modülü SABİT şablon değerler döndürür (XAU 58/42, NAS 62/38; iğne '%1-2,5' metni), bu yüzden
o sayılar KULLANILMAZ. Burada yalnızca gerçekten canlı dönen kaynaklar ortalamaya girer ve hangileri kullanıldığı yazılır:
  FXSSI current-ratios (retail ortalama), Titan FX pozisyon oranı (yalnız XAUUSD), PumpGlass 'crowd' hesap %,
  Coinperps XAU hesap % (yalnız XAUUSD), Coinfuty XAU L/S oranı (yalnız XAUUSD).
İğne tahmini: canlı vadeli mumlardan (Yahoo GC=F / NQ=F) ATR(14) 1D ve 4H + canlı likidasyon kümeleri (PumpGlass, Coinperps).
Her çağrı kısa zaman aşımı; hata olursa o kaynak atlanır, hiçbiri yoksa [] döner. Asla istisna fırlatmaz."""
import html as _html
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
TIMEOUT = 8
_C = {}

PG = {"XAUUSD": "https://pumpglass.com/heatmap/XAUUSDT", "NAS100": "https://pumpglass.com/heatmap/QQQUSDT"}
CP_XAU = "https://www.coinperps.com/gold-liquidation-heatmap"
CF_XAU = "https://www.coinfuty.com/coin/XAU/liquidation"
YF = {"XAUUSD": "GC=F", "NAS100": "NQ=F"}


def _get(url, headers=None):
    if url in _C:
        return _C[url]
    h = dict(UA)
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=TIMEOUT) as r:
        b = r.read().decode("utf-8", "replace")
    _C[url] = b
    return b


def _text(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h)))


def _num(s):
    return float(s.replace(",", ""))


# ---------------- canlı long/short kaynakları (hesap/pozisyon oranı) ----------------
def _fxssi(sym):
    j = json.loads(_get("https://c.fxssi.com/api/current-ratios", {"Referer": "https://fxssi.com/tools/current-ratio"}))
    return float(j["pairs"][sym]["average"])


def _titan_xau():
    j = json.loads(_get("https://research.titanfx.com/api/order-position-info?symbol=XAUUSD"))
    return float(j["positionRatios"][0])  # açık pozisyon Buy %


def _pumpglass(sym):
    t = _text(_get(PG[sym]))
    m = re.search(r"Trader accounts \(the crowd\):\s*(\d+(?:\.\d+)?)%\s*long", t)
    return float(m.group(1)) if m else None


def _coinperps_xau():
    h = _get(CP_XAU)
    m = re.search(r'data-f="longPct">\s*(\d+(?:\.\d+)?)%', h)
    return float(m.group(1)) if m else None


def _coinfuty_xau():
    t = _text(_get(CF_XAU))
    m = re.search(r"XAU Long/Short All\s+(\d+(?:\.\d+)?)", t)
    if not m:
        return None
    r = float(m.group(1))
    return r / (1 + r) * 100


def _clusters_pumpglass(sym):
    """[(yön 'long'|'short', fiyat, yüzde_uzaklık)] — sayfadaki 'Nearest/Largest long/short cluster' satırları."""
    t = _text(_get(PG[sym]))
    out = []
    for m in re.finditer(r"(?:Nearest|Largest)(?: and largest)? (long|short) cluster\s*\$([\d,\.]+)\s*([+-][\d\.]+)%", t):
        out.append((m.group(1), _num(m.group(2)), float(m.group(3))))
    return out


def _clusters_coinperps():
    t = _text(_get(CP_XAU))
    out = []
    for m in re.finditer(r"Nearest (longs below|shorts above)\s*\$([\d,\.]+)\s*([+−-][\d\.]+)%", t):
        pct = float(m.group(3).replace("−", "-"))
        out.append(("long" if m.group(1).startswith("longs") else "short", _num(m.group(2)), pct))
    return out


# ---------------- fiyat / ATR (Yahoo vadeli mumları) ----------------
def _yahoo(sym, interval, rng):
    j = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{YF[sym]}?interval={interval}&range={rng}"))
    r = j["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    bars = [(h, l, c) for h, l, c in zip(q["high"], q["low"], q["close"]) if None not in (h, l, c)]
    return bars, float(r["meta"]["regularMarketPrice"])


def _atr(bars, n=14):
    trs = []
    for i in range(1, len(bars)):
        h, l, _ = bars[i]
        pc = bars[i - 1][2]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    trs = trs[-n:]
    return sum(trs) / len(trs) if trs else None


def _fmt(p, sym):
    return f"{p:.0f}"


def _parallel(jobs):
    res = {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
        for k, f in futs.items():
            try:
                res[k] = f.result(timeout=TIMEOUT + 4)
            except Exception:
                res[k] = None
    return res


def ozet_satirlari(sym, girinti=""):
    """sym: 'XAUUSD' | 'NAS100'. Dönen liste boş olabilir."""
    if sym not in ("XAUUSD", "NAS100"):
        return []
    try:
        jobs = {"fxssi": lambda: _fxssi(sym), "pg": lambda: _pumpglass(sym), "pgc": lambda: _clusters_pumpglass(sym),
                "d": lambda: _yahoo(sym, "1d", "3mo"), "h4": lambda: _yahoo(sym, "4h", "3mo")}
        if sym == "XAUUSD":
            jobs.update({"titan": _titan_xau, "cp": _coinperps_xau, "cf": _coinfuty_xau, "cpc": _clusters_coinperps})
        r = _parallel(jobs)
        L = []
        # --- ortalama ---
        src = []
        for key, ad in (("fxssi", "FXSSI"), ("titan", "Titan FX pozisyon"), ("pg", "PumpGlass kalabalık"),
                        ("cp", "Coinperps"), ("cf", "Coinfuty")):
            v = r.get(key)
            if isinstance(v, (int, float)) and 0 < v < 100:
                src.append((ad, float(v)))
        if len(src) >= 2:
            avg = sum(v for _, v in src) / len(src)
            L.append(f"{girinti}Ortalama Long/Short (canlı: {', '.join(a for a, _ in src)}): %{avg:.1f} Long / %{100 - avg:.1f} Short")
            L.append(f"{girinti}  " + " | ".join(f"{a} %{v:.0f}" for a, v in src))
        elif len(src) == 1:
            a, v = src[0]
            L.append(f"{girinti}Ortalama Long/Short: tek canlı kaynak ({a}) %{v:.0f} Long / %{100 - v:.0f} Short")
        # --- iğne tahmini ---
        clusters = []
        for key, ad in (("pgc", "PumpGlass"), ("cpc", "Coinperps")):
            for side, _lvl, pct in (r.get(key) or []):
                clusters.append((side, pct, ad))
        price = None
        for key in ("h4", "d"):
            if r.get(key):
                price = r[key][1]
                break
        if price:
            for tf, key in (("1D", "d"), ("4H", "h4")):
                if not r.get(key):
                    continue
                bars = r[key][0]
                atr = _atr(bars[:-1] if len(bars) > 15 else bars)
                if not atr:
                    continue
                atr_pct = atr / price * 100
                parts = []
                for side, lab in (("long", "alt long iğnesi"), ("short", "üst short iğnesi")):
                    sgn = -1 if side == "long" else 1
                    cs = sorted((abs(p), a) for s_, p, a in clusters if s_ == side and sgn * p > 0 and abs(p) > 0.01)
                    if cs and cs[0][0] <= atr_pct:
                        d, ad = cs[0]
                        lvl = price * (1 + sgn * d / 100)
                        parts.append(f"{lab} ~{_fmt(lvl, sym)} ({'-' if sgn < 0 else '+'}{d:.1f}%, {ad} likidasyon kümesi)")
                    else:
                        e = sorted((price * (1 + sgn * 0.5 * atr_pct / 100), price * (1 + sgn * 1.0 * atr_pct / 100)))
                        ek = f"; en yakın küme %{cs[0][0]:.1f} uzakta, ATR dışında" if cs else ""
                        parts.append(f"{lab} ~{_fmt(e[0], sym)}-{_fmt(e[1], sym)} (0,5-1×ATR{ek})")
                L.append(f"{girinti}İğne tahmini {tf} (ATR14 %{atr_pct:.2f} ≈ {_fmt(atr, sym)}, fiyat ~{_fmt(price, sym)}, Yahoo {YF[sym]}): " + " | ".join(parts))
        return L
    except Exception:
        return []


# ---------------- NAS100: PumpGlass QQQUSDT likidasyon kümeleri + emir defteri duvarları (fiyat seviyesi) ----------------
_NUM = r"\$([\d,]+(?:\.\d+)?)"
_PCT = r"([+\-−]\d+(?:\.\d+)?)%"


def _mkt(sz, unit):
    return float(sz.replace(",", "")) * {"K": 1e3, "M": 1e6, "B": 1e9}.get(unit.upper(), 1.0)


def pumpglass_qqq_zonlar():
    """PumpGlass QQQUSDT sayfasının sunucu tarafında yazılmış metninden: {'fiyat': QQQ, 'kumeler': [(qqq_fiyat, yüzde, $büyüklük)],
    'duvarlar': [(taraf 'bid'|'ask', qqq_fiyat, yüzde, $büyüklük, katı)]}. Veri yoksa None. Tarayıcı XHR'ı ya da giriş kullanılmaz."""
    t = _text(_get(PG["NAS100"]))
    m = re.search(r"Within 15% of the price " + _NUM, t)
    if not m:
        return None
    fiyat = _num(m.group(1))
    kum = {}
    for mm in re.finditer(_NUM + r" \(" + _PCT + r", " + _NUM + r"([KMB])\)", t):  # "The largest clusters: $637.10 (-2.0%, $7.5M), ..."
        p = _num(mm.group(1)); pc = float(mm.group(2).replace("−", "-"))
        kum[round(p, 2)] = (p, pc, _mkt(mm.group(3), mm.group(4)))
    for mm in re.finditer(r"(?:Nearest|Largest)(?: and largest)? (?:long|short) cluster " + _NUM + r" " + _PCT + r" " + _NUM + r"([KMB])", t):
        p = _num(mm.group(1)); pc = float(mm.group(2).replace("−", "-"))
        kum[round(p, 2)] = (p, pc, _mkt(mm.group(3), mm.group(4)))
    duv = []
    for mm in re.finditer(r"(?:Largest wall: )?(bid|ask) at " + _NUM + r" \(" + _PCT + r"\), " + _NUM + r"([KMB]), (\d+(?:\.\d+)?)x", t):
        duv.append((mm.group(1), _num(mm.group(2)), float(mm.group(3).replace("−", "-")), _mkt(mm.group(4), mm.group(5)), float(mm.group(6))))
    i = t.find("Walls that stand out right now:")
    if i >= 0:
        seg = t[i:i + 400]
        for mm in re.finditer(_NUM + r" \(" + _PCT + r", " + _NUM + r"([KMB])\), (\d+(?:\.\d+)?)x", seg):
            p = _num(mm.group(1)); pc = float(mm.group(2).replace("−", "-"))
            duv.append(("bid" if pc < 0 else "ask", p, pc, _mkt(mm.group(3), mm.group(4)), float(mm.group(5))))
    if not kum and not duv:
        return None
    return {"fiyat": fiyat, "kumeler": sorted(kum.values(), key=lambda x: x[1]), "duvarlar": duv}


def _usd(v):
    return f"${v / 1e6:.1f}M" if v >= 1e6 else f"${v / 1e3:.0f}K"


def _coinfuty_us100():
    import heatmap_coinfuty_model as CM
    return CM.hesapla()


def nas_zon_satirlari(girinti=""):
    """NAS100 long/short bölgeleri: (1) PumpGlass QQQUSDT likidasyon+emir duvarı, (2) Coinfuty US100 tahmini likidasyon modeli.
    Her kaynak bağımsız; veri gelmeyen kaynak atlanır ve satırda söylenir. Hiçbiri yoksa []."""
    try:
        r = _parallel({"pg": pumpglass_qqq_zonlar, "nq": lambda: _yahoo("NAS100", "1d", "1mo"), "cf": _coinfuty_us100})
        z, nq, cf = r.get("pg"), r.get("nq"), r.get("cf")
        if not nq:
            return []
        nqp = nq[1]
        L = []
        if z:
            k = nqp / z["fiyat"]
            mx = max([s_ for _, _, s_ in z["kumeler"]] or [1])
            cv = lambda qp: qp * k
            parca = lambda items: " | ".join(f"{cv(p):.0f} ({pc:+.1f}%, {_usd(s_)}, güç %{s_ / mx * 100:.0f})" for p, pc, s_ in items)
            lg = sorted([c for c in z["kumeler"] if c[1] < 0], key=lambda c: -c[1])[:3]
            sh = sorted([c for c in z["kumeler"] if c[1] > 0], key=lambda c: c[1])[:3]
            B = [f"{girinti}Heatmap likidasyon bölgeleri (PumpGlass QQQUSDT, canlı; QQQ {z['fiyat']:.2f} → NQ {nqp:.0f} oranıyla çevrildi, x{k:.2f}; güç = en büyük kümeye göre):"]
            if lg:
                B.append(f"{girinti}  LONG likidasyon (fiyatın altı): " + parca(lg))
            if sh:
                B.append(f"{girinti}  SHORT likidasyon (fiyatın üstü): " + parca(sh))
            for tip, ad in (("bid", "alım emri duvarı (bid)"), ("ask", "satım emri duvarı (ask)")):
                ws = sorted({(p, pc, s_, x) for t_, p, pc, s_, x in z["duvarlar"] if t_ == tip})
                if ws:
                    B.append(f"{girinti}  {ad}: " + " | ".join(f"{cv(p):.0f} ({pc:+.1f}%, {_usd(s_)}, çevresinin {x:g} katı)" for p, pc, s_, x in ws))
            if len(B) > 1:
                L += B
        else:
            L.append(f"{girinti}PumpGlass QQQUSDT: veri alınamadı, atlandı.")
        if cf and (cf["long"] or cf["short"]):
            k2 = nqp / cf["fiyat"]
            pr = lambda items: " | ".join(f"{p * k2:.0f} ({(p / cf['fiyat'] - 1) * 100:+.1f}%, güç %{g * 100:.0f})" for p, g in sorted(items, key=lambda x: abs(x[0] - cf['fiyat'])))
            L.append(f"{girinti}Coinfuty US100 tahmini likidasyon seviyeleri (Coinfuty modeli tahmini: kendi public API'sinden fiyat+OI+L/S ile hesaplandı; US100 {cf['fiyat']:.0f} → NQ {nqp:.0f}, x{k2:.4f}; güç = en büyük bölgeye göre):")
            if cf["long"]:
                L.append(f"{girinti}  LONG (fiyatın altı): " + pr(cf["long"]))
            if cf["short"]:
                L.append(f"{girinti}  SHORT (fiyatın üstü): " + pr(cf["short"]))
        else:
            L.append(f"{girinti}Coinfuty US100: tahmini seviye verisi alınamadı, atlandı (yalnızca link).")
        return L if any("LONG" in x or "SHORT" in x for x in L) else []
    except Exception:
        return []
