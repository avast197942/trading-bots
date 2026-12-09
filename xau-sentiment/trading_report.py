#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
XAUUSD / EURUSD retail pozisyonlanma raporu (Telegram'a hazir, Turkce).
Yalnizca ucretsiz kaynaklar. Python 3.9+, ek paket gerekmez.

Kullanim:
  python3 trading_report.py                       # raporu ekrana yazar
  python3 trading_report.py --manual manual_input.json   # elle veri (sentiment_xau.py verisini ezer) (OANDA seviyeleri vb.)
  python3 trading_report.py --out sample_report.txt
  python3 trading_report.py --chart xauusd_zones.png
  python3 trading_report.py --send                # grafik + metin (TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID / FOREXBOT_KANAL_ID)
"""
import argparse, csv, io, json, os, sys, urllib.request, urllib.parse
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
# Monorepoda kaynak: forexbot/sentiment_xau.py (bu klasoru degistirmeden import)
_FOREX = os.path.abspath(os.path.join(_HERE, "..", "forexbot"))
if os.path.isdir(_FOREX):
    sys.path.insert(0, _FOREX)
try:
    import sentiment_xau as SX  # forexbot/sentiment_xau.py (VIX esikleri + OANDA/Titan/aggregate)
except Exception:
    SX = None
try:
    import ekonomik_takvim as EK  # forexbot/ekonomik_takvim.py (ucretsiz canli takvim -> veri gunu etiketi)
except Exception:
    EK = None
try:
    import us10y as U10  # forexbot/us10y.py (Yahoo ^TNX -> ABD 10Y satiri)
except Exception:
    U10 = None
try:
    import sentiment_nas as SN  # forexbot/sentiment_nas.py (NAS100 aggregate + OANDA zon placeholder)
except Exception:
    SN = None
try:
    import heatmap_ozet as HO  # canli kaynaklardan ortalama L/S + 1D/4H igne tahmini
except Exception:
    HO = None
try:
    import heatmap_referans as HR  # NAS100 heatmap referanslari (Coinfuty, PumpGlass)
except Exception:
    HR = None
try:
    import sentiment_zonlar as ZN  # SS'den okunan / elle girilen OANDA zonlari (yerel state dosyasi)
except Exception:
    ZN = None

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
IST = ZoneInfo("Europe/Istanbul")
SRC_STATUS = {}  # kaynak -> "OK" / hata


def http(url, data=None, headers=None, timeout=25):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def safe(name, fn, *a, **k):
    try:
        v = fn(*a, **k)
        SRC_STATUS[name] = "OK"
        return v
    except Exception as e:
        SRC_STATUS[name] = f"HATA ({type(e).__name__}: {str(e)[:60]})"
        return None


# ---------------- veri kaynaklari ----------------
def tv_quotes():
    body = json.dumps({"symbols": {"tickers": ["OANDA:XAUUSD", "OANDA:EURUSD", "CME_MINI:NQ1!", "TVC:VIX", "TVC:DXY"]},
                       "columns": ["close", "high", "low", "change"]}).encode()
    j = json.loads(http("https://scanner.tradingview.com/global/scan", body, {"Content-Type": "application/json"}))
    out = {}
    for row in j["data"]:
        c, hi, lo, ch = row["d"]
        out[row["s"]] = {"close": c, "high": hi, "low": lo, "chg_pct": ch}
    return out


def goldapi_price():
    return float(json.loads(http("https://api.gold-api.com/price/XAU"))["price"])


def eurusd_fallback():
    j = json.loads(http("https://open.er-api.com/v6/latest/USD"))
    return 1.0 / j["rates"]["EUR"]


def cboe_vix():
    txt = http("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
    rows = list(csv.DictReader(io.StringIO(txt)))
    pts = []
    for r in rows:
        k = {kk.strip().upper(): v for kk, v in r.items()}
        d = datetime.strptime(k["DATE"], "%m/%d/%Y").date()
        pts.append((d, float(k["CLOSE"])))
    pts.sort()
    return pts


def fxssi_ratios():
    j = json.loads(http("https://c.fxssi.com/api/current-ratios", headers={"Referer": "https://fxssi.com/tools/current-ratio"}))
    return j


def fxssi_oanda_book(pair):
    j = json.loads(http(f"https://c.fxssi.com/api/order-book?pair={pair}",
                        headers={"Referer": "https://fxssi.com/tools/order-book", "Origin": "https://fxssi.com"}))
    return j


def titan(symbol):
    return json.loads(http(f"https://research.titanfx.com/api/order-position-info?symbol={symbol}"))


# ---------------- sentiment_xau.py (repo modulu) entegrasyonu ----------------
def _parse_range(r):
    lo, hi = r.split("-")
    return float(lo), float(hi)


def module_manual():
    """sentiment_xau.py sabitlerini manual_input semasina cevirir (oneri: elle JSON > modul)."""
    if SX is None:
        return {}
    oz, ag = SX.OANDA_POSITION_ZONES, SX.AGGREGATE_LONG_SHORT
    zs = lambda L: [{"lo": _parse_range(z["range"])[0], "hi": _parse_range(z["range"])[1], "pct": z["pct"]} for z in L]
    t = SX.TITAN_FX_SUMMARY
    return {"XAUUSD": {
        "oanda_position_book": {"kaynak": oz["source"] + " (sentiment_xau.py)", "zaman": oz["timestamp_tsi"],
                                "fiyat": oz["last_price"], "short": zs(oz["short_zones"]), "long": zs(oz["long_zones"])},
        "aggregate": {"kaynak": ag["source"] + " (sentiment_xau.py)", "zaman": ag["updated_utc"],
                      "avg_long": ag["average"]["long"],
                      "brokers": {b["name"]: b["long"] for b in ag["brokers"]}},
        "titan_modul": {"time": t["timestamp_utc"], "price": t["last_price"],
                        "orderRatios": [t["order_bs"]["buy"], t["order_bs"]["sell"]],
                        "positionRatios": [t["position_bs"]["buy"], t["position_bs"]["sell"]],
                        "position": [], "order": []},
        "masa_havuzu": {
            "short": {"lo": 3838, "hi": 3855, "label": "Masa havuzu SHORT"},
            "long": {"lo": 3655, "hi": 3690, "label": "Masa havuzu LONG"},
        }}}


def pretty_ts(ts_iso):
    raw = (ts_iso or "").strip().replace("TSI", "TSİ")
    if not raw:
        return ""
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00").replace(" TSİ", "+03:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=IST)
        return t.astimezone(IST).strftime("%d.%m.%Y %H:%M TSİ")
    except Exception:
        pass
    import re
    m = re.match(r"(\d{2}\.\d{2}\.\d{4})\s+(\d{2}:\d{2})", raw)
    if m:
        suffix = " TSİ" if "TSİ" in raw or "TSI" in (ts_iso or "") else (" UTC" if "UTC" in raw.upper() else "")
        return f"{m.group(1)} {m.group(2)}{suffix}"
    return raw


def age_note(ts_iso):
    try:
        t = datetime.fromisoformat(ts_iso.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=IST)
        h = (datetime.now(timezone.utc) - t).total_seconds() / 3600
        return f" [{h:.1f} saat once{' - ESKI, guncelleyin' if h > 24 else ''}]"
    except Exception:
        return ""


def merge_manual(file_manual):
    base = module_manual()
    for sym, d in (file_manual or {}).items():
        if not isinstance(d, dict) or str(sym).startswith("_"):
            continue
        slot = base.setdefault(sym, {})
        for k, v in d.items():
            if isinstance(v, dict) and isinstance(slot.get(k), dict):
                merged = dict(slot[k])
                merged.update(v)
                slot[k] = merged
            else:
                slot[k] = v
    return base


def vix_thresholds():
    t = SX.VIX_CURRENT["thresholds"] if SX else {"high_warning": 25, "low_trend": 15}
    return t["high_warning"], t["low_trend"]


# ---------------- yardimcilar ----------------
BROKER_NAMES = {"ftroanda": "OANDA", "dukscopy": "Dukascopy", "instfor": "InstaForex", "xm": "XM",
                "fxblue": "FX Blue", "amarkets": "AMarkets", "myfxbook": "MyFxBook",
                "fxssi": "FXSSI", "fiboforx": "FiboGroup"}


def fmt(p, sym):
    return f"{p:.2f}" if sym in ("XAUUSD", "NAS100") else f"{p:.5f}"


def bins(rows, ref, w):
    """rows: [price, buy, sell] -> {bin_index: [buy, sell]} (sabit fiyat izgarasi, i*w = alt sinir)"""
    b = {}
    for r in rows:
        i = int(r[0] // w + 1e-9)
        x = b.setdefault(i, [0.0, 0.0])
        x[0] += r[1]
        x[1] += r[2]
    return b


def contrarian(long_pct):
    if long_pct >= 70:
        return "kalabalik asiri long -> kontrarian ASAGI yonlu baski/likidite sprey riski yuksek"
    if long_pct >= 60:
        return "kalabalik long agirlikli -> kontrarian hafif asagi (long stop avi) egilimi"
    if long_pct <= 30:
        return "kalabalik asiri short -> kontrarian YUKARI yonlu short-squeeze riski yuksek"
    if long_pct <= 40:
        return "kalabalik short agirlikli -> kontrarian hafif yukari egilim"
    return "dengeli -> kontrarian sinyal zayif"


def vix_line(cboe, live):
    hi, lo = vix_thresholds()
    esik = f"Esikler: >{hi} pozisyon kucult | <{lo} trend takibi guclenir | arasi orta."
    if not cboe:
        return "VIX: veri alinamadi (CBOE hata). " + esik
    d, v = cboe[-1]
    prev = cboe[-2][1] if len(cboe) > 1 else v
    last5 = [x[1] for x in cboe[-5:]]
    avg20 = sum(x[1] for x in cboe[-20:]) / min(20, len(cboe))
    trend = "yukari" if v > prev else "asagi"
    if v > hi:
        yorum = f"YUKSEK (>{hi}): pozisyon boyutunu kucult"
    elif v < lo:
        yorum = f"DUSUK (<{lo}): trend takibi guclenir"
    else:
        yorum = f"ORTA ({lo}-{hi}): normal risk, temkinli"
    s = (f"VIX: {v:.2f} (CBOE kapanis {d.strftime('%d.%m.%Y')}, onceki {prev:.2f}, gunluk {trend}; "
         f"son 5 gun {last5[0]:.1f}->{last5[-1]:.1f}; 20g ort {avg20:.1f}) -> {yorum}.")
    if SX is not None:  # modulun kendi uyarisi (yalnizca esik asimlarinda doner; orta bolgede None)
        a = SX.vix_alert(v)
        if a:
            s += f" [sentiment_xau: {a}]"
    if live and live.get("close") and abs(live["close"] - v) > 0.3:
        s += f" Canli/gecikmeli VIX: {live['close']:.2f}."
    return s + " " + esik


# ---------------- bolumler ----------------
def oanda_manual_section(m, sym, price):
    lines = [f"OANDA Position Book - {m.get('kaynak','')} | {pretty_ts(m.get('zaman',''))}{(' ' + m['not']) if m.get('not') else age_note(m.get('zaman',''))} | fiyat ~{fmt(m.get('fiyat', price), sym)}"]
    ref = m.get("fiyat") or price
    for side, lab in (("short", "SHORT"), ("long", "LONG")):
        for c in sorted(m.get(side, []), key=lambda c: -c["hi"]):
            mid = (c["lo"] + c["hi"]) / 2
            rel = f"  (defter fiyatinin {abs(ref-mid):.0f} puan {'altinda' if mid<ref else 'ustunde'})" if ref else ""
            lines.append(f"  {lab} {c['lo']:g}-{c['hi']:g}: %{c['pct']:g}{rel}")
    # kesisim
    sh, lg = m.get("short", []), m.get("long", [])
    ov = []
    for a in sh:
        for b in lg:
            lo, hi = max(a["lo"], b["lo"]), min(a["hi"], b["hi"])
            if lo <= hi:
                ov.append((lo, hi, a["pct"], b["pct"]))
    read = []
    if ov:
        for lo, hi, ps, pl in ov:
            read.append(f"{lo:g}-{hi:g} bandinda hem long (%{pl:g}) hem short (%{ps:g}) yogun = cok tarafli kritik bolge; "
                        f"geri cekilmede sert tepki / kirilirsa long stop likiditesi (sell-stop) tetiklenir.")
    allc = sh + lg
    if ref and allc and all(c["hi"] <= ref for c in allc):
        far = ref - max(c["hi"] for c in allc)
        read.append(f"Tum yogun kumeler fiyatin altinda (en yakin ust sinir {max(c['hi'] for c in allc):g}, ~{far:.0f} puan asagida): "
                    f"short'lar karda -> kar alma (alim) akisi/destek adayi; long'lar karda -> stoplari kumelerin hemen altinda beklenir (asagi likidite hedefi).")
    tot_s = sum(c["pct"] for c in sh)
    tot_l = sum(c["pct"] for c in lg)
    return lines, read, (tot_s, tot_l)


def titan_section(t, sym, live_price):
    w = 10.0 if sym == "XAUUSD" else 0.0025
    p = t["price"]
    ref = live_price or p
    tm = datetime.fromisoformat(t["time"].replace("Z", "+00:00"))
    ob, ps = t["orderRatios"], t["positionRatios"]
    lines = [f"Titan FX (research.titanfx.com) | {tm.strftime('%d.%m.%Y %H:%M')} UTC | fiyat ~{fmt(p, sym)}",
             f"  Emir (bekleyen): Buy %{ob[0]:g} / Sell %{ob[1]:g}",
             f"  Pozisyon (acik): Buy %{ps[0]:g} / Sell %{ps[1]:g}"]
    win = ref * (0.03 if sym == "XAUUSD" else 0.012)
    near_pos = [r for r in t["position"] if abs(r[0] - ref) <= win]
    near_ord = [r for r in t["order"] if abs(r[0] - ref) <= win]
    pb = bins(near_pos, ref, w)
    nb = sum(r[1] for r in near_pos)
    ns = sum(r[2] for r in near_pos)
    if nb + ns:
        lines.append(f"  Fiyata yakin (+-%{win/ref*100:.0f}) pozisyonlar: Buy %{100*nb/(nb+ns):.0f} / Sell %{100*ns/(nb+ns):.0f}")
    read = []

    def topbins(bd, idx, below, n=2):
        c = [(i, v[idx]) for i, v in bd.items() if ((i + 0.5) * w < ref) == below and v[idx] > 0]
        return sorted(c, key=lambda x: -x[1])[:n]

    def rng(i):
        lo = i * w
        return f"{fmt(lo, sym)}-{fmt(lo + w, sym)}"

    for lab, idx, below, comment in (
            ("Altta BUY pozisyon kumesi", 0, True, "long'lar karda; stoplari hemen altinda -> asagi likidite/sell-stop hedefi"),
            ("Ustte SELL pozisyon kumesi", 1, False, "short'lar zararda; stoplari ustunde -> yukari likidite/buy-stop (short squeeze) yakiti"),
            ("Ustte BUY pozisyon kumesi", 0, False, "long'lar zararda (alici sikismis) -> yukselislerde satis/cikis baskisi"),
            ("Altta SELL pozisyon kumesi", 1, True, "short'lar karda -> kar alma alimi destek adayi")):
        tb = topbins(pb, idx, below)
        tb = [x for x in tb if x[1] >= 0.8]
        if tb:
            read.append(f"{lab}: " + ", ".join(f"{rng(i)} (~{v:.1f})" for i, v in tb) + f" -> {comment}")
    # tek buyuk emir
    big = sorted(near_ord, key=lambda r: -(max(r[1], r[2])))[:2]
    big = [r for r in big if max(r[1], r[2]) >= 1.0]
    if len(big) == 2 and abs(big[0][0] - big[1][0]) <= w * 0.1 and (big[0][1] > big[0][2]) != (big[1][1] > big[1][2]):
        read.append(f"Fiyat yakininda esit buyuklukte BUY+SELL emir cifti ({big[0][0]}/{big[1][0]}, ~{max(big[0][1], big[0][2]):.1f} each): "
                    f"muhtemelen tek hesabin hedge'i; yonsel sinyal degeri dusuk.")
    else:
        for r in big:
            read.append(f"Buyuk bekleyen emir: {r[0]} ({'BUY' if r[1]>r[2] else 'SELL'} ~{max(r[1], r[2]):.2f})")
    return lines, read


def fxssi_oanda_fallback(book, sym):
    """OANDA'nin FXSSI uzerinden 'trial' emir/pozisyon defteri (genellikle son hafta sonu/kapanis goruntusu)."""
    p = book["price"]
    L = book["levels"]
    w = 20.0 if sym == "XAUUSD" else 0.005
    pos = []
    for l in L:
        pos.append([l["price"], l["pl"], l["ps"]])  # buy=long, sell=short
    b = bins(pos, p, w)
    out = []
    for i, v in sorted(b.items()):
        if abs((i + 0.5) * w - p) <= 5 * w:
            out.append((i * w, v[0], v[1]))
    tm = datetime.fromtimestamp(book["time"], timezone.utc)
    lines = [f"OANDA defteri (FXSSI trial goruntusu) | {tm.strftime('%d.%m.%Y %H:%M')} UTC | fiyat ~{fmt(p, sym)}"]
    tl = sorted(out, key=lambda x: -x[1])[:3]
    ts = sorted(out, key=lambda x: -x[2])[:3]
    lines.append("  En yogun LONG: " + ", ".join(f"{fmt(a, sym)}-{fmt(a + w, sym)} (%{l:.1f})" for a, l, s in tl))
    lines.append("  En yogun SHORT: " + ", ".join(f"{fmt(a, sym)}-{fmt(a + w, sym)} (%{s:.1f})" for a, l, s in ts))
    return lines




def aggregate_lines(sym, fx, manual_agg):
    if manual_agg:
        avg = manual_agg["avg_long"]
        br = manual_agg.get("brokers", {})
        src = f"YEDEK, canli alinamadi - {manual_agg.get('kaynak','elle giris')} | {pretty_ts(manual_agg.get('zaman',''))}{age_note(manual_agg.get('zaman',''))}"
    elif fx and sym in fx["pairs"]:
        d = fx["pairs"][sym]
        avg = float(d["average"])
        br = {BROKER_NAMES.get(k, k): float(v) for k, v in d.items() if k in BROKER_NAMES and k != "fxssi"}
        ft = datetime.fromtimestamp(fx["formed"], timezone.utc).strftime("%d.%m.%Y %H:%M")
        src = f"FXSSI Current Ratio (ortalama) | {ft} UTC"
    else:
        return ["Genel oran: veri alinamadi."], None
    order = sorted(br.items(), key=lambda x: -x[1])
    s = ", ".join(f"{k} {v:.0f}/{100-v:.0f}" for k, v in order)
    return [f"Genel oran ({src}): Ortalama %{avg:.0f} Long / %{100-avg:.0f} Short",
            f"  Firmalar (Long/Short): {s}"], avg


def live_book(sym):
    """Canli OANDA zonlari (FXSSI deneme ucu, ~2 gun gecikmeli) ya da daha yeni SS kaydi -> oanda_position_book semasi; yoksa None."""
    if ZN is None:
        return None
    try:
        d = ZN.en_iyi_zonlar(sym)
    except Exception:
        return None
    if not d:
        return None
    gec = d.get("gecikme_sa")
    return {"kaynak": d.get("kaynak", "SS"), "zaman": d.get("zaman", ""), "fiyat": d.get("fiyat"),
            "short": d.get("short", []), "long": d.get("long", []),
            "not": (f"[~{gec} saat gecikmeli, FXSSI deneme ucu - canli degil]" if gec is not None else "[SS kaydi]")}


def fallback_book(book):
    """Statik (modul/elle) defteri 'YEDEK' etiketle; ESKI bayragi age_note ile gelir."""
    b = dict(book)
    b["kaynak"] = "YEDEK, canli alinamadi - " + str(b.get("kaynak", ""))
    return b


def resolve_nas_book(manual):
    """NAS100 OANDA zonlari: manual_input.json > SS/elle state dosyasi > sentiment_nas.py (doluysa). Yoksa None."""
    lb = live_book("NAS100")
    if lb:
        return lb
    m = (manual.get("NAS100") or {}).get("oanda_position_book")
    if m and (m.get("short") or m.get("long")):
        return fallback_book(m)
    if SN is not None:
        oz = SN.OANDA_POSITION_ZONES
        def conv(zs):
            out = []
            for z in zs or []:
                try:
                    lo, hi = [float(x) for x in str(z["range"]).split("-")]
                    out.append({"lo": lo, "hi": hi, "pct": z["pct"]})
                except Exception:
                    pass
            return out
        sh, lg = conv(oz.get("short_zones")), conv(oz.get("long_zones"))
        if sh or lg:
            return {"kaynak": "YEDEK, canli alinamadi - " + str(oz.get("source", "sentiment_nas.py")), "zaman": oz.get("timestamp") or "", "fiyat": oz.get("last_price"),
                    "short": sh, "long": lg}
    return None


def nas_section(manual, q, fx, vl):
    """NAS100 bolumu (XAUUSD formati degismez). Titan icin ucretsiz NAS100 verisi yok -> modul notu."""
    sym = "NAS100"
    m = manual.get(sym) or {}
    v = q.get("CME_MINI:NQ1!")
    p = v["close"] if v else None
    out = [f"=== {sym} ===",
           f"Fiyat (CME NQ vadeli, TradingView; OANDA NAS100 ucretsiz kaynakta yok): {fmt(p, sym) if p else 'alinamadi'}" + (f" ({v['chg_pct']:+.2f}%)" if v else "")]
    book = resolve_nas_book(manual)
    read = []
    if book:
        l, r, _ = oanda_manual_section(book, sym, p)
        out += l
        read += r
    else:
        out.append("OANDA Position Book: canli kaynak (FXSSI) alinamadi, yedek zon yok. Istege bagli: OANDA book SS'ini SS botuna 'oanda' notuyla gonderin.")
    if SN is not None:
        out.append("Titan FX: NAS100 icin ucretsiz canli veri yok (arac yalnizca USDJPY/EURUSD/XAUUSD); " + SN.TITAN_FX_NOTE.get("url", ""))
    if read:
        out.append("🎯 Stop / likidite okumasi:")
        out += [f"  - {x}" for x in read]
    avg = None
    if fx and sym in fx.get("pairs", {}):
        al, avg = aggregate_lines(sym, fx, None)  # canli FXSSI: ortalama + firmalar
        out += al
    else:
        ag = m.get("aggregate")
        if not ag and SN is not None:
            a = SN.AGGREGATE_LONG_SHORT
            ag = {"kaynak": a["source"] + " (sentiment_nas.py)", "zaman": a["updated_utc"], "avg_long": a["average"]["long"],
                  "brokers": {b["name"]: b["long"] for b in a["brokers"]}}
        if ag:
            al, avg = aggregate_lines(sym, fx, ag)
            out += al
    if avg is not None:
        out.append(f"  Kontrarian: {contrarian(avg)}.")
    if HO is not None:
        try:
            out += HO.nas_zon_satirlari()
        except Exception:
            pass
    if HR is not None:
        try:
            out += HR.satirlar()
        except Exception:
            pass
    if HO is not None:
        try:
            out += HO.ozet_satirlari("NAS100")
        except Exception:
            pass
    out += ["", vl, ""]
    return out, book


def build_report(manual):
    now = datetime.now(IST)
    q = safe("TradingView scanner (OANDA fiyat, VIX, DXY)", tv_quotes) or {}
    cboe = safe("CBOE VIX_History.csv", cboe_vix)
    fx = safe("FXSSI current-ratios (OANDA/Dukascopy/MyFxBook/XM/...)", fxssi_ratios)
    px = {}
    for sym in ("XAUUSD", "EURUSD"):
        v = q.get("OANDA:" + sym)
        if v:
            px[sym] = v["close"]
    if "XAUUSD" not in px:
        g = safe("gold-api.com (yedek altin fiyati)", goldapi_price)
        if g:
            px["XAUUSD"] = g
    if "EURUSD" not in px:
        e = safe("open.er-api.com (yedek EURUSD)", eurusd_fallback)
        if e:
            px["EURUSD"] = e
    out = [f"📊 RETAIL POZISYONLANMA RAPORU", f"🕒 {now.strftime('%d.%m.%Y %H:%M')} (Europe/Istanbul)", ""]
    vl = vix_line(cboe, q.get("TVC:VIX"))

    for sym in ("XAUUSD", "EURUSD"):
        m = manual.get(sym, {})
        p = px.get(sym)
        chg = q.get("OANDA:" + sym, {}).get("chg_pct")
        head = f"=== {sym} ==="
        out.append(head)
        out.append(f"Fiyat (OANDA/TradingView): {fmt(p, sym) if p else 'alinamadi'}" + (f" ({chg:+.2f}%)" if chg is not None else ""))
        # 0) XAUUSD: canli kaynaklar once, sabit modul verisi yalnizca yedek
        if sym == "XAUUSD":
            m = dict(m)
            lb = live_book(sym)
            if lb:
                m["oanda_position_book"] = lb
            elif m.get("oanda_position_book"):
                m["oanda_position_book"] = fallback_book(m["oanda_position_book"])
            if fx and sym in fx.get("pairs", {}):
                m.pop("aggregate", None)
        # 1) OANDA
        read_all = []
        if "oanda_position_book" in m:
            l, r, _ = oanda_manual_section(m["oanda_position_book"], sym, p)
            out += l
            read_all += r
        elif sym == "XAUUSD" or sym == "EURUSD":
            bk = safe(f"FXSSI OANDA order-book trial ({sym})", fxssi_oanda_book, sym)
            if bk and bk.get("levels"):
                out += fxssi_oanda_fallback(bk, sym)
            else:
                out.append("OANDA seviye verisi: otomatik alinamadi (OANDA v20 ucretsiz practice token gerekir) -> manual_input.json ile girin.")
        # 2) Titan
        if "titan" in m:
            tm = m["titan"]
            t = {"time": tm["time"], "price": tm["price"], "orderRatios": [tm["order_buy"], tm["order_sell"]],
                 "positionRatios": [tm["pos_buy"], tm["pos_sell"]], "position": [], "order": []}
        else:
            t = safe(f"Titan FX research API ({sym})", titan, sym)
            if not t and "titan_modul" in m:
                t = m["titan_modul"]
                out.append("  (Titan canli cekilemedi; sentiment_xau.py'deki sabit veri kullanildi)")
        if t:
            l, r = titan_section(t, sym, p)
            out += l
            read_all += r
        else:
            out.append("Titan FX: veri alinamadi.")
        # 3) okuma
        if read_all:
            out.append("🎯 Stop / likidite okumasi:")
            out += [f"  - {x}" for x in read_all]
        # 4) genel oran
        al, avg = aggregate_lines(sym, fx, m.get("aggregate"))
        out += al
        if avg is not None:
            out.append(f"  Kontrarian: {contrarian(avg)}.")
        if sym == "XAUUSD" and HO is not None:
            try:
                out += HO.ozet_satirlari("XAUUSD")
            except Exception:
                pass
        out.append("")
        out.append(vl)
        out.append("")
    try:
        nl, _ = nas_section(manual, q, fx, vl)
        out += nl
    except Exception as e:  # NAS100 bolumu rapora engel olmasin
        SRC_STATUS["NAS100 bolumu"] = f"HATA ({type(e).__name__})"
    out.append("⚠️ Bu rapor yatirim tavsiyesi degildir; retail oranlari tek basina sinyal degildir. Kaynaklar ucretsizdir, gecikmeli/eski olabilir.")
    bad = {k: v for k, v in SRC_STATUS.items() if v != "OK"}
    out.append("Kaynak durumu: " + ("tum otomatik kaynaklar OK" if not bad else "; ".join(f"{k}: {v}" for k, v in bad.items())))
    return "\n".join(out)


def tr_comma(x, nd=2):
    x = float(x)
    if x == int(x) and abs(x) >= 1000 and abs(x) != 0 and nd == 2 and x % 1 == 0 and x > 10000:
        return f"{int(x)}"  # NAS100 gibi 5 haneli tam sayilarda ',00' yazma
    return f"{x:.{nd}f}".replace(".", ",")


def plot_xauusd_zones(book, masa, out_path, ymin=3650, ymax=3870, title="XAUUSD — long/short yoğunlaşma (OANDA pozisyonları, GC=F ölçeği)", tick=50):
    """OANDA long/short yoğunlaşma grafiği (kullanıcı referans standardı)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import MultipleLocator

    plt.rcParams["font.family"] = "DejaVu Sans"
    fiyat = book.get("fiyat")
    ts = pretty_ts(book.get("zaman", ""))
    masa = masa or {}
    fig, ax = plt.subplots(figsize=(9.4, 11.0), facecolor="white")
    ax.set_facecolor("white")
    ax.set_xlim(0, 1)
    ax.set_ylim(ymin, ymax)
    ax.yaxis.set_major_locator(MultipleLocator(tick))
    ax.tick_params(axis="x", which="both", bottom=False, top=False, labelbottom=False)
    ax.tick_params(axis="y", labelsize=10, length=4, colors="#222")
    ax.set_xticks([])
    for sp in ax.spines.values():
        sp.set_color("#444")
        sp.set_linewidth(0.8)
    ax.set_title(
        title,
        fontsize=13, fontweight="bold", pad=12, color="#111",
    )

    def hatch_band(spec, z=1):
        if not spec:
            return
        lo, hi = float(spec["lo"]), float(spec["hi"])
        ax.add_patch(Rectangle(
            (0, lo), 1, hi - lo, facecolor="#dcdcdc", edgecolor="#9a9a9a",
            hatch="///", linewidth=0.6, zorder=z,
        ))
        ax.text(
            0.5, (lo + hi) / 2, spec.get("label") or "Masa havuzu",
            ha="center", va="center", fontsize=10, color="#555",
            fontstyle="italic", zorder=z + 1,
            bbox=dict(boxstyle="square,pad=0.15", facecolor="white", edgecolor="none", alpha=0.65),
        )

    hatch_band(masa.get("short"))
    hatch_band(masa.get("long"))

    def draw_zones(zones, side):
        if side == "LONG":
            x0, w, fc, ec, tc, ha, tx = 0.02, 0.46, "#f5c6c6", "#c0392b", "#b03a2e", "left", 0.035
        else:
            x0, w, fc, ec, tc, ha, tx = 0.52, 0.46, "#c5e8c0", "#2e8b57", "#1e7a3a", "right", 0.965
        for z in zones or []:
            lo, hi, pct = float(z["lo"]), float(z["hi"]), z["pct"]
            h = hi - lo
            ax.add_patch(Rectangle((x0, lo), w, h, facecolor=fc, edgecolor=ec, linewidth=1.1, zorder=3))
            label = f"{side} {tr_comma(lo)}–{tr_comma(hi)} (%{pct:g})"
            ax.text(
                tx, (lo + hi) / 2, label, ha=ha, va="center", color=tc,
                fontsize=9.5 if h >= 12 else 8.5, fontweight="bold", zorder=7, clip_on=False,
                bbox=dict(boxstyle="square,pad=0.1", facecolor=fc, edgecolor="none", alpha=0.85),
            )

    draw_zones(book.get("long"), "LONG")
    draw_zones(book.get("short"), "SHORT")

    if fiyat is not None:
        ax.axhline(float(fiyat), color="black", linestyle="--", linewidth=1.7, zorder=5)
        ax.text(
            0.5, float(fiyat), f"son fiyat {tr_comma(fiyat)}",
            ha="center", va="center", fontsize=10.5, fontweight="bold", color="black", zorder=6,
            bbox=dict(boxstyle="square,pad=0.25", facecolor="white", edgecolor="none"),
        )

    footnote = (
        "Sol/kırmızı = yoğun LONG, sağ/yeşil = yoğun SHORT; parantez = o tarafın toplamındaki payı. "
        "OANDA pozisyon defteri örneklemidir, yalnızca OANDA müşterilerini yansıtır."
    )
    # dipnot sol, tarih sag — ust uste binmesin
    fig.text(0.02, 0.045, "Sol/kırmızı = yoğun LONG, sağ/yeşil = yoğun SHORT; parantez = o tarafın toplamındaki payı.",
             ha="left", va="top", fontsize=7.4, color="#444")
    fig.text(0.02, 0.028, "OANDA pozisyon defteri örneklemidir, yalnızca OANDA müşterilerini yansıtır.",
             ha="left", va="top", fontsize=7.4, color="#444")
    fig.text(0.98, 0.028, ts, ha="right", va="center", fontsize=8.5, color="#333")
    fig.subplots_adjust(left=0.10, right=0.97, top=0.94, bottom=0.09)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160, facecolor="white")
    plt.close(fig)
    return out_path


def plot_nas_zones(book, out_path):
    """NAS100 OANDA zon grafigi (yalnizca zon varsa). Olcek zonlara ve fiyata gore otomatik."""
    pts = [z[k] for side in ("short", "long") for z in book.get(side, []) for k in ("lo", "hi")]
    if book.get("fiyat"):
        pts.append(float(book["fiyat"]))
    lo, hi = min(pts), max(pts)
    pad = max((hi - lo) * 0.12, 10)
    span = (hi - lo) + 2 * pad
    tick = next(t for t in (10, 20, 25, 50, 100, 200, 250, 500, 1000) if span / t <= 10)
    ymin = (lo - pad) // tick * tick
    ymax = -(-(hi + pad) // tick) * tick
    return plot_xauusd_zones(book, None, out_path, ymin=ymin, ymax=ymax, tick=tick,
                             title="NAS100 — long/short yoğunlaşma (OANDA pozisyonları)")


def load_telegram_env():
    """telegram.env ve (varsa) levels_bot env dosyalarını yükler; mevcut ortamı ezmez."""
    here = Path(__file__).resolve().parent
    candidates = [
        here / "telegram.env",
        Path.home() / ".config" / "telegram-levels" / "env",
        here / ".env",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                if "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key, val = key.strip(), val.strip().strip("'").strip('"')
                if key and key not in os.environ:
                    os.environ[key] = val
        except OSError:
            pass


def _tg_multipart(tok, method, fields, files):
    import uuid
    boundary = "----tg" + uuid.uuid4().hex
    chunks = []
    for k, v in fields.items():
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        )
    for k, (fname, data, mime) in files.items():
        chunks.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\n"
                f"Content-Type: {mime}\r\n\r\n"
            ).encode()
            + data
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode())
    body = b"".join(chunks)
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{tok}/{method}",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def send_telegram(text, photo=None):
    photos = [photo] if isinstance(photo, str) else list(photo or [])
    """Grafik (sendPhoto) + metin raporu (sendMessage). Token/chat ortamdan veya telegram.env'den."""
    load_telegram_env()
    if U10 is not None:  # ABD 10Y tahvil satiri (her analizde)
        text = U10.ekle(text)
    if EK is not None:   # her giden mesaja veri gunu etiketi (gonderim aninda, Istanbul saati)
        text = EK.ekle(text)
    tok = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat = (os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get("FOREXBOT_KANAL_ID") or "").strip()
    if not tok or not chat:
        sys.exit(
            "TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID (veya FOREXBOT_KANAL_ID) gerekli. "
            "Depoda bot token yok; değerleri ortama verin. Gönderim yapılmadı."
        )
    # Forum konusu (ör. ForexBot > 📊 İşlem Analizi): TELEGRAM_THREAD_ID boşsa eski davranış (General / normal grup)
    ek = {}
    thread = (os.environ.get("TELEGRAM_THREAD_ID") or "").strip()
    if thread.isdigit():
        ek["message_thread_id"] = thread
        if (os.environ.get("TELEGRAM_PROTECT") or "1").strip() != "0":
            ek["protect_content"] = "true"
    # Rutin analiz: İşlem Analizi konusu + General (konusuz kopya). KONU_GENERAL_KOPYA=0 -> yalnızca İşlem Analizi.
    hedefler = [ek]
    if ek and (os.environ.get("KONU_GENERAL_KOPYA") or "1").strip() != "0":
        hedefler.append({})
    for hedef in hedefler:
        for ph in photos:
            if ph and os.path.isfile(ph):
                data = Path(ph).read_bytes()
                cap = ("NAS100" if "nas" in os.path.basename(ph).lower() else "XAUUSD") + " — long/short yoğunlaşma (OANDA pozisyonları)"
                if EK is not None:
                    cap = EK.ekle(cap)
                _tg_multipart(
                    tok, "sendPhoto",
                    {"chat_id": chat, "caption": cap, **hedef},
                    {"photo": (os.path.basename(ph), data, "image/png")},
                )
        for i in range(0, len(text), 4000):
            payload = urllib.parse.urlencode({
                "chat_id": chat,
                "text": text[i:i + 4000],
                "disable_web_page_preview": "true",
                **hedef,
            }).encode()
            http(f"https://api.telegram.org/bot{tok}/sendMessage", payload)


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser()
    ap.add_argument("--manual", help="elle giris JSON dosyasi")
    ap.add_argument("--out", help="raporu dosyaya da yaz")
    ap.add_argument("--chart", default=str(here / "xauusd_zones.png"),
                    help="XAUUSD yogunlasma grafigi PNG yolu")
    ap.add_argument("--send", action="store_true", help="Telegram'a grafik + metin gonder")
    a = ap.parse_args()
    fm = json.load(open(a.manual, encoding="utf-8")) if a.manual else {}
    manual = merge_manual(fm)
    rep = build_report(manual)
    print(rep)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(rep + "\n")
    book = live_book("XAUUSD") or (manual.get("XAUUSD") or {}).get("oanda_position_book")
    masa = (manual.get("XAUUSD") or {}).get("masa_havuzu")
    chart = None
    if book:
        pts = [z[k] for sd in ("short", "long") for z in book.get(sd, []) for k in ("lo", "hi")]
        for b in (masa or {}).values():
            pts += [b["lo"], b["hi"]]
        if book.get("fiyat"):
            pts.append(float(book["fiyat"]))
        ymin = min(3650, (min(pts) - 15) // 50 * 50) if pts else 3650
        ymax = max(3870, -(-(max(pts) + 15) // 50) * 50) if pts else 3870
        chart = plot_xauusd_zones(book, masa, a.chart, ymin=ymin, ymax=ymax)
        print(f"\nGrafik kaydedildi: {chart}")
    charts = [chart] if chart else []
    nb = resolve_nas_book(manual)
    if nb:  # NAS100 grafigi yalnizca zon varsa
        try:
            nc = plot_nas_zones(nb, str(Path(a.chart).with_name("nas100_zones.png")))
            charts.append(nc)
            print(f"Grafik kaydedildi: {nc}")
        except Exception as e:
            print(f"NAS100 grafigi uretilemedi: {type(e).__name__}")
    if a.send:
        send_telegram(rep, photo=charts)



if __name__ == "__main__":
    main()
