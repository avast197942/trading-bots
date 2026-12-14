# -*- coding: utf-8 -*-
"""Ekonomik takvim - yuksek etkili ABD verileri, anahtarsiz.
Birincil: api.fxmacrodata.com/v1/calendar/usd (anahtarsiz USD satirlari; 27.11.2026 testinde HTTP 500).
Yedek:    nfs.faireconomy.media/ff_calendar_thisweek.json (ForexFactory haftalik JSON, anahtarsiz).
FF feed'i sik cekilmemeli: onbellek en az 3 saat. Tum zamanlar TSI (UTC+3)."""
import json, os, re, time, urllib.request
from datetime import datetime, timedelta, timezone

TSI = timezone(timedelta(hours=3))
FXM = "https://api.fxmacrodata.com/v1/calendar/usd"
FF = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
ONBELLEK_SN = 3 * 3600
ANAHTAR = re.compile(r"non-?farm|nfp|cpi|pce|fomc|federal funds|fed chair|powell|gdp|unemployment|"
                     r"retail sales|ism|jolts|payroll|ppi|interest rate", re.I)


def _oku(url, opener=None, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 kaya-takvim/1.0"})
    op = opener or urllib.request.build_opener()
    with op.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _fxm(opener=None):
    d = _oku(FXM, opener)
    out = []
    for e in d.get("data", []):
        ts = e.get("announcement_datetime")
        if not isinstance(ts, int):
            continue
        if ts > 1e12:
            ts //= 1000
        tier = e.get("market_tier")
        ad = e.get("release") or e.get("indicator") or e.get("name") or "?"
        if tier == 1 or ANAHTAR.search(str(ad)):
            out.append({"zaman": datetime.fromtimestamp(ts, TSI).isoformat(), "baslik": str(ad),
                        "etki": "High", "beklenti": "", "onceki": "", "kaynak": "fxmacrodata"})
    return out


def _ff(opener=None):
    out = []
    for e in _oku(FF, opener):
        if e.get("country") != "USD":
            continue
        if e.get("impact") != "High":
            continue
        try:
            z = datetime.fromisoformat(e["date"]).astimezone(TSI)
        except (KeyError, ValueError):
            continue
        out.append({"zaman": z.isoformat(), "baslik": e.get("title", "?"), "etki": "High",
                    "beklenti": e.get("forecast", ""), "onceki": e.get("previous", ""), "kaynak": "forexfactory"})
    return out


def olaylari_getir(onbellek_yol, opener=None, zorla=False):
    """Onbellekli. Doner: (olaylar, kaynak, hata_metni)"""
    try:
        with open(onbellek_yol, encoding="utf-8") as f:
            c = json.load(f)
        if not zorla and time.time() - c.get("t", 0) < ONBELLEK_SN and c.get("olaylar") is not None:
            return c["olaylar"], c.get("kaynak", "onbellek"), ""
    except (OSError, ValueError):
        c = None
    hatalar = []
    for ad, fn in (("fxmacrodata", _fxm), ("forexfactory", _ff)):
        try:
            ol = fn(opener)
            if ad == "fxmacrodata" and not ol:
                hatalar.append("fxmacrodata: bos")
                continue
            tmp = onbellek_yol + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"t": time.time(), "kaynak": ad, "olaylar": ol}, f, ensure_ascii=False)
            os.replace(tmp, onbellek_yol)
            return ol, ad, "; ".join(hatalar)
        except Exception as ex:  # ag/ayrisma hatasi -> siradaki kaynak
            hatalar.append("%s: %s" % (ad, type(ex).__name__))
    if c and c.get("olaylar") is not None:  # eski onbellek
        return c["olaylar"], "eski-onbellek", "; ".join(hatalar)
    return [], "yok", "; ".join(hatalar)


def _z(e):
    return datetime.fromisoformat(e["zaman"])


def yaklasan(olaylar, simdi=None, saat=6):
    simdi = simdi or datetime.now(TSI)
    return sorted([e for e in olaylar if timedelta(0) <= _z(e) - simdi <= timedelta(hours=saat)], key=_z)


def olay_riski_notu(olaylar, simdi=None, saat=4, gecmis_dk=30):
    """SS analizine eklenecek tek satir; olay yoksa bos."""
    simdi = simdi or datetime.now(TSI)
    yakin = [e for e in olaylar if -timedelta(minutes=gecmis_dk) <= _z(e) - simdi <= timedelta(hours=saat)]
    if not yakin:
        return ""
    parca = []
    for e in sorted(yakin, key=_z)[:3]:
        dk = int((_z(e) - simdi).total_seconds() // 60)
        ne = ("%d dk sonra" % dk) if dk >= 0 else ("%d dk önce açıklandı" % -dk)
        parca.append("%s %s TSİ (%s)" % (e["baslik"], _z(e).strftime("%d.%m %H:%M"), ne))
    return "\u26a0\ufe0f Olay riski (ABD, yüksek etki): " + "; ".join(parca) + " - volatilite/iğne riski artar, yeni girişte dikkat."


def uyari_mesajlari(olaylar, durum, simdi=None, pencereler=(60, 15), tolerans_dk=7, gunluk_sinir=8):
    """Gonderilecek mesajlari ve guncel durum sozlugunu dondurur.
    durum: {'gonderilen': [anahtar...], 'gun': 'YYYY-MM-DD', 'sayac': n}"""
    simdi = simdi or datetime.now(TSI)
    gun = simdi.strftime("%Y-%m-%d")
    if durum.get("gun") != gun:
        durum = {"gun": gun, "sayac": 0, "gonderilen": [k for k in durum.get("gonderilen", []) if k[:10] >= (simdi - timedelta(days=3)).strftime("%Y-%m-%d")]}
    gonderilen = set(durum.get("gonderilen", []))
    mesajlar = []
    for p in pencereler:
        # ayni dakikadaki olaylari tek mesajda topla
        grup = {}
        for e in olaylar:
            kalan = (_z(e) - simdi).total_seconds() / 60
            if p - tolerans_dk < kalan <= p:
                grup.setdefault(e["zaman"], []).append(e)
        for zaman, es in sorted(grup.items()):
            anahtar = "%s|%d" % (zaman[:16], p)
            if anahtar in gonderilen or durum["sayac"] >= gunluk_sinir:
                continue
            z = datetime.fromisoformat(zaman)
            sat = ["\u23f0 %d dk sonra yüksek etkili ABD verisi (%s TSİ):" % (p, z.strftime("%d.%m %H:%M"))]
            for e in es:
                ek = []
                if e.get("beklenti"): ek.append("beklenti " + e["beklenti"])
                if e.get("onceki"): ek.append("önceki " + e["onceki"])
                sat.append("\u2022 " + e["baslik"] + (" (" + ", ".join(ek) + ")" if ek else ""))
            sat.append("USD paritelerinde, altında, endekslerde ve kriptoda sert hareket/iğne riski. Yeni girişte dikkat.")
            mesajlar.append("\n".join(sat))
            gonderilen.add(anahtar); durum["sayac"] += 1
    durum["gonderilen"] = sorted(gonderilen)
    return mesajlar, durum


def ortak_olaylar():
    """Masa botlariyla ORTAK FF onbellegi (masa_lib.ff_raw -> state\\ff_takvim_ortak.json, saatte en fazla 1 indirme).
    FF'ye ikinci kez gidilmez. Doner: (olaylar, kaynak, hata) - yalniz USD + High."""
    try:
        import akis_lib as A
        out = []
        for e in A.takvim():
            if e.get("cur") == "USD" and e.get("impact") == "High":
                out.append({"zaman": e["dt"].astimezone(TSI).isoformat(), "baslik": e["title"], "etki": "High",
                            "beklenti": e.get("forecast", ""), "onceki": e.get("previous", ""), "kaynak": "FF ortak önbellek",
                            "mb": e.get("mb")})
        return out, "FF ortak önbellek", ""
    except Exception as ex:
        return [], "yok", type(ex).__name__
