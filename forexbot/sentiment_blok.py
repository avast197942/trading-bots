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
        ov = Z.en_iyi_zonlar("NAS100") if Z else None   # canlı FXSSI OANDA defteri (ya da daha yeni SS kaydı)
        oz = SN.OANDA_POSITION_ZONES
        if ov:
            s1, s2 = Z.fmt_zones(ov)
            L += [Z.zon_baslik(ov), s1, s2]
        elif oz.get("short_zones") or oz.get("long_zones"):
            g = lambda zs: ", ".join(f"{z['range']} (%{z['pct']})" for z in zs) or "-"
            L += [f"OANDA seviyeleri (YEDEK, canlı alınamadı - ESKİ: {oz.get('timestamp') or 'zaman yok'}):", f"  SHORT: {g(oz['short_zones'])}", f"  LONG: {g(oz['long_zones'])}"]
        else:
            L.append("OANDA seviyeleri: canlı kaynak alınamadı (isteğe bağlı: OANDA Position Book SS'ini başlığa 'oanda' yazarak gönderin).")
        satir, avg = XB.genel_oran("NAS100")
        L.append(satir)
        L.append(f"  Kontrarian: {_kontrarian(avg)}.")
        L.append("Titan FX: NAS100 için ücretsiz canlı veri yok (araç yalnızca USDJPY/EURUSD/XAUUSD); elle: research.titanfx.com/order-position-info")
        if XB is not None:
            try:
                L.append(XB.vix_satiri())
            except Exception:
                pass
        try:
            import heatmap_ozet as HZ
            L += HZ.nas_zon_satirlari()
        except Exception:
            pass
        try:
            import heatmap_referans as HR
            L += HR.satirlar()
        except Exception:
            pass
        try:
            import heatmap_ozet as HO
            L += HO.ozet_satirlari("NAS100")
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
            blk = XB.format_xau_sentiment_block()
            if blk:
                try:
                    import heatmap_ozet as HO
                    ek = HO.ozet_satirlari("XAUUSD")
                    if ek:
                        # uyarı satırının üstüne ekle
                        satirlar = blk.split("\n")
                        i = next((k for k, x in enumerate(satirlar) if x.startswith("Perakende verisi")), len(satirlar))
                        blk = "\n".join(satirlar[:i] + ek + satirlar[i:])
                except Exception:
                    pass
            return blk
        if c == "NAS100":
            return format_nas_sentiment_block()
    except Exception:
        pass
    return ""
