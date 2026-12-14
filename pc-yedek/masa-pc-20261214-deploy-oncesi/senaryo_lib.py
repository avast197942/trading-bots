# -*- coding: utf-8 -*-
"""Grafik SS analizine EK blok (27.11.2026): disiplinli kontrol listesi + 2-4 senaryo (her biri tetik/hedef/GEÇERSİZ KILMA),
Olay riski (4 saat, ABD yüksek etki, ortak FF önbelleği), COT durumu (CFTC önbelleği) ve long/short yoğunlaşma satırları + PNG.
Tamamen kural tabanlı: sayıları gerçek fiyat verisinden kod hesaplar (LLM sayı yazmaz); yüzdeler skor tabanlı TAHMİNDİR.
Mevcut bölümleri değiştirmez; yalnızca metnin sonuna eklenir. Emir YOK."""
import os, time
from datetime import datetime, timedelta
import masa_lib as M, masa_ind as I, akis_lib as A
import grafik_tf as G
import ek_ortak as O
import cot_lib as C
import takvim_lib as T
import yogunlasma_lib as Y

COT_YOL = os.path.join(M.STATE_DIR, "cot_son.json")


def _skor(b, last):
    cl = [x["c"] for x in b[:-1]] + [last]
    e20, e50 = I.ema(cl, 20)[-1], I.ema(cl, 50)[-1]
    r, m = I.rsi(cl), I.macd(cl)
    st, ev, _ = I.structure(b)
    sc = (1 if last > e20 else -1) + (1 if last > e50 else -1) + (1 if e20 > e50 else -1)
    sc += (1 if r and r > 55 else -1 if r and r < 45 else 0) + ((1 if m[2] > 0 else -1) if m else 0)
    sc += 1 if st.startswith("yüks") else -1 if st.startswith("düş") else 0
    return sc, st, e20, e50, r


def _ad(sc):
    return "yukarı" if sc >= 3 else "aşağı" if sc <= -3 else "yatay"


def _guc(sc):
    a = abs(sc)
    return "güçlü" if a >= 5 else "orta" if a >= 3 else "zayıf"


def cot_sonuc(log=print):
    """CFTC önbelleği; 3 günden eskiyse (ve son denemeden 6 saat geçtiyse) yeniler."""
    s = C.yukle(COT_YOL)
    try:
        yas = time.time() - os.path.getmtime(COT_YOL)
    except OSError:
        yas = 1e9
    deneme = os.path.join(M.STATE_DIR, "cot_deneme.txt")
    try:
        son_deneme = os.path.getmtime(deneme)
    except OSError:
        son_deneme = 0
    if yas > 3 * 86400 and time.time() - son_deneme > 6 * 3600:
        try:
            open(deneme, "w").write(M.now().isoformat())
            s = C.analiz(C.veri_cek()); C.kaydet(s, COT_YOL)
        except Exception as e:
            log("COT yenileme hatası " + type(e).__name__)
    return s


def ss_ek(tk, sym, isl, yorum="", log=print, png_yol=None):
    """-> (metin, png_yolu|None)"""
    f = lambda x: A.fmt(x, sym)
    tf, _ = G.tf_sec(yorum, (isl or {}).get("zaman_dilimi"))
    L = ["", "🧭 DİSİPLİNLİ ÇERÇEVE (kontrol listesi + senaryolar; kural tabanlı, gerçek veriden)"]
    b, live = G.tf_bars(tk, tf)
    d, dlive = M.yahoo(tk, "1d", "2y")
    if len(b) < 60 or len(d) < 60:
        return "\n".join(L + ["Veri yetersiz; senaryo hesaplanamadı."]), None
    last = float(live or dlive or b[-1]["c"])
    a = I.atr(b[:-1]) or 0
    ad_ = I.atr(d[:-1]) or a
    sct, stt, e20, e50, r = _skor(b, last)
    scd, std, _, _, _ = _skor(d, last)
    hs, ls = I.swings(b[-200:-1], 4)
    sw = [(p, "") for _, p in hs] + [(p, "") for _, p in ls]
    alt, ust = G._yakin(sw, last, 3, 0.5 * a)
    try:
        z, _ = O.masa_bolgeleri(d, sym, last)
        P = sorted({round(p, 6) for p, _ in (z.get("all_pools") or [])})
    except Exception:
        z, P = None, []
    S1 = alt[0][0] if alt else last - 1.5 * a
    R1 = ust[0][0] if ust else last + 1.5 * a
    S2 = next((p for p, _ in alt[1:] if p < S1 - 0.5 * a), None) or next((p for p in sorted(P, reverse=True) if p < S1 - 0.5 * a), S1 - 1.5 * a)
    R2 = next((p for p, _ in ust[1:] if p > R1 + 0.5 * a), None) or next((p for p in P if p > R1 + 0.5 * a), R1 + 1.5 * a)
    mum = I.candle(b[-2], b[-3])
    tfa = G.TF_AD[tf]
    # 1) kontrol listesi
    L.append(f"1) Trend: 1G {_ad(scd)} ({_guc(scd)}, skor {scd:+d}/6, {std}) · {tfa} {_ad(sct)} ({_guc(sct)}, skor {sct:+d}/6)"
             + (" → zaman dilimleri UYUMLU" if (scd >= 3 and sct >= 3) or (scd <= -3 and sct <= -3) else " → uyum yok/zayıf, risk küçük"))
    L.append(f"2) Destek/direnç ({tfa}): destek {f(S1)} / {f(S2)} · direnç {f(R1)} / {f(R2)}")
    L.append(f"3) EMA: fiyat EMA20 {'üstünde' if last > e20 else 'altında'}, EMA50 {'üstünde' if last > e50 else 'altında'}"
             + f" · RSI {M.num_tr(r, 1) if r is not None else 'veri yok'}")
    L.append("4) Hacim: ücretsiz veride güvenilir merkezi hacim yok (spot FX/CFD) → değerlendirilmedi")
    L.append(f"5) Formasyon/mum: son kapanan {tfa} mum {mum}")
    # 2) senaryolar
    hiz = abs(sct)
    uyum = (scd > 0) == (sct > 0) and scd != 0
    L.append("🎯 SENARYOLAR (yüzdeler skor tabanlı TAHMİN, istatistiksel kesinlik değil; tetik = " + tfa + " mum KAPANIŞI)")
    if sct >= 3 or sct <= -3:
        Y_ = 1 if sct > 0 else -1
        pa = max(40, min(70, 42 + 4 * hiz + (8 if uyum else -6)))
        pc = 20 if hiz >= 4 else 25
        pb = 100 - pa - pc
        if Y_ > 0:
            L.append(f"A) Yukarı devam %{pa}: tetik {f(R1)} üstü kapanış · hedef {f(R2)}" + (f", {f(next((p for p in P if p > R2 + 0.3 * a), R2 + a))}" if P else "")
                     + f" · GEÇERSİZ: {f(S1 - 0.25 * a)} altı kapanış")
            L.append(f"B) Dönüş/derin düzeltme %{pb}: tetik {f(S1)} altı kapanış · hedef {f(S2)} · GEÇERSİZ: {f(R1)} üstü kapanış")
        else:
            L.append(f"A) Aşağı devam %{pa}: tetik {f(S1)} altı kapanış · hedef {f(S2)}" + (f", {f(next((p for p in sorted(P, reverse=True) if p < S2 - 0.3 * a), S2 - a))}" if P else "")
                     + f" · GEÇERSİZ: {f(R1 + 0.25 * a)} üstü kapanış")
            L.append(f"B) Dönüş/tepki yükselişi %{pb}: tetik {f(R1)} üstü kapanış · hedef {f(R2)} · GEÇERSİZ: {f(S1)} altı kapanış")
        L.append(f"C) Yatay %{pc}: {f(S1)}–{f(R1)} arası sıkışma, kenarlardan işlem/bekle · GEÇERSİZ: iki yönden biri kapanışla kırılırsa")
    else:
        pr_ = 45 if hiz <= 1 else 40
        yuk = 50 + (8 if scd > 0 else -8 if scd < 0 else 0) + (4 if sct > 0 else -4 if sct < 0 else 0)
        pu = round((100 - pr_) * yuk / 100); pd = 100 - pr_ - pu
        L.append(f"A) Yatay %{pr_}: {f(S1)}–{f(R1)} arası; ortada işlem yok · GEÇERSİZ: kenarlardan biri kapanışla kırılırsa")
        L.append(f"B) Yukarı kırılım %{pu}: tetik {f(R1)} üstü kapanış · hedef {f(R2)} · GEÇERSİZ: {f(S1)} altına dönüş")
        L.append(f"C) Aşağı kırılım %{pd}: tetik {f(S1)} altı kapanış · hedef {f(S2)} · GEÇERSİZ: {f(R1)} üstüne dönüş")
    if ad_ and abs(R1 - S1) < 0.3 * ad_:
        L.append("⚠️ Destek-direnç çok dar (günlük ATR'nin %30'undan az): sahte kırılım riski yüksek.")
    # 3) olay riski
    try:
        ol, _, _ = T.ortak_olaylar()
        n = T.olay_riski_notu(ol, M.now(), saat=4, gecmis_dk=30)
        L.append(n.replace("\u26a0\ufe0f ", "⚠️ ") if n else "Olay riski: 4 saat içinde yüksek etkili ABD verisi yok (FF ortak önbellek).")
    except Exception as e:
        log("olay riski hatası " + type(e).__name__)
    # 4) COT
    try:
        cs = cot_sonuc(log)
        c = C.ss_cot_satiri(sym, cs)
        L.append(c if c else "COT durumu: bu enstrüman için CFTC karşılığı yok.")
    except Exception as e:
        L.append(f"COT durumu: alınamadı ({type(e).__name__}).")
    # 5) yogunlasma
    png = None
    try:
        yr = Y.yogunlasma(sym, O.YDIR, zones=z)
        sat = Y.satirlar(yr, fiyat=last)
        L.append("🎯 LONG/SHORT YOĞUNLAŞMA (" + {"fxssi_oanda": "OANDA pozisyon defteri", "kripto_oi_tahmin": "TAHMİN",
                                                 "coinglass": "Coinglass"}.get(yr["kaynak"], "yalnız masa havuzu") + "):")
        bant = [x for x in sat if not x.startswith("Not: ")]; notlar = [x for x in sat if x.startswith("Not: ")]
        L += ["• " + x for x in bant[:6]] + ["• " + x for x in notlar]
        if png_yol:
            try:
                png = Y.grafik(yr, png_yol, fiyat=last)
            except Exception as e:
                log("yoğunlaşma grafiği yok " + type(e).__name__)
    except Exception as e:
        L.append(f"Yoğunlaşma bölgeleri alınamadı ({type(e).__name__}).")
    return "\n".join(L), png
