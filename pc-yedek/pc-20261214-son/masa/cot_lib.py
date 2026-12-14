# -*- coding: utf-8 -*-
"""COT (CFTC Commitments of Traders) - ucretsiz kamu verisi, anahtarsiz.
Kaynak: publicreporting.cftc.gov Socrata, Legacy Futures-Only (6dca-aqww).
Non-commercial (buyuk spekulator) net pozisyon, 156 haftalik COT Endeksi (%),
26 haftalik endeks, haftalik degisim, asiri yigilma (contrarian) uyarisi.
Sifirdan yazildi; standart kutuphane disinda bagimlilik yok."""
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
TSI = timezone(timedelta(hours=3))
# kod -> (kisa ad, aciklama)
PIYASALAR = {
    "099741": ("EUR", "Euro FX (CME)"),
    "097741": ("JPY", "Japon Yeni (CME)"),
    "096742": ("GBP", "Ingiliz Sterlini (CME)"),
    "232741": ("AUD", "Avustralya Dolari (CME)"),
    "090741": ("CAD", "Kanada Dolari (CME)"),
    "092741": ("CHF", "Isvicre Frangi (CME)"),
    "112741": ("NZD", "Yeni Zelanda Dolari (CME)"),
    "095741": ("MXN", "Meksika Pesosu (CME)"),
    "098662": ("DXY", "Dolar Endeksi (ICE)"),
    "088691": ("XAU", "Altin (COMEX)"),
    "084691": ("XAG", "Gumus (COMEX)"),
    "133741": ("BTC", "Bitcoin (CME)"),
    "146021": ("ETH", "Ether (CME)"),
    "209742": ("NQ", "Nasdaq-100 Mini (CME)"),
}
ESIK_UST, ESIK_ALT = 90.0, 10.0


def _get(params, timeout=60, opener=None):
    url = URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "kaya-cot/1.0"})
    op = opener or urllib.request.build_opener()
    with op.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def veri_cek(hafta=160, opener=None):
    bas = (datetime.utcnow() - timedelta(weeks=hafta + 2)).strftime("%Y-%m-%dT00:00:00.000")
    kodlar = ",".join("'%s'" % k for k in PIYASALAR)
    rows = _get({
        "$select": "cftc_contract_market_code,report_date_as_yyyy_mm_dd,"
                   "noncomm_positions_long_all,noncomm_positions_short_all,open_interest_all",
        "$where": "cftc_contract_market_code in(%s) AND report_date_as_yyyy_mm_dd>'%s'" % (kodlar, bas),
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": "50000",
    }, opener=opener)
    seri = {k: [] for k in PIYASALAR}
    for r in rows:
        k = r.get("cftc_contract_market_code", "").strip()
        if k not in seri:
            continue
        try:
            l = int(float(r["noncomm_positions_long_all"])); s = int(float(r["noncomm_positions_short_all"]))
            oi = int(float(r.get("open_interest_all") or 0))
        except (KeyError, ValueError, TypeError):
            continue
        seri[k].append({"tarih": r["report_date_as_yyyy_mm_dd"][:10], "long": l, "short": s, "net": l - s, "oi": oi})
    # ayni tarih tekrarini temizle
    for k in seri:
        d = {}
        for x in seri[k]:
            d[x["tarih"]] = x
        seri[k] = [d[t] for t in sorted(d)]
    return seri


def _endeks(netler):
    lo, hi = min(netler), max(netler)
    if hi == lo:
        return 50.0
    return round((netler[-1] - lo) / (hi - lo) * 100.0, 1)


def analiz(seri):
    sonuc = {}
    for k, s in seri.items():
        ad, acik = PIYASALAR[k]
        if len(s) < 52:
            sonuc[ad] = {"ad": ad, "aciklama": acik, "durum": "YETERSIZ_VERI", "hafta": len(s)}
            continue
        n156 = [x["net"] for x in s[-156:]]
        n26 = [x["net"] for x in s[-26:]]
        son = s[-1]; onceki = s[-2]
        e3 = _endeks(n156); e26 = _endeks(n26)
        durum = "ASIRI_LONG" if e3 >= ESIK_UST else ("ASIRI_SHORT" if e3 <= ESIK_ALT else "NOTR")
        sonuc[ad] = {
            "ad": ad, "aciklama": acik, "tarih": son["tarih"], "net": son["net"],
            "degisim": son["net"] - onceki["net"], "long": son["long"], "short": son["short"],
            "oi": son["oi"], "endeks_3y": e3, "endeks_26h": e26, "hafta": len(n156), "durum": durum,
        }
    return sonuc


DURUM_TR = {"ASIRI_LONG": "AŞIRI LONG yığılma", "ASIRI_SHORT": "AŞIRI SHORT yığılma", "NOTR": "nötr"}


def satir(x):
    if x.get("durum") == "YETERSIZ_VERI":
        return "%s: yetersiz veri (%s hafta)" % (x["ad"], x["hafta"])
    isaret = "+" if x["degisim"] >= 0 else ""
    uyari = " \u26a0\ufe0f" if x["durum"] != "NOTR" else ""
    return "%s: net %s (%s%s) | COT Endeksi 3Y %%%s, 26H %%%s | %s%s" % (
        x["ad"], f'{x["net"]:,}'.replace(",", "."), isaret, f'{x["degisim"]:,}'.replace(",", "."),
        x["endeks_3y"], x["endeks_26h"], DURUM_TR[x["durum"]], uyari)


def haftalik_rapor(sonuc):
    tarih = max((x.get("tarih", "") for x in sonuc.values()), default="?")
    sat = ["\U0001F4CA COT Haftalık Raporu (CFTC, pozisyon tarihi %s, salı)" % tarih,
           "Büyük spekülatör (non-commercial) net pozisyon (parantez: haftalık değişim); COT Endeksi = son 3 yıl içindeki yeri (%0 en short, %100 en long).", ""]
    for ad in ["EUR", "JPY", "GBP", "AUD", "CAD", "CHF", "NZD", "MXN", "DXY", "XAU", "XAG", "NQ", "BTC", "ETH"]:
        if ad in sonuc:
            sat.append(satir(sonuc[ad]))
    asiri = [x for x in sonuc.values() if x.get("durum") in ("ASIRI_LONG", "ASIRI_SHORT")]
    sat.append("")
    if asiri:
        sat.append("\u26a0\ufe0f Aşırı yığılma (ters yönlü dikkat): " + ", ".join(
            "%s %s" % (x["ad"], "LONG" if x["durum"] == "ASIRI_LONG" else "SHORT") for x in asiri))
        sat.append("Not: Yığılma tek başına işlem sinyali değildir; habere tepkisizlik ve fiyat dönüşü teyidi gerekir.")
    else:
        sat.append("Aşırı yığılma yok (tüm endeksler %10-%90 arası).")
    sat.append("Kaynak: CFTC publicreporting.cftc.gov (Legacy Futures-Only). Emir yok.")
    return "\n".join(sat)


# --- SS analizi icin: sembol -> ilgili COT bacaklari ---
_SEMBOL_ES = {"XAU": "XAU", "GOLD": "XAU", "ALTIN": "XAU", "XAG": "XAG", "SILVER": "XAG", "GUMUS": "XAG",
              "BTC": "BTC", "BITCOIN": "BTC", "ETH": "ETH", "ETHER": "ETH", "DXY": "DXY", "USDX": "DXY", "DX": "DXY",
              "US100": "NQ", "NAS100": "NQ", "NASDAQ": "NQ", "NDX": "NQ", "NQ": "NQ", "USTEC": "NQ"}


def sembol_bacaklari(sembol):
    s = "".join(ch for ch in (sembol or "").upper() if ch.isalnum())
    for k, v in _SEMBOL_ES.items():
        if s.startswith(k):
            return [v]
    ads = ["EUR", "JPY", "GBP", "AUD", "CAD", "CHF", "NZD", "MXN", "USD"]
    out = []
    if len(s) >= 6 and s[:3] in ads and s[3:6] in ads:
        out = [x for x in (s[:3], s[3:6]) if x != "USD"]
        if "USD" in (s[:3], s[3:6]):
            out.append("DXY")
    return out


def ss_cot_satiri(sembol, sonuc):
    bac = [b for b in sembol_bacaklari(sembol) if b in sonuc]
    if not bac:
        return ""
    return "COT durumu: " + " ; ".join(satir(sonuc[b]) for b in bac)


def kaydet(sonuc, yol):
    tmp = yol + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"guncelleme": datetime.now(TSI).isoformat(timespec="seconds"), "piyasalar": sonuc}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, yol)


def yukle(yol):
    try:
        with open(yol, encoding="utf-8") as f:
            return json.load(f).get("piyasalar", {})
    except (OSError, ValueError):
        return {}
