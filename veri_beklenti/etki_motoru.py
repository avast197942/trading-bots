# -*- coding: utf-8 -*-
"""Ekonomik veri yön / etki motoru (DXY, Ons Altın/XAUUSD, US10Y, Nasdaq/US100).

Tamamen kural tabanlı, ücretsiz ve deterministik; yatırım tavsiyesi içermez,
senaryo bazlı bilgilendirme üretir.
"""
import re

TERS_USD_KALIP = re.compile(
    r"unemployment|jobless|initial claims|continuing claims|layoff",
    re.I,
)

ENFLASYON_KALIP = re.compile(
    r"\bcpi\b|\bpce\b|\bppi\b|inflation|price index|average hourly earnings|wage|interest rate|rate decision|fomc",
    re.I,
)

BUYUME_KALIP = re.compile(
    r"\bgdp\b|non.?farm|payroll|retail sales|durable goods|pmi|ism|personal spending|personal income|"
    r"industrial production|consumer confidence|michigan|housing|home sales|building permits|trade balance|adp",
    re.I,
)

KONUSMA_KALIP = re.compile(
    r"speaks|speech|testif|press conference|minutes|statement|gov\b|chair\b|president\b",
    re.I,
)


def kategori_bul(olay):
    ad = olay.get("ad", "")
    if KONUSMA_KALIP.search(ad):
        return "konusma"
    if TERS_USD_KALIP.search(ad):
        return "ters_istihdam"
    if ENFLASYON_KALIP.search(ad):
        return "enflasyon"
    if BUYUME_KALIP.search(ad):
        return "buyume"
    return "genel"


def olay_senaryosu(olay):
    """Tek bir 2★/3★ veri için DXY, Ons Altın, US10Y ve Nasdaq olası etki senaryosu üretir."""
    para = olay.get("para", "")
    kat = kategori_bul(olay)

    if para == "USD":
        if kat == "enflasyon":
            return {
                "kategori": "Enflasyon / Faiz",
                "ustu": "Beklenti üstü → DXY ve US10Y'de yükseliş, Ons Altın ve Nasdaq'ta (yüksek getiri baskısıyla) düşüş ihtimali artabilir.",
                "alti": "Beklenti altı → DXY ve US10Y'de gerileme, Ons Altın ve Nasdaq'ta yükseliş ihtimali artabilir.",
                "agirlik": 3 if olay.get("yildiz") == 3 else 2,
            }
        if kat == "ters_istihdam":
            return {
                "kategori": "İstihdam (Ters Yönlü)",
                "ustu": "Beklenti üstü (zayıf istihdam) → DXY ve US10Y'de düşüş, Ons Altın'da yükseliş ihtimali artabilir; Nasdaq'ta faiz indirimi umudu ile büyüme kaygısı arasında dalgalanma görülebilir.",
                "alti": "Beklenti altı (güçlü istihdam) → DXY ve US10Y'de yükseliş, Ons Altın'da düşüş ihtimali artabilir; Nasdaq'ta tahvil getirisi baskısı öne çıkabilir.",
                "agirlik": 3 if olay.get("yildiz") == 3 else 2,
            }
        if kat == "buyume":
            return {
                "kategori": "Büyüme / Aktivite",
                "ustu": "Beklenti üstü → DXY ve US10Y'de yükseliş, Ons Altın'da düşüş ihtimali artabilir; Nasdaq'ta güçlü büyüme destekleyici olsa da artan tahvil getirileri baskı yaratabilir.",
                "alti": "Beklenti altı → DXY ve US10Y'de düşüş, Ons Altın'da yükseliş ihtimali artabilir; Nasdaq'ta büyüme kaygısı kısa vadede baskı kurabilir.",
                "agirlik": 3 if olay.get("yildiz") == 3 else 2,
            }
        if kat == "konusma":
            return {
                "kategori": "Merkez Bankası Konuşma",
                "ustu": "Şahin (sıkılaşmacı) ton → DXY ve US10Y'de yükseliş, Ons Altın ve Nasdaq'ta düşüş ihtimali artabilir.",
                "alti": "Güvercin (gevşemeci) ton → DXY ve US10Y'de düşüş, Ons Altın ve Nasdaq'ta yükseliş ihtimali artabilir.",
                "agirlik": 2,
            }
        return {
            "kategori": "ABD Makro",
            "ustu": "Beklenti üstü → DXY'de yükseliş, Ons Altın'da baskı ihtimali artabilir; Nasdaq etkisi tahvil getirisi tepkisine bağlı kalabilir.",
            "alti": "Beklenti altı → DXY'de gerileme, Ons Altın'da yükseliş ihtimali artabilir.",
            "agirlik": 1,
        }

    if para in ("EUR", "JPY", "GBP", "CAD", "CHF"):
        if kat == "konusma":
            return {
                "kategori": f"{para} Merkez Bankası",
                "ustu": f"Şahin {para} tonu → {para} güçlenirken DXY'de gerileme ihtimali artabilir; bu durum Ons Altın'a sınırlı destek verebilir, Nasdaq etkisi sınırlı/nötr kalabilir.",
                "alti": f"Güvercin {para} tonu → {para} zayıflarken DXY'de yükseliş ihtimali artabilir; Ons Altın'da sınırlı baskı oluşabilir.",
                "agirlik": 2 if olay.get("yildiz") == 3 else 1,
            }
        return {
            "kategori": f"{para} Makro (DXY Sepeti)",
            "ustu": f"Beklenti üstü → {para} güçlenip DXY'de düşüş ihtimali artabilir; Ons Altın'a dolaylı destek gelebilir, Nasdaq etkisi genelde sınırlı kalır.",
            "alti": f"Beklenti altı → {para} zayıflayıp DXY'de yükseliş ihtimali artabilir; Ons Altın'da dolaylı baskı oluşabilir.",
            "agirlik": 2 if olay.get("yildiz") == 3 else 1,
        }

    return {
        "kategori": f"{para or 'Küresel'} Makro",
        "ustu": "Küresel risk iştahı üzerinden dolaylı etki; DXY, Ons Altın ve Nasdaq'ta ana belirleyici ABD verileri olmaya devam eder.",
        "alti": "Küresel risk iştahı üzerinden dolaylı etki; doğrudan USD verileri kadar keskin fiyatlama beklenmez.",
        "agirlik": 1,
    }


def sonuc_kanaati(olaylar, piyasa):
    """Günün tüm 2★/3★ verilerini ve canlı piyasayı birleştirerek genel sonuç kanaati üretir."""
    usd_3 = [o for o in olaylar if o["para"] == "USD" and o["yildiz"] == 3]
    usd_2 = [o for o in olaylar if o["para"] == "USD" and o["yildiz"] == 2]
    enflasyon_var = any(kategori_bul(o) == "enflasyon" for o in usd_3 + usd_2)
    buyume_var = any(kategori_bul(o) == "buyume" for o in usd_3 + usd_2)
    ters_istihdam_var = any(kategori_bul(o) == "ters_istihdam" for o in usd_3 + usd_2)

    odak_list = [f"{o['para']} {o['ad']} ({o['saat_tsi']} TSİ)" for o in (usd_3 or olaylar[:3])[:3]]
    odak_str = ", ".join(odak_list) if odak_list else "Öne çıkan majör veri yok"

    satirlar = []
    satirlar.append(f"• Günün ana odak verileri: {odak_str}.")

    if enflasyon_var:
        satirlar.append(
            "• Enflasyon verileri (PCE/CPI/PPI) beklenti ÜZERİNDE gelirse: Fed'in faiz indirim alanı daralacağından "
            "US10Y ve DXY'de yükselme ihtimali fazlalaşır; buna paralel Ons Altın'da (XAUUSD) ve özellikle yüksek faize duyarlı "
            "Nasdaq'ta (US100) düşme ihtimali yükselebilir."
        )
        satirlar.append(
            "• Enflasyon verileri beklenti ALTINDA gelirse: US10Y ve DXY'de düşme ihtimali yükselir; "
            "Ons Altın ve Nasdaq'ta toparlanma/yükselme ihtimali fazlalaşabilir."
        )
    elif buyume_var:
        satirlar.append(
            "• ABD büyüme/talep verileri beklenti ÜZERİNDE gelirse: DXY ve US10Y'de yükselme ihtimali artabilir, "
            "Ons Altın'da düşme ihtimali öne çıkabilir; Nasdaq'ta güçlü büyüme destekleyici olsa da tahvil getirisi yükselirse baskı görülebilir."
        )
        satirlar.append(
            "• ABD büyüme/talep verileri beklenti ALTINDA gelirse: DXY ve US10Y'de gerileme, Ons Altın'da yükselme ihtimali artabilir; "
            "Nasdaq'ta ise zayıf büyüme kaygısı kısa vadeli dalgalanma yaratabilir."
        )
    elif ters_istihdam_var:
        satirlar.append(
            "• İşsizlik/başvuru verileri beklenti ÜZERİNDE (zayıf istihdam) gelirse: DXY ve US10Y'de düşme, "
            "Ons Altın'da yükselme ihtimali artabilir; Nasdaq'ta faiz indirimi beklentisi destek verebilir."
        )
        satirlar.append(
            "• Beklenti ALTINDA (güçlü istihdam) gelirse: DXY ve US10Y'de yükselme, Ons Altın ve Nasdaq'ta baskı ihtimali artabilir."
        )
    else:
        satirlar.append(
            "• Bugün doğrudan yüksek etkili ABD verisi sınırlı; DXY sepetindeki diğer majör veriler (EUR/JPY/GBP/CAD) "
            "beklenti üstü gelirse DXY'de hafif gerileme ve Ons Altın'da destek ihtimali artabilir, Nasdaq etkisi sınırlı kalabilir."
        )

    us10y = piyasa.get("US10Y")
    dxy = piyasa.get("DXY")
    xau = piyasa.get("XAUUSD")
    us100 = piyasa.get("US100")
    arka = []
    if us10y:
        arka.append(f"US10Y %{us10y['fiyat']:.2f}")
    if dxy:
        arka.append(f"DXY {dxy['fiyat']:.2f}")
    if xau:
        arka.append(f"Ons {xau['fiyat']:.1f}")
    if us100:
        arka.append(f"Nasdaq {us100['fiyat']:.0f}")
    if arka:
        satirlar.append(f"• Mevcut canlı zemin ({' | '.join(arka)}): Veri anında ilk tepki genellikle US10Y ve DXY üzerinden Ons Altın ile Nasdaq'a yansır.")

    return satirlar
