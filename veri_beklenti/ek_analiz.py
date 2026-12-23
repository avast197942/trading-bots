# -*- coding: utf-8 -*-
"""Günün ABD 2★/3★ verilerini ek kaynaklarla (Cleveland Fed, GDPNow, Kalshi, Polymarket) eşleştirir,
konsensüsten ayrışmaları bulur ve Türkçe "Farklı Açı" bloğu ile Sonuç Kanaati ek satırlarını üretir.
Rakam uydurulmaz: kaynak yoksa satır "veri yok" olur ya da atlanır."""
import re
import statistics

AY_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def _ay(yil_ay):
    try:
        y, m = yil_ay.split("-")
        return f"{AY_TR[int(m) - 1]} {y}"
    except Exception:
        return yil_ay or ""


def _sayi(s):
    if not s:
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(s))
    return float(m.group(0).replace(",", ".")) if m else None


AY_EN = {"january": "Ocak", "february": "Şubat", "march": "Mart", "april": "Nisan", "may": "Mayıs", "june": "Haziran",
         "july": "Temmuz", "august": "Ağustos", "september": "Eylül", "october": "Ekim", "november": "Kasım", "december": "Aralık"}


def _tarih_tr(s):
    m = re.match(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", str(s or ""))
    if not m:
        return s or ""
    return f"{int(m.group(2))} {AY_EN.get(m.group(1).lower(), m.group(1))} {m.group(3)}"


def _yuzde(v, basamak=2):
    return f"%{v:.{basamak}f}".replace(".", ",")


def _bin(v):
    return f"{v / 1000:+.0f} bin"


def olay_turu(o):
    """USD olayı -> (anahtar, birim) ya da None."""
    if o.get("para") != "USD":
        return None
    ad = str(o.get("ad") or "").lower()
    yoy = bool(re.search(r"yoy|y/y|annual", ad))
    cekirdek = "core" in ad
    ceyrek = bool(re.search(r"qoq|q/q|quarter", ad))
    if ceyrek and re.search(r"pce|cpi|price", ad) and not re.search(r"\bgdp\b|gross domestic product", ad):
        return None
    if re.search(r"pce|personal consumption expenditures", ad) and re.search(r"price|pce", ad) and not re.search(r"spending|income", ad):
        if "price" in ad or "inflation" in ad:
            return (f"{'core_' if cekirdek else ''}pce_{'yoy' if yoy else 'mom'}", "%")
    if re.search(r"\bcpi\b|consumer price", ad):
        return (f"{'core_' if cekirdek else ''}cpi_{'yoy' if yoy else 'mom'}", "%")
    if re.search(r"non.?farm|payroll", ad) and "adp" not in ad:
        return ("nfp", "bin")
    if "unemployment rate" in ad:
        return ("issizlik", "%")
    if re.search(r"\bgdp\b|gross domestic product", ad) and not re.search(r"price|deflator|sales", ad) and (yoy is False) and re.search(r"qoq|q/q|quarter", ad):
        return ("gdp", "%")
    if re.search(r"fomc|federal funds rate|fed interest rate|interest rate decision", ad):
        return ("fed", "")
    return None


ADLAR = {
    "core_pce_mom": "Çekirdek PCE (aylık)", "core_pce_yoy": "Çekirdek PCE (yıllık)",
    "pce_mom": "PCE (aylık)", "pce_yoy": "PCE (yıllık)",
    "core_cpi_mom": "Çekirdek TÜFE (aylık)", "core_cpi_yoy": "Çekirdek TÜFE (yıllık)",
    "cpi_mom": "TÜFE (aylık)", "cpi_yoy": "TÜFE (yıllık)",
    "nfp": "Tarım dışı istihdam", "issizlik": "İşsizlik oranı", "gdp": "GSYH (çeyreklik)", "fed": "Fed faiz kararı",
}
ENFLASYON = {k for k in ADLAR if re.match(r"(core_)?(pce|cpi)_", k)}


def _konsensus(o):
    vals = [_sayi(v) for v in (o.get("beklentiler") or {}).values()]
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def _fmt(v, birim):
    if v is None:
        return "veri yok"
    return _bin(v) if birim == "bin" else _yuzde(v)


def _esik(birim, kons):
    if birim == "bin":
        return 25_000.0 if abs(kons or 0) < 1000 else 25.0
    return 0.05


def analiz(olaylar, ek):
    """-> {'satirlar': [...], 'kanaat': [...], 'ayrismalar': [...]}"""
    veri = (ek or {}).get("veri") or {}
    durum = (ek or {}).get("durum") or {}
    clev = veri.get("Cleveland Fed") or {}
    gdp = veri.get("Atlanta Fed GDPNow")
    kal = veri.get("Kalshi") or {}
    poly = veri.get("Polymarket") or {}

    satirlar, kanaat, ayrismalar = [], [], []
    gorulen = set()
    bugun_gdp_olay = None

    for o in olaylar:
        t = olay_turu(o)
        if not t or t[0] in gorulen:
            continue
        anahtar, birim = t
        gorulen.add(anahtar)
        if anahtar == "fed":
            continue
        kons = _konsensus(o)
        parca, karsilastir = [], []
        if anahtar in clev:
            c = clev[anahtar]
            parca.append(f"Cleveland Fed modeli {_fmt(c['deger'], birim)} ({_ay(c['donem'])})")
            karsilastir.append(("Cleveland Fed", c["deger"]))
        if anahtar == "gdp":
            bugun_gdp_olay = o
            continue   # Takvimdeki GSYH önceki çeyreğe ait olabilir; GDPNow/Kalshi ile doğrudan kıyas yapılmaz
        if anahtar in kal:
            k = kal[anahtar]
            v = k["medyan"] if birim != "bin" or abs(kons or 0) >= 1000 else k["medyan"] / 1000.0
            parca.append(f"Kalshi piyasa medyanı {_fmt(v, birim)}")
            karsilastir.append(("Kalshi", v))
        if anahtar in poly:
            p = poly[anahtar]
            tip = {"alt": " ve altı", "ust": " ve üstü", "tam": ""}[p["en_olasi_tip"]]
            parca.append(f"Polymarket en olası {_yuzde(p['en_olasi'], 1)}{tip} (%{p['en_olasi_p'] * 100:.0f} olasılık)")
            if p.get("medyan") is not None:
                karsilastir.append(("Polymarket", p["medyan"]))
        if not parca:
            continue
        bas = f"• {ADLAR.get(anahtar, anahtar)}: Konsensüs {_fmt(kons, birim)} | " + " | ".join(parca)
        notlar = []
        if kons is not None:
            for ad, v in karsilastir:
                fark = v - kons
                if abs(fark) >= _esik(birim, kons) - 1e-9:
                    yon = "üstünde" if fark > 0 else "altında"
                    notlar.append(f"{ad} konsensüsün {yon}")
                    ayrismalar.append({"anahtar": anahtar, "kaynak": ad, "yon": yon, "deger": v, "kons": kons})
        if notlar:
            bas += " → ⚠️ AYRIŞMA: " + ", ".join(notlar)
        elif kons is not None and karsilastir:
            bas += " → konsensüsle uyumlu"
        satirlar.append(bas)

    # Fed faiz fiyatlaması (her zaman kısa bilgi)
    fed_parca = []
    for ad, src in (("Kalshi", kal.get("fed")), ("Polymarket", poly.get("fed"))):
        if src:
            ne = src.get("tarih") or f"{src.get('ay', '')} {src.get('yil', '')}".strip()
            fed_parca.append(f"{ad}: artırım %{src['artirim'] * 100:.0f} / sabit %{src['sabit'] * 100:.0f} / indirim %{src['indirim'] * 100:.0f} ({ne} toplantısı)")
    if fed_parca:
        satirlar.append("• Fed faiz beklentisi (tahmin piyasaları) — " + " | ".join(fed_parca))

    # GDPNow arka plan bilgisi (bugün GSYH verisi yoksa da)
    if gdp:
        satirlar.append(f"• Atlanta Fed GDPNow ({gdp['donem']}): {_yuzde(gdp['deger'], 1)} yıllıklandırılmış (güncelleme {_tarih_tr(gdp['guncelleme'])}); Kalshi Q4 GSYH medyanı "
                        + (_yuzde(kal['gdp']['medyan']) if 'gdp' in kal else "veri yok"))
        if bugun_gdp_olay is not None:
            satirlar[-1] += " (bugünkü takvim GSYH verisi önceki çeyreğe ait olabilir; doğrudan kıyas yapılmaz)"

    eksik = [ad for ad, d in durum.items() if not d.get("ok")]
    if eksik:
        satirlar.append("• Erişilemeyen ek kaynak: " + ", ".join(eksik) + " (veri yok)")
    if not satirlar:
        satirlar.append("• Ek kaynak verisi yok")

    # Sonuç kanaatine ayrışma satırları
    for a in ayrismalar[:3]:
        ad = ADLAR.get(a["anahtar"], a["anahtar"])
        birim = "bin" if a["anahtar"] == "nfp" else "%"
        if a["anahtar"] in ENFLASYON:
            if a["yon"] == "üstünde":
                etki = "bu, verinin konsensüsün üzerinde gelme riskine işaret edebilir. Bu durumda US10Y ve DXY'de yükseliş, Ons Altın ve Nasdaq'ta düşüş ihtimali güçlenebilir"
            else:
                etki = "bu, verinin konsensüsün altında gelme ihtimaline işaret edebilir; bu durumda US10Y ve DXY'de düşüş, Ons Altın ve Nasdaq'ta yükseliş ihtimali güçlenebilir"
        elif a["anahtar"] == "issizlik":
            etki = ("zayıf istihdam sinyali nedeniyle DXY'de düşüş, Ons Altın'da yükseliş ihtimali artabilir" if a["yon"] == "üstünde"
                    else "güçlü istihdam sinyali nedeniyle DXY'de yükseliş, Ons Altın'da düşüş ihtimali artabilir")
        elif a["anahtar"] in ("nfp", "gdp"):
            etki = ("güçlü büyüme/istihdam beklentisi DXY ve US10Y'yi destekleyebilir, Ons Altın'da baskı ihtimali artabilir" if a["yon"] == "üstünde"
                    else "zayıf büyüme/istihdam beklentisi DXY ve US10Y'de düşüş, Ons Altın'da yükseliş ihtimali artırabilir")
        else:
            etki = "piyasa tepkisi veri anındaki beklenti farkına göre şekillenebilir"
        kanaat.append(f"• Farklı açı: {a['kaynak']}, {ad} için {_fmt(a['deger'], birim)} öngörüyor (konsensüs {_fmt(a['kons'], birim)}); {etki}.")

    kf, pf = kal.get("fed"), poly.get("fed")
    if kf or pf:
        art = [x["artirim"] for x in (kf, pf) if x]
        ind = [x["indirim"] for x in (kf, pf) if x]
        if art and max(art) >= 0.6:
            kanaat.append(f"• Farklı açı: Tahmin piyasaları bir sonraki Fed toplantısında faiz artırımı olasılığını yaklaşık %{max(art) * 100:.0f} fiyatlıyor; "
                          "şahin beklenti DXY ve US10Y için destekleyici, Ons Altın ve Nasdaq için baskı unsuru olabilir. Enflasyon beklenti üstü gelirse bu fiyatlamayı güçlendirebilir.")
        elif ind and max(ind) >= 0.6:
            kanaat.append(f"• Farklı açı: Tahmin piyasaları bir sonraki Fed toplantısında faiz indirimi olasılığını yaklaşık %{max(ind) * 100:.0f} fiyatlıyor; "
                          "bu zemin DXY için baskı, Ons Altın ve Nasdaq için destek olabilir.")
    return {"satirlar": satirlar, "kanaat": kanaat, "ayrismalar": ayrismalar}
