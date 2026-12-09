"""Grafik SS analizi - zaman dilimi (TF) bloğu (26.11.2026, t209u/t210u).
Mehmet Bey'in fotoğraf altı yorumuna göre analiz ufku: '2h' -> 30m grafik, '4h' -> 4h grafik, '1D' -> günlük. Yorumda yoksa görseldeki TF.
Hesaplar GERÇEK fiyat verisinden (Yahoo; ücretsiz) yapılır: yapı (HH/HL, BOS/CHoCH), mum formasyonu, EMA20/50/200, RSI, MACD, ATR,
TF destek/direnç (swing), günlük/haftalık/aylık likidite havuzları (masa_ind.pools: PDH/PDL, EQH/EQL, PWH/PWL, CWH/CWL, PMH/PML) ve TF planı.
Veri yoksa 'alınamadı' yazar; asla uydurmaz. Emir YOK. Mevcut modüllerin hiçbirini değiştirmez (yalnızca okur/çağırır)."""
import re
import masa_lib as M, masa_ind as I, akis_lib as A

ACIKLAMA = {"PDH": "dünün tepesi", "PDL": "dünün dibi", "PWH": "geçen hf. tepesi", "PWL": "geçen hf. dibi", "CWH": "bu hf. tepesi",
            "CWL": "bu hf. dibi", "EQH": "eşit tepeler", "EQL": "eşit dipler", "PMH": "geçen ay tepesi", "PML": "geçen ay dibi",
            "CMH": "bu ay tepesi", "CML": "bu ay dibi"}
TF_AD = {"30m": "30 dakikalık", "4h": "4 saatlik", "1D": "günlük"}
TF_UST = {"30m": "30 DAKİKALIK", "4h": "4 SAATLİK", "1D": "GÜNLÜK"}


def _low(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def tf_sec(yorum, gorsel_tf=None):
    """-> (tf, açıklama). tf: '30m' | '4h' | '1D'."""
    t = _low(yorum)
    if re.search(r"(?<![\d.])2\s*(h|sa|saat|saatlik|s)\b|\bh2\b", t):
        return "30m", "yorumunuzda '2h' → 2 saatlik ufuk, 30m grafikle"
    if re.search(r"(?<![\d.])4\s*(h|sa|saat|saatlik|s)\b|\bh4\b", t):
        return "4h", "yorumunuzda '4h' → 4 saatlik grafikle"
    if re.search(r"(?<![\d.])1\s*(d|g|gün|gun)\b|\bd1\b|günlük|gunluk|daily", t):
        return "1D", "yorumunuzda '1D' → günlük grafikle"
    ham = (gorsel_tf or "").strip().replace(" ", "")
    if re.fullmatch(r"\d+", ham):                       # TradingView: '30' = 30 dk, '240' = 4 saat
        n = int(ham)
        if n <= 120:
            return "30m", f"yorumda ufuk yok; görseldeki {ham} dk → 30m grafikle"
        if n < 1440:
            return "4h", f"yorumda ufuk yok; görseldeki {ham} dk → 4h grafikle"
    if re.fullmatch(r"\d*M", ham):                      # büyük M = ay
        return "1D", f"yorumda ufuk yok; görseldeki {ham} (aylık) → günlük grafikle"
    g = ham.lower()
    m = re.match(r"^(\d+)?\s*(m|min|dk|h|s|saat|d|g|w|hf|mo|ay)", g)
    if m:
        n = int(m.group(1) or 1); u = m.group(2)
        if u in ("m", "min", "dk") or (u in ("h", "s", "saat") and n <= 2):
            return "30m", f"yorumda ufuk yok; görseldeki {gorsel_tf} → 30m grafikle"
        if u in ("h", "s", "saat"):
            return "4h", f"yorumda ufuk yok; görseldeki {gorsel_tf} → 4h grafikle"
        return "1D", f"yorumda ufuk yok; görseldeki {gorsel_tf} → günlük grafikle"
    return "1D", "yorumda ve görselde zaman dilimi yok → günlük grafikle"


def _resample(b, sec):
    out = []
    for x in b:
        k = x["t"] - x["t"] % sec
        if out and out[-1]["t"] == k:
            o = out[-1]; o["h"] = max(o["h"], x["h"]); o["l"] = min(o["l"], x["l"]); o["c"] = x["c"]
        else:
            out.append({"t": k, "o": x["o"], "h": x["h"], "l": x["l"], "c": x["c"]})
    return out


def tf_bars(tk, tf):
    if tf == "30m":
        b, live = M.yahoo(tk, "30m", "30d")
    elif tf == "4h":
        b, live = M.yahoo(tk, "60m", "180d"); b = _resample(b, 14400)
    else:
        b, live = M.yahoo(tk, "1d", "2y")
    return b, live


def _yakin(items, last, n=3, gap=0.0):
    """Fiyatın altı/üstündeki en yakın n seviye; gap>0 ise birbirine / fiyata gap'ten yakın olanlar elenir (gürültü)."""
    def sec(lst):
        out = []
        for x in lst:
            if abs(x[0] - last) < gap or any(abs(x[0] - y[0]) < gap for y in out):
                continue
            out.append(x)
            if len(out) >= n:
                break
        return out
    return sec(sorted([x for x in items if x[0] < last], reverse=True)), sec(sorted([x for x in items if x[0] > last]))


def blok(tk, sym, isl, yorum="", d_gunluk=None, log=print):
    """-> metin. isl: islem_kontrol okuma sonucu (yon/giris/sl/tp/gorunen_fiyat/zaman_dilimi)."""
    tf, neden = tf_sec(yorum, (isl or {}).get("zaman_dilimi"))
    f = lambda x: A.fmt(x, sym)
    L = ["", f"⏱ {TF_UST[tf]} ANALİZ ({neden})"]
    try:
        b, live = tf_bars(tk, tf)
    except Exception as e:
        log("tf veri hatası " + type(e).__name__)
        return "\n".join(L + [f"{TF_AD[tf]} fiyat verisi alınamadı ({type(e).__name__}); bu bölüm hesaplanamadı."])
    if len(b) < 60:
        return "\n".join(L + [f"{TF_AD[tf]} fiyat verisi yetersiz ({len(b)} mum); bu bölüm hesaplanamadı."])
    last = float(live) if live else b[-1]["c"]
    cl = [x["c"] for x in b[:-1]] + [last]
    a = I.atr(b[:-1]) or 0
    e20, e50 = I.ema(cl, 20)[-1], I.ema(cl, 50)[-1]
    e200 = I.ema(cl, 200)[-1] if len(cl) >= 200 else None
    r, m = I.rsi(cl), I.macd(cl)
    st, ev, _ = I.structure(b)
    mum1 = I.candle(b[-2], b[-3]); mum0 = I.candle(b[-1], b[-2])
    sc = (1 if last > e20 else -1) + (1 if last > e50 else -1) + (1 if e20 > e50 else -1)
    sc += (1 if r and r > 55 else -1 if r and r < 45 else 0) + ((1 if m[2] > 0 else -1) if m else 0)
    sc += 1 if st.startswith("yüks") else -1 if st.startswith("düş") else 0
    bias = "boğa" if sc >= 3 else "ayı" if sc <= -3 else "yatay"
    gf = (isl or {}).get("gorunen_fiyat")
    if gf and last:
        fark = abs(gf / last - 1) * 100
        L.append(f"Görsel fiyat {f(gf)} / gerçek veri {f(last)}" + (" ✅ tutarlı" if fark <= 0.6 else
                 f" ⚠️ %{M.num_tr(fark, 2)} fark (spot/vadeli/CFD farkı olabilir; seviyeler gerçek veriye göre)"))
    else:
        L.append(f"Güncel (gerçek veri, Yahoo {tk}): {f(last)}")
    L.append(f"Yapı: {st}" + (f" · son olay {ev.split()[0]} {f(float(ev.split()[1]))}" if ev else " · yeni BOS/CHoCH yok")
             + f" · eğilim {bias} (skor {sc:+d}/6)")
    L.append(f"Mum (PA): son kapanan {mum1}; açık mum {mum0}")
    L.append(f"EMA20/50/200: {f(e20)}/{f(e50)}/{f(e200) if e200 else 'veri yok'} → fiyat EMA20'nin {'üstünde' if last > e20 else 'altında'}, "
             f"EMA50'nin {'üstünde' if last > e50 else 'altında'}")
    L.append(f"RSI {M.num_tr(r, 1) if r is not None else 'veri yok'}"
             + (" (aşırı alım)" if r and r >= 70 else " (aşırı satım)" if r and r <= 30 else "")
             + (f" · MACD histogram {'pozitif (alıcılı)' if m[2] > 0 else 'negatif (satıcılı)'}" if m else " · MACD veri yok")
             + f" · ATR({tf}) {f(a)}")
    hs, ls = I.swings(b[-200:-1], 4)
    sw = [(p, "swing tepe") for _, p in hs] + [(p, "swing dip") for _, p in ls]
    alt, ust = _yakin(sw, last, 3, 0.5 * a)
    L.append(f"{TF_AD[tf].capitalize()} destek: " + (", ".join(f(p) for p, _ in alt) or "yok") + " | direnç: " + (", ".join(f(p) for p, _ in ust) or "yok"))
    # likidite havuzlari (gunluk veriden, mevcut masa kurali)
    havuz = []
    try:
        d = d_gunluk
        if d is None:
            d, _ = M.yahoo(tk, "1d", "2y")
        ad = I.atr(d[:-1])
        P = {}
        for mode in ("normal", "data"):
            for px, nm in I.pools(d, sym, ad, mode):
                P[round(px, 6)] = nm
        havuz = sorted(P.items())
        ha, hu = _yakin(havuz, last, 4)
        ack = lambda nm: "+".join(f"{k} ({ACIKLAMA.get(k, k)})" if i == 0 else k for i, k in enumerate(nm.split("+")))
        L.append("💧 Likidite havuzları (üstte, stop/iğne hedefi): " + ("; ".join(f"{f(p)} {ack(n)}" for p, n in hu) or "yok"))
        L.append("💧 Likidite havuzları (altta): " + ("; ".join(f"{f(p)} {ack(n)}" for p, n in ha) or "yok"))
    except Exception as e:
        L.append(f"Likidite havuzları alınamadı ({type(e).__name__}).")
    # TF plani
    kul = (isl or {}).get("yon")
    Y = 1 if kul == "long" else -1 if kul == "short" else (1 if bias == "boğa" else -1 if bias == "ayı" else 0)
    if not Y:
        L.append(f"{TF_AD[tf].capitalize()} plan: yön net değil → BEKLE; {f(alt[0][0]) if alt else '—'} desteği / {f(ust[0][0]) if ust else '—'} direnci kırılımı beklenir.")
    elif a:
        giris = (isl or {}).get("giris") or last
        if Y > 0:
            dip = next((p for p, _ in alt if p < giris), None)
            sl = (isl or {}).get("sl") or min((dip - 0.25 * a) if dip else giris - 1.5 * a, giris - 1.0 * a)
            hedef = sorted({p for p, _ in ust if p > giris + 1.0 * a} | {p for p, _ in havuz if giris + 1.0 * a < p})
        else:
            tepe = next((p for p, _ in ust if p > giris), None)
            sl = (isl or {}).get("sl") or max((tepe + 0.25 * a) if tepe else giris + 1.5 * a, giris + 1.0 * a)
            hedef = sorted({p for p, _ in alt if p < giris - 1.0 * a} | {p for p, _ in havuz if p < giris - 1.0 * a}, reverse=True)
        tps = list((isl or {}).get("tp") or []) or hedef[:2]
        risk = abs(giris - sl) or 1e-9
        kaynak = "sizin grafiğinizdeki" if kul else f"{TF_AD[tf]} eğilime göre"
        L.append(f"{TF_AD[tf].capitalize()} plan ({kaynak}): {'LONG' if Y > 0 else 'SHORT'} · giriş {f(giris)} · SL {f(sl)} ({M.num_tr(risk / a, 2)} ATR)"
                 + (" · " + ", ".join(f"TP{i + 1} {f(t)} ({M.num_tr(abs(t - giris) / risk, 2)}R)" for i, t in enumerate(tps[:3])) if tps else " · hedef seviyesi bulunamadı"))
        if (Y > 0 and bias == "ayı") or (Y < 0 and bias == "boğa"):
            L.append(f"⚠️ Yön, {TF_AD[tf]} eğilime aykırı; teyit (CHoCH/kırılım) olmadan risk küçük tutulmalı.")
    return "\n".join(L)
