# -*- coding: utf-8 -*-
"""Setup Skorlama Motoru v3 - Gerçek masa_ind.analyze() formatıyla uyumlu."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

try: import masa_lib as M
except ImportError: M = None

try:
    from forexbot.config import settings
except ImportError:
    settings = None

TSI = timezone(timedelta(hours=3))

SESSIONS = {
    "USDJPY": {"tokyo": (0, 9), "london": (9, 17), "ny": (15, 24)},
    "XAUUSD": {"london": (10, 17), "ny": (15, 23)},
    "EURUSD": {"london": (10, 17), "ny": (15, 23)},
    "US100":  {"ny": (16, 23)},
    "GER40":  {"london": (10, 18)},
}

DXY_ILISKI = {
    "XAUUSD": "ters", "US100": "ters", "EURUSD": "ters", "GBPUSD": "ters",
    "USDJPY": "duz", "USDCAD": "duz", "USDCHF": "duz",
    "CADCHF": "yok", "AUDCAD": "yok", "GER40": "yok",
}

@dataclass
class SetupSkor:
    sembol: str; yon: str; skor: int; skor_session: int
    giris: float; sl: float; tp1: float; tp2: Optional[float]; rr: float
    kriterler: Dict[str, int]; bonus_dxy: int; bonus_para_akisi: int; session_carpan: float
    tf_1d: Dict; tf_2h: Dict; tf_30dk: Dict; haftalik_dd: Dict; igne_bolgeleri: Dict
    notlar: List[str]; veri_gunu: Optional[str]; veri_uyari: Optional[str]
    dxy_durum: Optional[str]; dxy_teyit: Optional[str]; premium_discount: Optional[str]
    yapi_olayi: Optional[str]
    bonus_ek2: int = 0; ek2_satirlar: List[str] = field(default_factory=list); ek2_detay: Dict = field(default_factory=dict)
    bonus_ek: int = 0; ek_satirlar: List[str] = field(default_factory=list); ek_detay: Dict = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(TSI))

def _zones_to_levels(zones):
    destekler, direncler = [], []
    long_z = zones.get("long")
    if long_z and long_z.get("zone"):
        lo, hi = long_z["zone"]
        destekler.append(long_z.get("sl", lo))
        direncler.append((lo + hi) / 2)
    short_z = zones.get("short")
    if short_z and short_z.get("zone"):
        lo, hi = short_z["zone"]
        direncler.append(short_z.get("sl", hi))
        destekler.append((lo + hi) / 2)
    return sorted(destekler), sorted(direncler)

def _igne_bolgeleri_cikar(zones):
    yukari, asagi = [], []
    long_z = zones.get("long")
    if long_z:
        if long_z.get("sl"): asagi.append(long_z["sl"])
        for p in long_z.get("pools", []):
            if isinstance(p, (int, float)): asagi.append(p)
    short_z = zones.get("short")
    if short_z:
        if short_z.get("sl"): yukari.append(short_z["sl"])
        for p in short_z.get("pools", []):
            if isinstance(p, (int, float)): yukari.append(p)
    return {"yukari": sorted(set(yukari)), "asagi": sorted(set(asagi))}

def _tf_skor(tf):
    sc = 0
    last = tf.get("last", 0)
    # masa_ind anahtarlari ema20/ema50 ve macd=(..,..,hist); eski anahtarlar yedek
    e20 = tf.get("ema20") if tf.get("ema20") is not None else tf.get("e20")
    e50 = tf.get("ema50") if tf.get("ema50") is not None else tf.get("e50")
    rsi = tf.get("rsi"); macd_hist = tf.get("macd_hist"); structure = tf.get("structure", "")
    if macd_hist is None and isinstance(tf.get("macd"), (tuple, list)) and len(tf["macd"]) >= 3: macd_hist = tf["macd"][2]
    if last and e20: sc += 1 if last > e20 else -1
    if last and e50: sc += 1 if last > e50 else -1
    if e20 and e50: sc += 1 if e20 > e50 else -1
    if rsi is not None: sc += 1 if rsi > 55 else -1 if rsi < 45 else 0
    if macd_hist is not None: sc += 1 if macd_hist > 0 else -1
    if structure:
        if "yüks" in structure or "boğa" in structure: sc += 1
        elif "düş" in structure or "ayı" in structure: sc += -1
    return max(-6, min(6, sc))

def _dxy_teyit(sembol, yon, dxy):
    if not dxy or not dxy.get("px"): return 0, None, None
    iliski = DXY_ILISKI.get(sembol, "yok")
    if iliski == "yok": return 0, "yok", "DXY ile ilişki yok"
    chg = dxy.get("chg", 0) or 0
    strong_up = dxy.get("strong_up") or dxy.get("state") == "güçleniyor"
    strong_down = dxy.get("strong_down") or dxy.get("state") == "zayıflıyor"
    dxy_up = chg > 0.1; dxy_down = chg < -0.1
    
    if yon == "long":
        if (strong_down if iliski == "ters" else strong_up): return 10, "teyit", "DXY güçlü teyit ediyor"
        if (dxy_down if iliski == "ters" else dxy_up): return 5, "teyit", "DXY teyit ediyor"
        if (dxy_up if iliski == "ters" else dxy_down):
            if (strong_up if iliski == "ters" else strong_down): return -10, "celisiyor", "DXY güçlü çelişiyor"
            return -5, "celisiyor", "DXY çelişiyor"
    else:
        if (strong_up if iliski == "ters" else strong_down): return 10, "teyit", "DXY güçlü teyit ediyor"
        if (dxy_up if iliski == "ters" else dxy_down): return 5, "teyit", "DXY teyit ediyor"
        if (dxy_down if iliski == "ters" else dxy_up):
            if (strong_down if iliski == "ters" else strong_up): return -10, "celisiyor", "DXY güçlü çelişiyor"
            return -5, "celisiyor", "DXY çelişiyor"
    return 0, "notr", "DXY yatay"

def _session_carpan(sembol, simdi):
    saat = simdi.hour
    if sembol == "USDJPY":
        if 9 <= saat < 17: return 1.5
        if 0 <= saat < 9 or 15 <= saat < 24: return 1.2
    elif sembol == "XAUUSD":
        if 10 <= saat < 17: return 1.5
        if 15 <= saat < 23: return 1.3
    elif sembol in ("EURUSD", "CADCHF"):
        if 10 <= saat < 17: return 1.5
        if 15 <= saat < 23: return 1.3
    elif sembol == "US100":
        if 16 <= saat < 23: return 1.5
    elif sembol == "GER40":
        if 10 <= saat < 18: return 1.5
    if simdi.weekday() >= 5: return 0.5
    if 0 <= saat < 7: return 0.7
    return 1.0

def _veri_gunu_kontrolu(simdi, takvim):
    if not takvim: return None, None
    simdi_ts = simdi.timestamp()
    uc_yildiz = [e for e in takvim if e.get("yildiz") == 3 and e.get("para") in ("USD", "EUR", "GBP")]
    if not uc_yildiz: return None, None
    en_yakin = min(uc_yildiz, key=lambda e: abs(e["t"] - simdi_ts))
    fark_dk = (en_yakin["t"] - simdi_ts) / 60
    if -30 <= fark_dk <= 30:
        saat_str = datetime.fromtimestamp(en_yakin["t"], TSI).strftime("%H:%M")
        uyari = f"3★ veri: {saat_str} TSİ {en_yakin['para']} {en_yakin['ad']}"
        return ("riskli", uyari) if fark_dk > 0 else ("guvenli", uyari)
    return None, None

def hesapla_skor(sembol, tf_1d, tf_2h, tf_30dk, haftalik_bars, simdi, dxy=None, takvim=None, smt_sonuc=None, gostergeler=None):
    kriterler, notlar = {}, []
    son_fiyat = tf_1d.get("last", 0); atr = tf_1d.get("atr", 0); zones_1d = tf_1d.get("zones", {})
    if not son_fiyat or not atr: return None

    atr_ort = tf_1d.get("atr_ort20", atr)
    if atr_ort and atr < 0.7 * atr_ort:
        if M: M.log(f"{sembol}: düşük volatilite (ATR {atr:.2f} < %70 ort), atlandı", "setup")
        return None

    destekler, direncler = _zones_to_levels(zones_1d)
    igne = _igne_bolgeleri_cikar(zones_1d)
    premium = "indirim" if son_fiyat < tf_1d.get("eq", son_fiyat) else "pahalı"
    yapi = tf_1d.get("struct_event")

    dd = 0
    if destekler and direncler:
        min_m = min(abs(son_fiyat - min(destekler, key=lambda x: abs(x-son_fiyat))), abs(son_fiyat - min(direncler, key=lambda x: abs(x-son_fiyat))))
        if min_m <= 0.3 * atr: dd = 20; notlar.append(f"✅ D/D yakın ({min_m/atr:.2f} ATR)")
        elif min_m <= 0.5 * atr: dd = 10; notlar.append(f"⚠️ D/D nispeten yakın")
    kriterler["dd"] = dd

    igne_p = 0
    en_y_yuk = min(igne["yukari"], key=lambda x: abs(x-son_fiyat), default=None)
    en_y_asa = min(igne["asagi"], key=lambda x: abs(x-son_fiyat), default=None)
    if en_y_yuk and abs(en_y_yuk - son_fiyat) <= 0.5 * atr: igne_p = 20; notlar.append(f"✅ Yukarı iğne yakın")
    elif en_y_asa and abs(en_y_asa - son_fiyat) <= 0.5 * atr: igne_p = 20; notlar.append(f"✅ Aşağı iğne yakın")
    kriterler["igne"] = igne_p

    sc1, sc2, sc3 = _tf_skor(tf_1d), _tf_skor(tf_2h), _tf_skor(tf_30dk)
    tf_t = 0
    if (sc1 > 0) == (sc2 > 0) == (sc3 > 0) and sc1 != 0: tf_t = 15; notlar.append(f"✅ 3TF uyumlu ({'yukarı' if sc1>0 else 'aşağı'})")
    elif (sc1 > 0) == (sc2 > 0) and sc1 != 0: tf_t = 10; notlar.append(f"⚠️ 1D+2H uyumlu")
    elif sc1 != 0 or sc2 != 0: tf_t = 5
    kriterler["tf"] = tf_t

    yon_esik = float(getattr(settings, "setup_yon_esik", 0.7))
    yon = "long" if sc1 >= yon_esik else "short" if sc1 <= -yon_esik else None
    if not yon: return None

    rsi_p = 0
    r1, r3 = tf_1d.get("rsi", 50), tf_30dk.get("rsi", 50)
    if 30 <= r1 <= 70:
        if (yon == "long" and r1 > 50 and r3 > 50) or (yon == "short" and r1 < 50 and r3 < 50): rsi_p += 7
        elif (yon == "long" and r1 > 45) or (yon == "short" and r1 < 55): rsi_p += 3
    if yapi:
        yuk = "↑" in yapi or "boğa" in yapi
        if (yon == "long" and yuk) or (yon == "short" and not yuk): rsi_p += 3; notlar.append(f"✅ Yapı: {yapi}")
    kriterler["rsi"] = min(10, rsi_p)

    rr_p, giris, sl, tp1, tp2, rr = 0, 0, 0, 0, 0, 0
    if yon == "long":
        giris = son_fiyat
        sl_cand = igne.get("asagi", [])
        if zones_1d.get("long", {}).get("sl"): sl_cand.append(zones_1d["long"]["sl"])
        sl = min(sl_cand, default=son_fiyat - atr) if sl_cand else son_fiyat - atr
        risk = abs(giris - sl)
        if risk > 0: tp1, tp2, rr = giris + 2*risk, giris + 3*risk, 2.0
    else:
        giris = son_fiyat
        sl_cand = igne.get("yukari", [])
        if zones_1d.get("short", {}).get("sl"): sl_cand.append(zones_1d["short"]["sl"])
        sl = max(sl_cand, default=son_fiyat + atr) if sl_cand else son_fiyat + atr
        risk = abs(sl - giris)
        if risk > 0: tp1, tp2, rr = giris - 2*risk, giris - 3*risk, 2.0
    if rr >= 2.0: rr_p = 20; notlar.append(f"✅ R:R = {rr:.1f}:1")
    elif rr >= 1.5: rr_p = 10
    kriterler["rr"] = rr_p

    h_p, h_dd = 0, {}
    if haftalik_bars and len(haftalik_bars) >= 20:
        sup_h, res_h = min(b["l"] for b in haftalik_bars[-20:]), max(b["h"] for b in haftalik_bars[-20:])
        h_dd = {"destek": sup_h, "direnç": res_h}
        if yon == "long" and son_fiyat > sup_h: h_p = 15; notlar.append(f"✅ Haftalık destek üstünde")
        elif yon == "short" and son_fiyat < res_h: h_p = 15; notlar.append(f"✅ Haftalık direnç altında")
    kriterler["haftalik"] = h_p

    b_dxy, dxy_dur, dxy_t = _dxy_teyit(sembol, yon, dxy)
    if dxy_dur == "teyit": notlar.append(f"✅ {dxy_t}")
    elif dxy_dur == "celisiyor": notlar.append(f"❌ {dxy_t}")

    v_g, v_u = _veri_gunu_kontrolu(simdi, takvim)
    s_carpan = _session_carpan(sembol, simdi)

    toplam = sum(kriterler.values()) + b_dxy
    if v_g == "riskli": toplam = max(0, toplam - 15); notlar.append(f"⚠️ {v_u} RİSKLİ (-15)")
    elif v_g == "guvenli": toplam = min(120, toplam + 5); notlar.append(f"✅ {v_u} GÜVENLİ (+5)")

    b_pa = 0
    try:
        from forexbot.para_akisi import para_akisi_skoru
        pa = para_akisi_skoru(sembol)
        if pa.skor >= 20: b_pa = 15; notlar.append(f"💰 Para akışı GÜÇLÜ pozitif ({pa.skor:+d})")
        elif pa.skor >= 10: b_pa = 10; notlar.append(f"💰 Para akışı pozitif ({pa.skor:+d})")
        elif pa.skor <= -20: b_pa = -15; notlar.append(f"💸 Para akışı GÜÇLÜ negatif ({pa.skor:+d})")
        elif pa.skor <= -10: b_pa = -10; notlar.append(f"💸 Para akışı negatif ({pa.skor:+d})")
    except Exception as e:
        if M: M.log(f"Para akışı hatası: {type(e).__name__}", "setup")

    toplam += b_pa
    b_ek, ek_satir, ek_detay = 0, [], {}
    try:
        from forexbot.setup_ek import ek_teyitler
        b_ek, ek_satir, ek_detay = ek_teyitler(sembol, yon, tf_1d, smt_sonuc)
    except Exception as e:
        if M: M.log(f"Ek teyit hatası: {type(e).__name__}", "setup")
        ek_satir = ["📐 Ek teyit: veri yok"]
    toplam += b_ek
    b_ek2, ek2_satir, ek2_detay = 0, [], {}
    try:
        from forexbot.setup_ek2 import ek_gostergeler
        b_ek2, ek2_satir, ek2_detay = ek_gostergeler(sembol, yon, tf_1d, gostergeler)
    except Exception as e:
        if M: M.log(f"Ek gosterge hatasi: {type(e).__name__}", "setup")
        ek2_satir = ["📚 Ek göstergeler: veri yok"]
    toplam += b_ek2
    skor_session = int(toplam * s_carpan)
    if skor_session < float(getattr(settings, "setup_skor_esik", 0.7)): return None

    return SetupSkor(sembol=sembol, yon=yon, skor=toplam, skor_session=skor_session, giris=giris, sl=sl, tp1=tp1, tp2=tp2, rr=rr,
                     kriterler=kriterler, bonus_dxy=b_dxy, bonus_para_akisi=b_pa, session_carpan=s_carpan,
                     tf_1d=tf_1d, tf_2h=tf_2h, tf_30dk=tf_30dk, haftalik_dd=h_dd, igne_bolgeleri=igne,
                     notlar=notlar, veri_gunu=v_g, veri_uyari=v_u, dxy_durum=dxy_dur, dxy_teyit=dxy_t,
                     premium_discount=premium, yapi_olayi=yapi,
                     bonus_ek=b_ek, ek_satirlar=ek_satir, ek_detay=ek_detay,
                     bonus_ek2=b_ek2, ek2_satirlar=ek2_satir, ek2_detay=ek2_detay)
