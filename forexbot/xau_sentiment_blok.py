"""XAUUSD için kompakt sentiment bloğu (SS çıktısına eklenir). Yalnızca standart kütüphane; Grok kotası 0.
Veri: sentiment_xau.py (OANDA bölgeleri, genel oran, VIX eşikleri) + canlı Titan FX ve CBOE VIX (alınamazsa sabit veriye düşer).
Kullanım: from xau_sentiment_blok import format_xau_sentiment_block, is_xau
Asla istisna fırlatmaz; hata olursa boş metin döner. Yatırım tavsiyesi değildir."""
import csv, io, json, urllib.request
from datetime import datetime, timedelta, timezone

try:
    import sentiment_xau as SX
except Exception:
    SX = None

XAU_YAHOO = {"GC=F", "XAUUSD=X"}
XAU_ADLAR = {"XAUUSD", "XAU", "GOLD", "ALTIN", "ONS", "GC", "GOLDM"}
UA = {"User-Agent": "Mozilla/5.0 (compatible; forexbot/1.0)"}


def is_xau(tk=None, sym=None):
    """Yalnızca altın: Yahoo sembolü GC=F / XAUUSD=X ya da ad XAUUSD/XAU/GOLD/ONS/GC."""
    for v in (tk, sym):
        v = (v or "").upper().strip()
        if v in XAU_YAHOO or v in XAU_ADLAR:
            return True
    return False


def _get(url, timeout=8):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _titan():
    j = json.loads(_get("https://research.titanfx.com/api/order-position-info?symbol=XAUUSD"))
    return {"price": j["price"], "time": j["time"], "order": j["orderRatios"], "pos": j["positionRatios"],
            "rows": j.get("position") or []}


def _vix():
    rows = list(csv.DictReader(io.StringIO(_get("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv", 10))))
    k = lambda r: {a.strip().upper(): b for a, b in r.items()}
    pts = sorted((datetime.strptime(k(r)["DATE"], "%m/%d/%Y").date(), float(k(r)["CLOSE"])) for r in rows)
    return pts[-1][1], pts[-1][0].strftime("%d.%m.%Y")


def _cluster(rows, ref, buy_below):
    """Titan pozisyon satırları [fiyat, buy, sell]: 10$'lık kovada en yoğun küme (fiyatın altında BUY / üstünde SELL)."""
    b = {}
    for p, bu, se in rows:
        if abs(p - ref) > ref * 0.03:
            continue
        i = int(p // 10)
        if buy_below and p < ref:
            b[i] = b.get(i, 0) + bu
        elif not buy_below and p >= ref:
            b[i] = b.get(i, 0) + se
    if not b:
        return None
    i = max(b, key=b.get)
    return f"{i * 10}-{i * 10 + 10}"


def _tsi(ts):
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return t.astimezone(timezone.utc).strftime("%d.%m %H:%M UTC")
    except Exception:
        return ts or ""


def vix_satiri():
    """VIX + eşik uyarısı (CBOE canlı, olmazsa sentiment_xau.py kayıtlı değeri)."""
    th = SX.VIX_CURRENT["thresholds"]; hi, lo = th["high_warning"], th["low_trend"]
    try:
        v, d = _vix()
        kaynak = f"CBOE {d}"
    except Exception:
        v, d = SX.VIX_CURRENT["value"], SX.VIX_CURRENT["date"]
        kaynak = f"kayıtlı {d}"
    yorum = f"YÜKSEK (>{hi}): pozisyon küçült" if v > hi else f"DÜŞÜK (<{lo}): trend takibi güçlenir" if v < lo else "ORTA: normal risk"
    return f"VIX {v:.2f} ({kaynak}) → {yorum}. Eşik: >{hi} küçült | <{lo} trend takibi | arası orta."



FXSSI_YEDEK = {"XAUUSD": 62.5, "NAS100": 63.3}
IST = timezone(timedelta(hours=3))


def fxssi_oran_satiri(sym):
    """SS ikinci genel oran satırı: canlı FXSSI > modül AGGREGATE_FXSSI > 88forexbrokers/FXSSI 07.12.2026."""
    try:
        req = urllib.request.Request(
            "https://c.fxssi.com/api/current-ratios",
            headers={**UA, "Referer": "https://fxssi.com/tools/current-ratio"},
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
        avg = round(float(j["pairs"][sym]["average"]), 1)
        tm = datetime.fromtimestamp(j["formed"], timezone.utc).astimezone(IST).strftime("%d.%m.%Y %H:%M TSİ")
        return f"Genel oran (FXSSI Current Ratio | {tm}): %{avg:g} Long / %{100 - avg:g} Short"
    except Exception:
        pass
    try:
        mod = SX if sym == "XAUUSD" else None
        if mod is None:
            try:
                import sentiment_nas as _SN
                mod = _SN if sym == "NAS100" else None
            except Exception:
                mod = None
        a = getattr(mod, "AGGREGATE_FXSSI", None) if mod is not None else None
        if a:
            avg = a.get("average", a).get("long") if isinstance(a.get("average"), dict) else a.get("avg_long") or a.get("long")
            src = a.get("source", "88forexbrokers/FXSSI")
            tm = a.get("updated_utc") or a.get("zaman") or a.get("date") or "07.12.2026"
            return f"Genel oran ({src} | {tm}): %{float(avg):g} Long / %{100 - float(avg):g} Short"
    except Exception:
        pass
    avg = FXSSI_YEDEK[sym]
    return f"Genel oran (88forexbrokers/FXSSI | 07.12.2026): %{avg:g} Long / %{100 - avg:g} Short"


def format_xau_sentiment_block():
    """Telegram için kısa Türkçe blok; hata olursa '' döner (SS asla bozulmaz)."""
    try:
        if SX is None:
            return ""
        L = ["", "📈 XAUUSD Sentiment (OANDA + Titan FX)"]
        ov = None
        try:
            import sentiment_zonlar as Z   # SS'den okunan/elle girilen OANDA zonları (varsa) sabit veriden önce
            ov = Z.load("XAUUSD")
        except Exception:
            pass
        if ov:
            s1, s2 = Z.fmt_zones(ov)
            L += [f"OANDA seviyeleri ({str(ov.get('zaman', ''))[:16].replace('T', ' ')} TSİ, {ov.get('kaynak', 'SS')}):", s1, s2]
        else:
            oz = SX.OANDA_POSITION_ZONES
            sh = ", ".join(f"{z['range']} (%{z['pct']})" for z in oz["short_zones"])
            lg = ", ".join(f"{z['range']} (%{z['pct']})" for z in oz["long_zones"])
            L += [f"OANDA seviyeleri ({oz['timestamp_tsi'][:16].replace('T', ' ')} TSİ):", f"  SHORT: {sh}", f"  LONG: {lg}"]
        t = None
        try:
            t = _titan()
        except Exception:
            T = SX.TITAN_FX_SUMMARY
            t = {"price": T["last_price"], "time": T["timestamp_utc"], "order": [T["order_bs"]["buy"], T["order_bs"]["sell"]],
                 "pos": [T["position_bs"]["buy"], T["position_bs"]["sell"]], "rows": []}
        L.append(f"Titan FX ({_tsi(t['time'])}, ~{t['price']:.0f}): Emir Buy %{t['order'][0]:g}/Sell %{t['order'][1]:g} | "
                 f"Pozisyon Buy %{t['pos'][0]:g}/Sell %{t['pos'][1]:g}")
        alt, ust = _cluster(t["rows"], t["price"], True), _cluster(t["rows"], t["price"], False)
        if alt or ust:
            L.append("  Yoğun kümeler: " + " | ".join(x for x in (f"alt BUY {alt}" if alt else "", f"üst SELL {ust}" if ust else "") if x))
        ag = SX.AGGREGATE_LONG_SHORT
        L.append(f"Genel oran ({ag['source'].split(' ')[0]}): %{ag['average']['long']} Long / %{ag['average']['short']} Short "
                 f"(OANDA {ag['brokers'][0]['long']}/{ag['brokers'][0]['short']})")
        try:
            L.append(fxssi_oran_satiri("XAUUSD"))
        except Exception:
            pass
        L.append(vix_satiri())
        L.append("Perakende verisi tek başına sinyal değildir; yatırım tavsiyesi değildir.")
        return "\n".join(L)
    except Exception:
        return ""
