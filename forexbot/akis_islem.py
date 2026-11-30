"""E) Enstruman ekran goruntusu -> tam analiz eki (KA-20). Mevcut Islem Kontrol Botu'na (islem_kontrol_telegram.py) eklenir; ayri token/dinleyici YOK
(ayni bot iki getUpdates ile calisamaz). Grafik okuma (enstruman, zaman dilimi, yon/giris/SL/TP) mevcut Gemini goruntu okuyucusuyla yapilir;
bu modul o sonuca para akisi, G/H/A destek-direnc, plan (yon, giris bolgesi, stop, hedefler), %1 risk boyutu, 3* veri / MB karari uyarisi,
faiz durumu ve guven seviyesini ekler. Yalnizca yetkili kullanicilar (FOREXBOT_YETKILI_ID) ve ana grup yoneticileri icin.
Ayrica Yetkili kullanicinin kendi islem karnesi komutlari: /islemim, /kapat, /karnem. Emir YOK."""
import json, os, re, time
from datetime import datetime
import akis_lib as A, masa_lib as M, masa_ind as I, masa_report as R

GRUP = M.env_id("FOREXBOT_ANA_GRUP_ID")
MAP = {"GC=F": "XAUUSD", "XAUUSD=X": "XAUUSD", "SI=F": "XAGUSD", "NQ=F": "US100", "^NDX": "US100", "EURUSD=X": "EURUSD", "GBPUSD=X": "GBPUSD",
       "JPY=X": "USDJPY", "USDJPY=X": "USDJPY", "BTC-USD": "BTC", "ETH-USD": "ETH", "AUDUSD=X": "AUDUSD", "NZDUSD=X": "NZDUSD",
       "CAD=X": "USDCAD", "USDCAD=X": "USDCAD", "CHF=X": "USDCHF", "USDCHF=X": "USDCHF", "DX-Y.NYB": "DXY"}
BOT_OF = {"XAUUSD": "akis_emtia", "XAGUSD": "akis_emtia", "US100": "akis_endeks", "BTC": "akis_kripto", "ETH": "akis_kripto"}
_YCACHE = {}


def yetkili(bot, uid):
    """Yetkili kullanici veya grup yoneticisi (10 dk onbellek)."""
    if uid in A.ayar().get("yetkili", []):
        return True
    k = ("adm", uid); c = _YCACHE.get(k)
    if c and time.time() - c[0] < 600:
        return c[1]
    r = bot.api("getChatMember", chat_id=GRUP, user_id=uid)
    ok = bool(r.get("ok")) and (r.get("result") or {}).get("status") in ("creator", "administrator")
    _YCACHE[k] = (time.time(), ok)
    return ok


def akis_of(sym):
    b = BOT_OF.get(sym) or ("akis_fx" if sym in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF") else None)
    if not b:
        return None, None
    st = A.oku(f"{b}.json")
    if time.time() - st.get("epoch", 0) > 3600:
        return None, "akış verisi bayat (bot son 1 saatte çalışmadı)"
    v = (st.get("skor") or {}).get(sym)
    return (v, None) if v else (None, "akış skoru yok")


def ek_blok(ozet, log=print):
    """ozet: islem_kontrol.kontrol_et ozeti. -> ek metin (bos ise '')."""
    tk = ozet.get("sembol")
    if not tk:
        return ""
    isl = ozet.get("isl") or {}
    sym = MAP.get(tk, re.sub(r"[^A-Z0-9]", "", tk.upper())[:10] or "X")
    try:
        d, live = M.yahoo(tk, "1d", "2y")
    except Exception as e:
        return f"\n\n🌊 Tam analiz eki: fiyat verisi alınamadı ({type(e).__name__})."
    if live is None and d:
        live = d[-1]["c"]
    r = I.analyze(sym if sym in I.DXY_INVERSE or sym in M.SYMS else sym, d, False, live, None)
    if "error" in r:
        return ""
    try:
        dd, dl, src = M.dxy_bars()
        r["dxy"] = I.dxy_from_bars(dd, dl) if dd else None
    except Exception:
        r["dxy"] = None
    kar, neden = R.karar_of(r); act, wait = R._act(kar)
    T = 1 if (act == "AL" or wait == "AL") else -1 if (act == "SAT" or wait == "SAT") else 0
    kul = isl.get("yon")
    Y = 1 if kul == "long" else -1 if kul == "short" else T
    last = r["last"]; a = r["atr"]
    L = ["", "🌊 TAM ANALİZ (para akışı + faiz + takvim)"]
    if isl.get("zaman_dilimi"):
        L.append(f"Grafik zaman dilimi (görüntüden): {isl['zaman_dilimi']} — seviyeler günlük/haftalık/aylık veriden hesaplanır.")
    # akis
    fl, fnot = akis_of(sym)
    F = fl["skor"] if fl else 0
    if fl:
        uy = "uyumlu" if (F > 0 and Y > 0) or (F < 0 and Y < 0) else "AYKIRI" if F and Y and (F > 0) != (Y > 0) else "nötr"
        L.append(f"Para akışı: {F:+d} ({'; '.join(fl['neden'][:2])}) → yön ile {uy}")
    else:
        L.append(f"Para akışı: {fnot or 'bu enstrüman akış botlarının kapsamında değil'}; genel rejime bakılır.")
        uy = "nötr"
    en = A.oku("akis_endeks.json").get("ek") or {}
    fx = A.oku("akis_fx.json").get("ek") or {}
    L.append(f"Rejim: {en.get('rejim', 'veri yok')} | USD: {fx.get('usd_yon', 'veri yok')}")
    # plan
    yon_ad = "AL (long)" if Y > 0 else "SAT (short)" if Y < 0 else "BEKLE (yön net değil)"
    L.append(f"Yön: {yon_ad}" + (" — sizin grafiğinizdeki yön" if kul else f" — teknik karar: {kar}"))
    side = "long" if Y > 0 else "short" if Y < 0 else None
    z = (r.get("zones") or {}).get(side) if side else None
    giris = isl.get("giris") or (z or {}).get("entry")
    sl = isl.get("sl") or (z or {}).get("sl")
    tps = list(isl.get("tp") or []) or [x for x in ((z or {}).get("tp1"), (z or {}).get("tp2")) if x]
    if z:
        L.append(f"Giriş bölgesi (iğne): {A.fmt(z['zone'][0], sym)} – {A.fmt(z['zone'][1], sym)}")
    ig = A.igne_satiri(sym, A.igne_ozet(r.get("zones")), F, Y)
    if ig:
        L.append(ig)
    if side:
        L.append(f"Giriş: {A.fmt(giris, sym)} | Stop: {A.fmt(sl, sym)} | Hedefler: " + (", ".join(A.fmt(t, sym) for t in tps[:3]) if tps else "veri yok"))
        if giris and sl and abs(giris - sl) > 0:
            mes = abs(giris - sl)
            L.append(f"%1 risk: pozisyon = (hesap × %1) ÷ stop mesafesi. 10.000 USD hesapta 100 USD ÷ {A.fmt(mes, sym)} = {M.num_tr(100 / mes, 2)} birim "
                     f"(stop ≈ {M.num_tr(mes / a, 2)} ATR). Lot karşılığını kendi aracı kurumunuzun kontrat büyüklüğüyle hesaplayın.")
            if tps:
                L.append("Risk/getiri: " + ", ".join(f"TP{i + 1} {M.num_tr(abs(t - giris) / mes, 2)}R" for i, t in enumerate(tps[:3])))
        else:
            L.append("Stop yok: stop'suz işlem önerilmez.")
    # D/R
    from akis_birlestirici import sr_seviyeleri
    sp, rs, yakin = sr_seviyeleri(sym, d, last)
    if yakin:
        alt = [x for x in yakin if x[0] < last][:3]; ust = [x for x in yakin if x[0] > last][:3]
        L.append("Destekler (G/H/A): " + (", ".join(f"{A.fmt(p, sym)} {n}" for p, n in alt) or "yok"))
        L.append("Dirençler (G/H/A): " + (", ".join(f"{A.fmt(p, sym)} {n}" for p, n in ust) or "yok"))
    if uy == "AYKIRI":
        L.append("⚠️ Para akış yönüne aykırı: yalnızca yakın destek/direnç tepkisiyle, küçük riskle düşünülebilir.")
    # takvim / faiz
    evs = A.takvim()
    kk, kn = A.karartma(sym, evs)
    if kk:
        L.append(f"⏸ Şu an sinyal yasağı: {kn}")
    yk = A.yaklasan(sym if sym in A.ETKI else None, 24, evs)
    if yk:
        L.append("⏰ 24 saat içinde 3★/faiz kararı: " + "; ".join(f"{e['dt']:%d.%m %H:%M} {e['cur']} {e['title']}" + (" (MB KARARI)" if e["mb"] else "") for e in yk[:4]))
    fz = A.oku("faiz.json")
    if fz.get("getiri"):
        ton = (fz.get("fed_ton_ozet") or {}).get("yorum")
        L.append(f"Faiz: ABD 10Y %{A.fmt(fz['getiri'].get('US10Y'), 'X10')}, 2s10s {A.fmt(fz.get('egri_2s10s_bp'), 'BP')} bp"
                 + (f", Fed tonu {ton}" if ton else "") + (f", reel 10Y 5g {fz['reel10']['degisim_5g_bp']:+.0f} bp" if (fz.get("reel10") or {}).get("degisim_5g_bp") is not None else ""))
    # guven
    if not side:
        g = "—"
    elif uy == "AYKIRI" or kk:
        g = "DÜŞÜK"
    elif uy == "uyumlu" and abs(F) >= 2 and (T == Y):
        g = "YÜKSEK"
    else:
        g = "DÜŞÜK"
    L.append(f"Güven: {g}" + (" (teknik ve para akışı aynı yönde)" if g == "YÜKSEK" else ""))
    L.append("Bilgi amaçlıdır, yatırım tavsiyesi değildir.")
    return "\n".join(L)


# ------------------------------------------------------------------ Yetkili kullanicinin kendi islem karnesi
KARNE = "yetkili_karne.json"
YARDIM = ("Kendi işlem karneniz:\n/islemim XAUUSD long 3750 sl 3730 tp 3800  → işlemi kaydeder\n/kapat <no> <çıkış fiyatı>  → kapatır, R hesaplar\n"
          "/karnem  → özet (işlem sayısı, isabet, toplam R)")


def komut(bot, msg):
    """True dondururse mesaj islendi. Yalniz yetkili kullanici (ayar 'yetkili')."""
    t = (msg.get("text") or "").strip()
    m = re.match(r"^/(islemim|kapat|karnem)(@\w+)?\b(.*)$", t, re.I | re.S)
    if not m:
        return False
    uid = (msg.get("from") or {}).get("id")
    chat = msg["chat"]["id"]; mid = msg.get("message_id")
    if uid not in A.ayar().get("yetkili", []):
        return False
    k, arg = m.group(1).lower(), m.group(3).strip()
    st = A.oku(KARNE, {"islemler": []})
    L = st["islemler"]
    if k == "islemim":
        p = re.match(r"([A-Za-z0-9./=^-]+)\s+(long|short|al|sat)\s+([\d.,]+)\s+sl\s+([\d.,]+)(?:\s+tp\s+([\d.,]+))?", arg, re.I)
        if not p:
            bot.gonder(chat, YARDIM, mid); return True
        f = lambda s: float(s.replace(",", "."))
        yon = "long" if p.group(2).lower() in ("long", "al") else "short"
        no = (max([x["no"] for x in L]) + 1) if L else 1
        L.append({"no": no, "sym": p.group(1).upper(), "yon": yon, "giris": f(p.group(3)), "sl": f(p.group(4)), "tp": f(p.group(5)) if p.group(5) else None,
                  "acilis": M.now().isoformat(timespec="minutes"), "durum": "açık"})
        A.yaz(KARNE, st)
        bot.gonder(chat, f"✅ İşlem #{no} kaydedildi: {p.group(1).upper()} {yon} giriş {p.group(3)} SL {p.group(4)}" + (f" TP {p.group(5)}" if p.group(5) else ""), mid)
        return True
    if k == "kapat":
        p = re.match(r"#?(\d+)\s+([\d.,]+)", arg)
        x = next((x for x in L if p and x["no"] == int(p.group(1))), None)
        if not x or x["durum"] != "açık":
            bot.gonder(chat, "Açık işlem bulunamadı. " + YARDIM, mid); return True
        cik = float(p.group(2).replace(",", "."))
        risk = abs(x["giris"] - x["sl"]) or 1e-9
        x.update(cikis=cik, kapanis=M.now().isoformat(timespec="minutes"), durum="kapandı",
                 r=round(((cik - x["giris"]) if x["yon"] == "long" else (x["giris"] - cik)) / risk, 2))
        A.yaz(KARNE, st)
        bot.gonder(chat, f"İşlem #{x['no']} kapandı: {x['r']:+.2f}R".replace(".", ","), mid)
        return True
    kap = [x for x in L if x["durum"] == "kapandı"]
    if not kap:
        bot.gonder(chat, f"Henüz kapanmış işlem yok ({sum(1 for x in L if x['durum'] == 'açık')} açık).\n" + YARDIM, mid); return True
    w = sum(1 for x in kap if x["r"] > 0); tot = sum(x["r"] for x in kap)
    per = {}
    for x in kap:
        per.setdefault(x["sym"], []).append(x["r"])
    txt = (f"📒 Kendi karneniz: {len(kap)} kapanan işlem, isabet %{w / len(kap) * 100:.0f}, toplam {tot:+.2f}R, ortalama {tot / len(kap):+.2f}R\n".replace(".", ",")
           + "\n".join(f"{s}: {len(v)} işlem, {sum(v):+.2f}R".replace(".", ",") for s, v in per.items())
           + f"\nAçık: {sum(1 for x in L if x['durum'] == 'açık')}")
    bot.gonder(chat, txt, mid)
    return True
