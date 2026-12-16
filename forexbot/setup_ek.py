# -*- coding: utf-8 -*-
"""Setup Tarayıcı ek teknik teyitler: Fibonacci, Pivot, Price Action (mum), SMT, Gann.
Genel analizdeki (masa_ind) hazır hesapları SADECE OKUR; başka dosyayı değiştirmez.
Her yöntem küçük katkı verir (toplam -10..+15 ile sınırlı), mevcut skor ölçeği korunur."""
import os, sys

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
        pass
    if sembol in ("EURUSD", "CADCHF", "AUDCAD"): return f"{x:.5f}"
    if sembol == "USDJPY": return f"{x:.3f}"
    return f"{x:.2f}"

def _yakin(fiyat, seviye, atr, k=0.25):
    return seviye is not None and atr and abs(fiyat - seviye) <= k * atr

def ek_teyitler(sembol, yon, tf, smt_sonuc=None):
    """-> (puan, [mesaj satirlari], {yontem: puan})"""
    satir, detay = [], {}
    fiyat, atr = tf.get("last"), tf.get("atr")
    if not fiyat or not atr:
        return 0, ["📐 Ek teyit: veri yok"], {}
    lng = yon == "long"

    # --- Fibonacci (geri çekilme seviyeleri = tepki bölgeleri)
    p = 0
    fb = tf.get("fib") or {}
    lv = fb.get("lv") or {}
    if lv:
        yk = [(r, v) for r, v in lv.items() if _yakin(fiyat, v, atr)]
        if yk:
            r, v = min(yk, key=lambda x: abs(x[1] - fiyat))
            up = str(fb.get("dir", "")).startswith("yukarı")
            destekleyici = (lng and up) or ((not lng) and (not up))
            p = 5 if destekleyici else 2
            satir.append(f"📐 Fib {str(r).replace('.', ',')} yakın ({_fp(v, sembol)})" + ("" if destekleyici else " – karşı hareket düzeltmesi"))
        else:
            r, v = min(lv.items(), key=lambda x: abs(x[1] - fiyat))
            satir.append(f"📐 Fib: yakın seviye yok (en yakın {str(r).replace('.', ',')} {_fp(v, sembol)})")
    else:
        satir.append("📐 Fib: veri yok")
    detay["fib"] = p

    # --- Pivot (günlük + haftalık klasik pivot)
    p = 0
    pv = tf.get("pivot") or {}
    if pv:
        if lng:
            iyi = [(k, pv[k]) for k in ("P", "S1", "S2") if k in pv and _yakin(fiyat, pv[k], atr)]
            kotu = [(k, pv[k]) for k in ("R1", "R2") if k in pv and _yakin(fiyat, pv[k], atr)]
        else:
            iyi = [(k, pv[k]) for k in ("P", "R1", "R2") if k in pv and _yakin(fiyat, pv[k], atr)]
            kotu = [(k, pv[k]) for k in ("S1", "S2") if k in pv and _yakin(fiyat, pv[k], atr)]
        pw = tf.get("pivot_w") or {}
        w_iyi = [k for k in (("P", "S1") if lng else ("P", "R1")) if k in pw and _yakin(fiyat, pw[k], atr, 0.3)]
        if iyi:
            k, v = min(iyi, key=lambda x: abs(x[1] - fiyat)); p += 4
            satir.append(f"🎯 Pivot {k} {_fp(v, sembol)} yakın ({'destek' if lng else 'direnç'})")
        elif kotu:
            k, v = min(kotu, key=lambda x: abs(x[1] - fiyat)); p -= 3
            satir.append(f"⚠️ Pivot {k} {_fp(v, sembol)} yakın ({'direnç' if lng else 'destek'}, ters)")
        else:
            satir.append(f"🎯 Pivot P {_fp(pv.get('P'), sembol)}: fiyata yakın değil")
        if w_iyi:
            p += 2; satir[-1] += f" | haftalık w{w_iyi[0]} yakın"
    else:
        satir.append("🎯 Pivot: veri yok")
    detay["pivot"] = p

    # --- Price Action (mum formasyonu: bugünkü + dünkü kapanmış mum)
    p = 0
    c_bugun, c_dun = tf.get("candle_today"), tf.get("candle")
    def _yon_mum(c):
        if not c: return 0
        if "boğa" in c: return 1
        if "ayı" in c: return -1
        return 0
    guc = lambda c: bool(c) and any(x in c for x in ("pin bar", "yutan", "güçlü"))
    cb, cd = _yon_mum(c_bugun), _yon_mum(c_dun)
    hedef = 1 if lng else -1
    if cb == hedef and guc(c_bugun): p = 5
    elif cb == hedef: p = 2
    elif cb == -hedef and guc(c_bugun): p = -4
    elif cb == -hedef: p = -2
    if cd == hedef and guc(c_dun): p += 2
    elif cd == -hedef and guc(c_dun): p -= 2
    p = max(-5, min(6, p))
    if c_bugun or c_dun:
        satir.append(f"🕯️ PA: bugün {c_bugun or 'veri yok'} | dün {c_dun or 'veri yok'}" + (" ✅" if p > 0 else " ❌" if p < 0 else ""))
    else:
        satir.append("🕯️ PA: veri yok")
    detay["pa"] = p

    # --- SMT (ilişkili enstrüman sapması)
    p = 0
    if smt_sonuc is None:
        satir.append("🔀 SMT: bu sembol için tanımlı ilişkili çift yok")
    elif not smt_sonuc:
        satir.append("🔀 SMT: veri yok")
    else:
        par = []
        for ad, kod, metin in smt_sonuc:
            par.append(f"{ad}: {metin}")
            if (lng and kod == "boğa") or ((not lng) and kod == "ayı"): p += 5
            elif (lng and kod == "ayı") or ((not lng) and kod == "boğa"): p -= 5
        p = max(-5, min(5, p))
        satir.append("🔀 SMT " + " | ".join(par) + (" ✅" if p > 0 else " ❌" if p < 0 else ""))
    detay["smt"] = p

    # --- Gann Square of 9
    p = 0
    g = tf.get("gann") or {}
    if g:
        yk = [(k, v) for k, v in g.items() if _yakin(fiyat, v, atr, 0.2)]
        if yk:
            k, v = min(yk, key=lambda x: abs(x[1] - fiyat)); p = 2
            satir.append(f"🌀 Gann {k}° {_fp(v, sembol)} yakın")
    detay["gann"] = p

    toplam = max(-10, min(15, sum(detay.values())))
    satir.insert(0, f"📚 <b>Ek teknik teyit:</b> {toplam:+d}")
    return toplam, satir, detay
