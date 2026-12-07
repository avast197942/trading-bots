"""SS çıktısına enstrümana göre sentiment bloğu ekleyen kayıt (registry). Yalnızca XAUUSD ve NAS100; diğer her şey '' döner.
Kullanım (grafik_ss_telegram.py): SB.blok_for(tk, sym) -> '' | metin. Asla istisna fırlatmaz."""
from datetime import datetime, timezone

try:
    import sentiment_zonlar as Z
except Exception:
    Z = None
try:
    import sentiment_nas as SN
except Exception:
    SN = None
try:
    import xau_sentiment_blok as XB
except Exception:
    XB = None


def _yas(ts_iso):
    try:
        t = datetime.fromisoformat(ts_iso.replace("Z", "+00:00"))
        h = (datetime.now(timezone.utc) - t).total_seconds() / 3600
        return f" [{h:.0f} sa önce{' - ESKİ' if h > 24 else ''}]"
    except Exception:
        return ""


def _kontrarian(long_pct):
    if long_pct >= 70:
        return "kalabalık aşırı long → kontrarian aşağı baskı riski yüksek"
    if long_pct >= 60:
        return "kalabalık long ağırlıklı → kontrarian hafif aşağı (long stop avı) eğilimi"
    if long_pct <= 30:
        return "kalabalık aşırı short → kontrarian yukarı (short squeeze) riski yüksek"
    if long_pct <= 40:
        return "kalabalık short ağırlıklı → kontrarian hafif yukarı eğilim"
    return "dengeli → kontrarian sinyal zayıf"


def format_nas_sentiment_block():
    try:
        if SN is None:
            return ""
        L = ["", "📈 NAS100 Sentiment (OANDA + genel oran)"]
        ov = Z.load("NAS100") if Z else None
        oz = SN.OANDA_POSITION_ZONES
        if ov:
            s1, s2 = Z.fmt_zones(ov)
            L += [f"OANDA seviyeleri ({str(ov.get('zaman', ''))[:16].replace('T', ' ')} TSİ, {ov.get('kaynak', 'SS')}):", s1, s2]
        elif oz.get("short_zones") or oz.get("long_zones"):
            g = lambda zs: ", ".join(f"{z['range']} (%{z['pct']})" for z in zs) or "-"
            L += [f"OANDA seviyeleri ({oz.get('timestamp') or 'zaman yok'}):", f"  SHORT: {g(oz['short_zones'])}", f"  LONG: {g(oz['long_zones'])}"]
        else:
            L.append("OANDA seviyeleri: henüz yok → OANDA Position Book ekran görüntüsünü başlığa 'oanda' yazarak gönderin.")
        ag = SN.AGGREGATE_LONG_SHORT
        avg = ag["average"]
        br = ", ".join(f"{b['name']} {b['long']}/{b['short']}" for b in ag["brokers"])
        L.append(f"Genel oran ({ag['source'].split(' ')[0]}{_yas(ag['updated_utc'])}): %{avg['long']} Long / %{avg['short']} Short ({br})")
        try:
            if XB is not None:
                L.append(XB.fxssi_oran_satiri("NAS100"))
        except Exception:
            pass
        L.append(f"  Kontrarian: {_kontrarian(avg['long'])}.")
        L.append("Titan FX: NAS100 için ücretsiz canlı veri yok (araç yalnızca USDJPY/EURUSD/XAUUSD); elle: research.titanfx.com/order-position-info")
        if XB is not None:
            try:
                L.append(XB.vix_satiri())
            except Exception:
                pass
        L.append("Perakende verisi tek başına sinyal değildir; yatırım tavsiyesi değildir.")
        return "\n".join(L)
    except Exception:
        return ""


def blok_for(tk=None, sym=None):
    """Yalnızca XAUUSD / NAS100 için blok; diğerleri ''. Böylece EURUSD vb. çıktıları değişmez."""
    try:
        if Z is None:
            return ""
        c = Z.canon(tk, sym)
        if c == "XAUUSD" and XB is not None:
            return XB.format_xau_sentiment_block()
        if c == "NAS100":
            return format_nas_sentiment_block()
    except Exception:
        pass
    return ""
