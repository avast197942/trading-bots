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




def genel_oran(sym):
    """(satır, ortalama long %): canlı FXSSI (ortalama + firmalar); alınamazsa sentiment_xau/nas.py sabiti 'YEDEK - ESKİ' etiketiyle."""
    try:
        import sentiment_zonlar as Z
        o = Z.fxssi_oranlar(sym)
        if o:
            t = datetime.fromisoformat(o["zaman"]).astimezone(timezone(timedelta(hours=3)))
            br = ", ".join(f"{k} {v:.0f}/{100 - v:.0f}" for k, v in sorted(o["brokers"].items(), key=lambda kv: -kv[1])[:3])
            return (f"Genel oran (FXSSI canlı | {t.strftime('%d.%m.%Y %H:%M')} TSİ): %{o['avg']:.1f} Long / %{100 - o['avg']:.1f} Short"
                    + (f" ({br})" if br else "")), o["avg"]
    except Exception:
        pass
    if sym == "XAUUSD":
        ag = SX.AGGREGATE_LONG_SHORT
    else:
        import sentiment_nas
        ag = sentiment_nas.AGGREGATE_LONG_SHORT
    return (f"Genel oran (YEDEK, canlı alınamadı - ESKİ {ag['updated_utc'][:10]}, {ag['source'].split(' ')[0]}): "
            f"%{ag['average']['long']} Long / %{ag['average']['short']} Short"), ag["average"]["long"]


def format_xau_sentiment_block():
    """Telegram için kısa Türkçe blok; hata olursa '' döner (SS asla bozulmaz)."""
    try:
        if SX is None:
            return ""
        L = ["", "📈 XAUUSD Sentiment (OANDA + Titan FX)"]
        ov = None
        try:
            import sentiment_zonlar as Z   # canlı FXSSI OANDA defteri (ya da daha yeni SS kaydı); olmazsa sabit yedek
            ov = Z.en_iyi_zonlar("XAUUSD")
        except Exception:
            pass
        if ov:
            s1, s2 = Z.fmt_zones(ov)
            L += [Z.zon_baslik(ov), s1, s2]
        else:
            oz = SX.OANDA_POSITION_ZONES
            sh = ", ".join(f"{z['range']} (%{z['pct']})" for z in oz["short_zones"])
            lg = ", ".join(f"{z['range']} (%{z['pct']})" for z in oz["long_zones"])
            L += [f"OANDA seviyeleri (YEDEK, canlı alınamadı - ESKİ: {oz['timestamp_tsi'][:16].replace('T', ' ')} TSİ):", f"  SHORT: {sh}", f"  LONG: {lg}"]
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
        L.append(genel_oran("XAUUSD")[0])
        L.append(vix_satiri())
        L.append("Perakende verisi tek başına sinyal değildir; yatırım tavsiyesi değildir.")
        return "\n".join(L)
    except Exception:
        return ""
