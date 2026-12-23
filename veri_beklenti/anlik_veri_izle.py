# -*- coding: utf-8 -*-
"""ANLIK VERİ izleyici — 2★/3★ veriler açıklandığı anda haber (23.12.2026, t128u).

İstek: "Verinin bir dakika önce başlayıp bir dakika sonra yayınlanacak şekilde haber istiyorum."

Akış (ücretsiz, sıfır Grok kotası, yalnız standart kütüphane, rakam uydurmaz):
  1) Windows görevi "Masa Veri Anlik" her 1 dakikada bir bu betiği başlatır (--tetik).
  2) Bugünün 2★/3★ takvimi 4 kaynaktan PARALEL çekilir (kaynak başına 6 sn zaman aşımı; yavaş kaynak hızlıları bekletmez).
  3) Önümüzdeki ~2,5 dk içinde veri varsa ya da son 30 dk içinde açıklanıp henüz bildirilmemiş veri varsa,
     tek örnek olarak (kilit dosyası) T-60 sn'den itibaren her 8 sn'de bir kaynakları paralel yoklar.
  4) "Gerçekleşen" (actual) bir kaynakta göründüğü anda mesaj kurulur ve (canlı açıksa) hemen gönderilir.
     Aynı dakikada açıklanan veriler tek mesajda toplanır; ilk gelenlerden sonra ~15 sn beklenip aynı dakikanın
     diğer verileri de eklenir (en geç T+60 sn'de yayınlanır).
  5) T+5 dk'ya kadar gerçekleşen gelmezse bir kez "Veri henüz kaynaklara düşmedi (bekleniyor)" notu düşülür;
     gerçekleşen T+30 dk'ya kadar gelirse haber yine yayınlanır ("Mutlaka haber girişi olsun veriden sonra").
  6) Aynı veri iki kez bildirilmez: state/anlik_bildirilen.json (canlı) / state/anlik_kuru_bildirilen.json (kuru deneme).

Varsayılan: DRY-RUN (VERI_BEKLENTI_CANLI_GONDERIM=0). Canlı gönderim yalnızca Mehmet onayıyla açılır. Token yazdırılmaz."""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta, timezone

from etki_motoru import kategori_bul, olay_senaryosu
from kaynaklar import (
    FF_JSON, FF_XML, FXE_URL, FXS_URL, MFX_RSS, TSI, _http_get, _sayisal_deger, birlestir_olaylar,
    parse_forexfactory_json, parse_forexfactory_xml, parse_fxempire, parse_fxstreet, parse_myfxbook,
)
from surpriz_ozet import _fmt_tepki, _konsensus_deger, _olay_anahtari, piyasa_ilk_tepki

VARSAYILAN_KANAL = "-1004294339593"
VARSAYILAN_KONU = "20307"

ONCE_SN = 60          # T-60 sn: izlemeye başla
ERKEN_SN = 150        # tetik, T-150 sn'ye kadar olan veriyi görünce beklemeye geçer (1 dk'lık görev + pay)
GEC_SN = 60           # T+60 sn: aynı dakika grubunda eksik kalsa da elde olanlar yayınlanır
VAZGEC_SN = 300       # T+5 dk: "henüz düşmedi" notu (bir kez)
SON_SANS_SN = 1800    # T+30 dk: geç gelen gerçekleşen için son şans
GRUP_BEKLE_SN = 15    # ilk gerçekleşenden sonra aynı dakikanın diğer verileri için bekleme
YOKLAMA_SN = 8
KAYNAK_ZAMAN_ASIMI = 6
MAKS_CALISMA_SN = 40 * 60


def _klasor():
    return os.path.dirname(os.path.abspath(__file__))


def _alt(d):
    p = os.path.join(_klasor(), d)
    os.makedirs(p, exist_ok=True)
    return p


def _log(msg):
    satir = f"[{datetime.now(TSI):%Y-%m-%d %H:%M:%S} TSİ] {msg}"
    print(satir, flush=True)
    try:
        with open(os.path.join(_alt("logs"), "anlik_veri_izle.log"), "a", encoding="utf-8") as f:
            f.write(satir + "\n")
    except Exception:
        pass


def _oku(ad):
    try:
        with open(os.path.join(_alt("state"), ad), "r", encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _yaz(ad, veri):
    p = os.path.join(_alt("state"), ad)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


# ---------------- hızlı paralel takvim ----------------
def _ff(gun):
    try:
        return parse_forexfactory_json(_http_get(FF_JSON, timeout=KAYNAK_ZAMAN_ASIMI, retries=0), gun)
    except Exception:
        return parse_forexfactory_xml(_http_get(FF_XML, timeout=KAYNAK_ZAMAN_ASIMI, retries=0), gun)


def _fxs(gun):
    bas = datetime(gun.year, gun.month, gun.day, 0, 0, tzinfo=TSI).astimezone(timezone.utc)
    son = datetime(gun.year, gun.month, gun.day, 23, 59, 59, tzinfo=TSI).astimezone(timezone.utc)
    url = FXS_URL.format(a=bas.strftime("%Y-%m-%dT%H:%M:%SZ"), b=son.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return parse_fxstreet(_http_get(url, headers={"Referer": "https://www.fxstreet.com/", "Origin": "https://www.fxstreet.com"},
                                   timeout=KAYNAK_ZAMAN_ASIMI, retries=0), gun)


def _fxe(gun):
    out, gor = [], set()
    for imp in (3, 2):
        raw = _http_get(FXE_URL.format(a=(gun - timedelta(days=1)).isoformat(), b=gun.isoformat(), i=imp),
                        timeout=KAYNAK_ZAMAN_ASIMI, retries=0)
        for ev in parse_fxempire(raw, gun):
            k = (ev["ts"], ev["para"], ev["ad"].lower())
            if k not in gor:
                gor.add(k)
                out.append(ev)
    return out


def _mfx(gun):
    return parse_myfxbook(_http_get(MFX_RSS, timeout=KAYNAK_ZAMAN_ASIMI, retries=0), gun)


KAYNAKLAR = [("ForexFactory", _ff), ("FXStreet", _fxs), ("FXEmpire", _fxe), ("Myfxbook", _mfx)]


def hizli_takvim(gun, kaynaklar=None, zaman_asimi=KAYNAK_ZAMAN_ASIMI + 2):
    """4 kaynağı paralel çeker; toplam süre en yavaş kaynakla değil, zaman aşımıyla sınırlıdır."""
    kaynaklar = kaynaklar or KAYNAKLAR
    sonuc, durum = {}, {}
    ex = ThreadPoolExecutor(max_workers=max(1, len(kaynaklar)))
    t0 = time.time()
    gelecek = {ad: ex.submit(fn, gun) for ad, fn in kaynaklar}
    wait(list(gelecek.values()), timeout=zaman_asimi)
    for ad, f in gelecek.items():
        if f.done():
            try:
                sonuc[ad] = f.result()
                durum[ad] = "ok"
            except Exception as e:
                sonuc[ad] = []
                durum[ad] = f"hata {type(e).__name__}"
        else:
            sonuc[ad] = []
            durum[ad] = "zaman aşımı"
    ex.shutdown(wait=False, cancel_futures=True)
    return {"olaylar": birlestir_olaylar(sonuc), "durum": durum, "sure": round(time.time() - t0, 2), "ham": sonuc}


def gerceklesen_kaynaklari(ham, olay):
    out = []
    for ad, evs in (ham or {}).items():
        for e in evs:
            if e.get("gerceklesen") and e.get("para") == olay.get("para") and abs(e.get("ts", 0) - olay.get("ts", 0)) <= 5400 \
                    and e["gerceklesen"] == olay.get("gerceklesen"):
                out.append(ad)
                break
    return out


# ---------------- sürpriz (görünen Beklenen metnine göre) ----------------
def _bicim_ondalik(txt):
    m = re.search(r"\d[.,](\d+)", txt or "")
    return len(m.group(1)) if m else 0


def surpriz_hesapla(olay):
    """Gerçekleşen ile görünen Beklenen metnini karşılaştırır (tolerans: gösterim hassasiyetinin yarısı)."""
    ger_txt = (olay.get("gerceklesen") or "").strip()
    if not ger_txt:
        return None
    bek_val, bek_txt = _konsensus_deger(olay)
    ger_val = _sayisal_deger(ger_txt)
    if bek_val is not None and bek_txt not in ("", "veri yok"):
        bv = _sayisal_deger(bek_txt)
        if bv is not None:
            bek_val = bv
    if ger_val is None or bek_val is None:
        return {"gerceklesen_txt": ger_txt, "beklenti_txt": bek_txt or "veri yok", "fark": None, "yon": "beklenti_yok"}
    fark = ger_val - bek_val
    ond = min(_bicim_ondalik(ger_txt), _bicim_ondalik(bek_txt)) if (_bicim_ondalik(ger_txt) or _bicim_ondalik(bek_txt)) else 0
    tol = 0.5 * 10 ** (-ond) - 1e-9 if ond else 1e-9
    if abs(fark) <= max(tol, 0):
        yon = "paralel"
    else:
        yon = "ustu" if fark > 0 else "alti"
    return {"gerceklesen_txt": ger_txt, "beklenti_txt": bek_txt, "fark": fark, "yon": yon}


# ---------------- tekrar eden satırları ayıkla ----------------
def _ayni_degerler(a, b):
    return (a.get("gerceklesen") or "") == (b.get("gerceklesen") or "") and \
        _konsensus_deger(a)[1] == _konsensus_deger(b)[1] and (a.get("onceki") or "") == (b.get("onceki") or "")


def tekrarlari_ayikla(grup):
    """Aynı verinin farklı kaynak adlarıyla iki kez listelenmesini önler (ör. Final GDP q/q = Gross Domestic Product Annualized)."""
    out = []
    for o in sorted(grup, key=lambda x: (-x["yildiz"], x["ad"])):
        kat = kategori_bul(o)
        kopya = False
        for p in out:
            if p["para"] != o["para"] or not _ayni_degerler(p, o):
                continue
            ad_o, ad_p = o["ad"].lower(), p["ad"].lower()
            if ad_o == ad_p:
                kopya = True
            elif "gdp" in ad_o and ("gdp" in ad_p or "gross domestic" in ad_p) or ("gross domestic" in ad_o and "gdp" in ad_p):
                if not any(q in ad_o + ad_p for q in ("price", "deflator")):
                    kopya = True
            elif kat == "genel" and kategori_bul(p) != "genel" and o["yildiz"] <= p["yildiz"]:
                ortak = set(re.findall(r"[a-z]{3,}", ad_o)) & set(re.findall(r"[a-z]{3,}", ad_p))
                if ortak:
                    kopya = True
        if not kopya:
            out.append(o)
    out.sort(key=lambda x: (-x["yildiz"], 0 if x.get("majormu") else 1, x["para"], x["ad"]))
    return out


# ---------------- zamanlama ----------------
def ilgili_olay_mi(o):
    return bool(o.get("yildiz") == 3 or o.get("majormu"))


def izleme_gerekli(simdi_ts, olaylar):
    """Bu tetikte izleme döngüsüne girilmeli mi?"""
    for o in olaylar:
        if not ilgili_olay_mi(o):
            continue
        T = o["ts"]
        if T - ERKEN_SN <= simdi_ts <= T + VAZGEC_SN:
            return True
        if T + VAZGEC_SN < simdi_ts <= T + SON_SANS_SN:
            return True   # geç gelen (ya da geç görülen) gerçekleşen için kısa kontrol
    return False


def bekleyenler(gun, olaylar, bildirilen):
    return [o for o in olaylar if ilgili_olay_mi(o) and _olay_anahtari(gun, o) not in bildirilen]


# ---------------- mesaj ----------------
def _ad_temiz(ad):
    return re.sub(r"^United States\s+", "", ad or "").strip()


def anlik_mesaj(grup, tepki, simdi=None):
    """Aynı dakikada açıklanan veriler için tek anlık mesaj."""
    simdi = simdi or datetime.now(TSI)
    grup = tekrarlari_ayikla(grup)
    ilk = grup[0]
    yildiz_bas = "★★★" if any(o["yildiz"] == 3 for o in grup) else "★★"
    if len(grup) == 1:
        bas = f"⚡ ANLIK VERİ — {ilk['para']} {_ad_temiz(ilk['ad'])} ({yildiz_bas}) | {ilk['saat_tsi']} TSİ"
    else:
        bas = f"⚡ ANLIK VERİ — {len(grup)} veri ({yildiz_bas}) | {ilk['saat_tsi']} TSİ"
    L = [bas]
    yorumlar = []
    for o in grup:
        s = surpriz_hesapla(o) or {"yon": "beklenti_yok", "beklenti_txt": "veri yok", "gerceklesen_txt": "veri yok", "fark": None}
        if len(grup) > 1:
            y = "★★★" if o["yildiz"] == 3 else "★★"
            L.append(f"▪ {y} {o['para']} {_ad_temiz(o['ad'])}")
        L.append(f"• Gerçekleşen: {s['gerceklesen_txt'] or 'veri yok'} | Beklenen: {s['beklenti_txt'] or 'veri yok'} | Önceki: {o.get('onceki') or 'veri yok'}")
        et = {"ustu": "🔺 Beklentinin ÜZERİNDE", "alti": "🔻 Beklentinin ALTINDA", "paralel": "➖ PARALEL (beklentiye uygun)"}.get(s["yon"])
        if et and s.get("fark") is not None and s["yon"] != "paralel":
            et += f" ({s['fark']:+.2f})"
        L.append(f"• Sürpriz: {et or 'Beklenen veri yok, karşılaştırma yapılamadı'}")
        sen = olay_senaryosu(o)
        if s["yon"] == "ustu":
            yorumlar.append((o, sen["ustu"]))
        elif s["yon"] == "alti":
            yorumlar.append((o, sen["alti"]))
        elif s["yon"] == "paralel":
            yorumlar.append((o, "Beklentiye paralel; ilk oynaklık sonrası mevcut eğilim ve tahvil getirileri belirleyici olabilir."))
    gecikme = int(simdi.timestamp() - ilk["ts"])
    if gecikme >= 0:
        L.append(f"• Yayın zamanı: {simdi:%H:%M:%S} TSİ (açıklamadan {gecikme // 60} dk {gecikme % 60} sn sonra)")
    L.append("")
    L.append("📈 Piyasa tepkisi (açıklama öncesine göre):")
    L.append("• " + _fmt_tepki("DXY", tepki.get("DXY"), basamak=2) + " | " + _fmt_tepki("US10Y", tepki.get("US10Y"), bp_mode=True))
    L.append("• " + _fmt_tepki("Ons Altın", tepki.get("XAUUSD"), basamak=1) + " | " + _fmt_tepki("Nasdaq (US100)", tepki.get("US100"), basamak=0))
    if tepki.get("_gecikmeli"):
        L.append("• Not: ücretsiz fiyat kaynağı ~10 dk gecikmeli; açıklama öncesi seviyeler gösterilir, ilk tepki sonradan netleşir.")
    if yorumlar:
        L.append("")
        L.append("🧭 Kısa açıklama (genel eğilim):")
        gorulen = set()
        for o, y in yorumlar:
            if y in gorulen or len(gorulen) >= 3:
                continue
            gorulen.add(y)
            L.append(f"• {_ad_temiz(o['ad'])}: {y}" if len(grup) > 1 else f"• {y}")
    L.append("⚠️ Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır.")
    return "\n".join(L)


def gecikme_notu(grup):
    ilk = grup[0]
    adlar = ", ".join(f"{o['para']} {_ad_temiz(o['ad'])}" for o in grup[:6])
    return (f"⏳ ANLIK VERİ — {ilk['saat_tsi']} TSİ: {adlar}\n"
            "• Veri henüz kaynaklara düşmedi (bekleniyor). Gerçekleşen yayınlanınca haber hemen iletilecek.\n"
            "⚠️ Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır.")


# ---------------- piyasa tepkisi (gecikme işaretli) ----------------
def _yahoo_son_bar_zamani(sembol="GC=F"):
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sembol)}?interval=1m&range=1d"
        d = json.loads(_http_get(url, timeout=6, retries=0))
        ts = d["chart"]["result"][0].get("timestamp") or []
        return ts[-1] if ts else None
    except Exception:
        return None


def _yahoo_barlar(sembol, aralik="1m"):
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sembol)}?interval={aralik}&range=1d"
        d = json.loads(_http_get(url, timeout=6, retries=0))
        res = d["chart"]["result"][0]
        ts = res.get("timestamp") or []
        c = (res.get("indicators", {}).get("quote", [{}])[0].get("close") or [])
        return [(t, float(x)) for t, x in zip(ts, c) if x is not None]
    except Exception:
        return []


def _tepki_hesapla(barlar, olay_ts):
    if not barlar:
        return None
    once = [x for t, x in barlar if t < olay_ts]
    if not once:
        return None
    ref, son = once[-1], barlar[-1][1]
    return {"fiyat": son, "ref": ref, "degisim_yuzde": (son - ref) / ref * 100.0 if ref else None,
            "fark": son - ref, "pencere": "veri sonrası", "_son_bar": barlar[-1][0]}


def tepki_al(olay_ts):
    """1 dk barlarla açıklama öncesi son fiyata göre tepki. ^NDX bugün güncel değilse Nasdaq 100 vadeli (NQ=F) kullanılır."""
    hedefler = {"DXY": "DX-Y.NYB", "XAUUSD": "GC=F", "US10Y": "^TNX", "US100": "^NDX"}
    ex = ThreadPoolExecutor(max_workers=5)
    fut = {ad: ex.submit(_yahoo_barlar, s) for ad, s in hedefler.items()}
    fut["NQ"] = ex.submit(_yahoo_barlar, "NQ=F")
    wait(list(fut.values()), timeout=8)
    bar = {k: (f.result() if f.done() and not f.exception() else []) for k, f in fut.items()}
    ex.shutdown(wait=False, cancel_futures=True)
    if (not bar["US100"] or bar["US100"][-1][0] < olay_ts - 3 * 3600) and bar["NQ"]:
        bar["US100"] = bar["NQ"]
    t = {ad: _tepki_hesapla(bar[ad], olay_ts) for ad in hedefler}
    son_barlar = [v["_son_bar"] for v in t.values() if v]
    t["_gecikmeli"] = bool(son_barlar and max(son_barlar) < olay_ts + 60)
    return t


# ---------------- gönderim ----------------
def _token_al():
    t = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if t:
        return t
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, "TELEGRAM_BOT_TOKEN")[0]).strip()
    except Exception:
        return ""


def _tg_gonder(metin):
    tok = _token_al()
    if not tok:
        raise RuntimeError("TELEGRAM_BOT_TOKEN bulunamadı.")
    p = {"chat_id": os.environ.get("FOREXBOT_KANAL_ID", VARSAYILAN_KANAL).strip(), "text": metin[:4000],
         "disable_web_page_preview": "true",
         "message_thread_id": os.environ.get("VERI_BEKLENTI_KONU_ID", VARSAYILAN_KONU).strip()}
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=urllib.parse.urlencode(p).encode("utf-8"))
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.loads(r.read().decode("utf-8"))
    if not d.get("ok"):
        raise RuntimeError(f"Telegram hatası: {d.get('description', 'bilinmiyor')}")
    return d["result"].get("message_id")


def _yayinla(metin, canli, etiket):
    if canli:
        mid = _tg_gonder(metin)
        _log(f"[CANLI] {etiket} gönderildi (mid={mid})")
    else:
        _log(f"[DRY-RUN] {etiket} (canlı gönderim KAPALI)\n{metin}")


# ---------------- kilit ----------------
def kilit_al():
    p = os.path.join(_alt("state"), "anlik_izle.lock")
    try:
        if os.path.exists(p) and time.time() - os.path.getmtime(p) > 45 * 60:
            os.remove(p)
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return p
    except FileExistsError:
        return None


def kilit_birak(p):
    try:
        if p and os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


# ---------------- izleme döngüsü ----------------
def izle(gun, canli, simdi_fn=time.time, uyu=time.sleep, takvim_fn=hizli_takvim, tepki_fn=tepki_al,
         bildirilen_dosya=None, not_dosya=None, log=_log):
    bildirilen_dosya = bildirilen_dosya or ("anlik_bildirilen.json" if canli else "anlik_kuru_bildirilen.json")
    not_dosya = not_dosya or ("anlik_gecikme_notu.json" if canli else "anlik_kuru_gecikme_notu.json")
    bildirilen = _oku(bildirilen_dosya)
    if canli:
        for k in _oku("surpriz_gonderilen.json"):
            bildirilen.setdefault(k, {"kaynak": "surpriz_ozet"})
    gecikmis = _oku(not_dosya)
    baslangic = simdi_fn()

    takvim = takvim_fn(gun)
    olaylar = takvim["olaylar"]
    if not izleme_gerekli(simdi_fn(), bekleyenler(gun, olaylar, bildirilen)):
        return {"durum": "pencere yok", "yayin": 0, "not": 0}
    log(f"izleme başladı; kaynak durumu {takvim.get('durum')}")

    yayin = not_sayisi = 0
    ilk_gorulen = {}   # T -> ilk gerçekleşenin görüldüğü zaman

    def yayinla_grup(T, grup, simdi):
        nonlocal yayin
        tum = list(grup)
        grup = tekrarlari_ayikla(tum)
        try:
            tepki = tepki_fn(T)
        except Exception:
            tepki = {}
        _yayinla(anlik_mesaj(grup, tepki, datetime.fromtimestamp(simdi, TSI)), canli, f"anlık veri {grup[0]['saat_tsi']}")
        for o in tum:   # ayıklanan kopyalar da bildirilmiş sayılır (sonradan ayrı yayınlanmasın)
            bildirilen[_olay_anahtari(gun, o)] = {"ts": datetime.fromtimestamp(simdi, TSI).isoformat(timespec="seconds"),
                                                "canli": canli, "kaynaklar": gerceklesen_kaynaklari(takvim.get("ham"), o)}
        _yaz(bildirilen_dosya, bildirilen)
        yayin += 1

    while True:
        simdi = simdi_fn()
        if simdi - baslangic > MAKS_CALISMA_SN:
            break
        bek = bekleyenler(gun, olaylar, bildirilen)
        aktif = [o for o in bek if o["ts"] - ONCE_SN <= simdi <= o["ts"] + SON_SANS_SN]
        yaklasan = [o for o in bek if simdi < o["ts"] - ONCE_SN <= simdi + (ERKEN_SN - ONCE_SN) + 5]

        for T in sorted(set(o["ts"] for o in aktif)):
            grup_tum = [o for o in bek if o["ts"] == T and simdi <= o["ts"] + SON_SANS_SN]
            hazir = [o for o in grup_tum if o.get("gerceklesen")]
            eksik = [o for o in grup_tum if not o.get("gerceklesen")]
            if hazir:
                ilk_gorulen.setdefault(T, simdi)
                # Aynı dakikanın diğer verileri birkaç saniye içinde gelebilir: kısa bekle, en geç T+60'ta yayınla
                if eksik and simdi < T + GEC_SN and simdi - ilk_gorulen[T] < GRUP_BEKLE_SN:
                    continue
                yayinla_grup(T, hazir, simdi)
                takvim_guncel = False
                continue
            if eksik and simdi >= T + VAZGEC_SN:
                anahtar = f"{gun.isoformat()}|{T}"
                if anahtar not in gecikmis:
                    _yayinla(gecikme_notu(eksik), canli, "gecikme notu")
                    gecikmis[anahtar] = datetime.fromtimestamp(simdi, TSI).isoformat(timespec="seconds")
                    _yaz(not_dosya, gecikmis)
                    not_sayisi += 1

        simdi = simdi_fn()
        bek = bekleyenler(gun, olaylar, bildirilen)
        devam = []
        for o in bek:
            T = o["ts"]
            if simdi < T - ONCE_SN:
                if T - ERKEN_SN <= simdi:
                    devam.append(o)
            elif simdi <= T + VAZGEC_SN:
                devam.append(o)
            elif simdi <= T + SON_SANS_SN and not o.get("gerceklesen") and simdi - baslangic < 90:
                devam.append(o)   # geç gelen gerçekleşen: bu tetikte kısa kontrol
        if not devam:
            break
        if not any(o["ts"] - ONCE_SN <= simdi for o in devam):
            # henüz T-60 değil: T-60'a kadar bekle
            hedef = min(o["ts"] for o in devam) - ONCE_SN
            uyu(max(1, min(30, hedef - simdi)))
        else:
            uyu(YOKLAMA_SN)
        takvim = takvim_fn(gun)
        olaylar = takvim["olaylar"]
    return {"durum": "bitti", "yayin": yayin, "not": not_sayisi}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Anlık veri izleyici (T-1 dk izle, açıklanınca hemen yayınla)")
    ap.add_argument("--tetik", action="store_true", help="Zamanlanmış görev modu: pencere yoksa hemen çıkar")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tarih", default="")
    ap.add_argument("--simdi-kontrol", action="store_true", help="Tek yoklama: bugün açıklanmış verileri anlık biçimde yazdır (test)")
    ap.add_argument("--kaynak-hiz", action="store_true", help="Kaynakların süre ve gerçekleşen sayılarını yazdır")
    a = ap.parse_args(argv)
    gun = date.fromisoformat(a.tarih) if a.tarih else datetime.now(TSI).date()
    canli = os.environ.get("VERI_BEKLENTI_CANLI_GONDERIM", "0").strip() == "1" and not a.dry_run

    if a.kaynak_hiz or a.simdi_kontrol:
        t = hizli_takvim(gun)
        print(f"paralel çekim: {t['sure']} sn | durum: {t['durum']}")
        for ad, evs in t["ham"].items():
            print(f"  {ad}: olay={len(evs)} gerçekleşen dolu={sum(1 for e in evs if e.get('gerceklesen'))}")
        if a.kaynak_hiz:
            return 0
        simdi = datetime.now(TSI)
        gruplar = {}
        for o in t["olaylar"]:
            if o.get("gerceklesen") and o["ts"] <= simdi.timestamp() and ilgili_olay_mi(o):
                gruplar.setdefault(o["ts"], []).append(o)
        for T, grup in sorted(gruplar.items()):
            g = tekrarlari_ayikla(grup)
            print("\n[DRY-RUN ANLIK] gerçekleşen kaynakları: " + "; ".join(
                f"{_ad_temiz(o['ad'])[:32]}: {','.join(gerceklesen_kaynaklari(t['ham'], o)) or '-'}" for o in g))
            print(anlik_mesaj(g, tepki_al(T), simdi))
        if not gruplar:
            print("Bugün açıklanmış 2★/3★ veri yok.")
        return 0

    kilit = kilit_al()
    if not kilit:
        return 0
    try:
        sonuc = izle(gun, canli)
        if sonuc["durum"] != "pencere yok":
            _log(f"izleme bitti: {sonuc}")
    except Exception as e:
        _log(f"hata: {type(e).__name__}: {e}")
        return 1
    finally:
        kilit_birak(kilit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
