# -*- coding: utf-8 -*-
"""2★-3★ Veri Beklentileri Türkçe Telegram rapor biçimlendirici."""
from etki_motoru import olay_senaryosu, sonuc_kanaati


def _fmt_piyasa_satir(ad, bilgi, birim="", basamak=2):
    if not bilgi:
        return f"{ad}: veri yok"
    fiyat = bilgi["fiyat"]
    fiyat_s = f"{fiyat:,.{basamak}f}"
    if birim == "%":
        fiyat_s = f"%{fiyat:.2f}"
    deg = bilgi.get("degisim_yuzde")
    fark = bilgi.get("degisim_fark")
    if ad == "US10Y" and fark is not None:
        bp = fark * 100.0
        return f"{ad}: {fiyat_s} ({bp:+.0f} bp)"
    if deg is not None:
        return f"{ad}: {fiyat_s} ({deg:+.2f}%)"
    return f"{ad}: {fiyat_s}"


def rapor_olustur(hedef_gun, takvim_sonuc, piyasa, max_olay=12, ek=None):
    """Telegram mesaj(lar)ını oluşturur. 2★/3★ olay yoksa boş liste döner."""
    olaylar = takvim_sonuc.get("olaylar") or []
    durum = takvim_sonuc.get("durum") or {}
    if not olaylar:
        return []

    canli_kaynaklar = [k for k, v in durum.items() if v.get("ok")]
    hatali_kaynaklar = [k for k, v in durum.items() if not v.get("ok")]

    gun_str = hedef_gun.strftime("%d.%m.%Y")
    satirlar = [
        f"📊 2★-3★ VERİ BEKLENTİLERİ — {gun_str} (TSİ)",
        "",
        "📈 Canlı Piyasa Görünümü:",
        "• " + _fmt_piyasa_satir("DXY", piyasa.get("DXY"), basamak=2)
        + " | " + _fmt_piyasa_satir("US10Y", piyasa.get("US10Y"), birim="%"),
        "• " + _fmt_piyasa_satir("Ons Altın", piyasa.get("XAUUSD"), basamak=1)
        + " | " + _fmt_piyasa_satir("Nasdaq (US100)", piyasa.get("US100"), basamak=0),
        f"🔎 Kaynaklar ({len(canli_kaynaklar)}/{len(durum)} canlı): "
        + (", ".join(canli_kaynaklar) if canli_kaynaklar else "veri yok")
        + (f" (erişilemeyen: {', '.join(hatali_kaynaklar)})" if hatali_kaynaklar else ""),
        "",
        "🗓️ Günün 3★ ve 2★ Verileri ve Çok Kaynaklı Beklentiler:",
    ]

    secilenler = [o for o in olaylar if o["yildiz"] == 3 or o["majormu"]][:max_olay]
    if not secilenler:
        secilenler = olaylar[:max_olay]

    kisa_ad = {"ForexFactory": "FF", "FXStreet": "FXS", "FXEmpire": "FXE", "Myfxbook": "MFX"}

    for o in secilenler:
        yildiz_s = "★★★" if o["yildiz"] == 3 else "★★"
        satirlar.append(f"• {o['saat_tsi']} TSİ | {yildiz_s} | {o['para']} — {o['ad']}")
        k_parca = []
        for k_ad in ("ForexFactory", "FXStreet", "FXEmpire", "Myfxbook"):
            if k_ad in o["beklentiler"]:
                k_parca.append(f"{kisa_ad[k_ad]}: {o['beklentiler'][k_ad]}")
        satirlar.append(f"  Beklenti: {' | '.join(k_parca)} | Önceki: {o['onceki']}")
        satirlar.append(f"  Teyit: {o['uzlasi']}")
        if o["yildiz"] == 3 or o["para"] == "USD":
            sen = olay_senaryosu(o)
            satirlar.append(f"  ↳ {sen['ustu']}")
            satirlar.append(f"  ↳ {sen['alti']}")

    kalan = len(olaylar) - len(secilenler)
    if kalan > 0:
        satirlar.append(f"… ve {kalan} adet daha düşük öncelikli 2★ veri.")

    ek_sonuc = None
    if ek is not None:
        from ek_analiz import analiz as _ek_analiz
        try:
            ek_sonuc = _ek_analiz(olaylar, ek)
        except Exception:
            ek_sonuc = {"satirlar": ["• Ek kaynak analizi yapılamadı (veri yok)"], "kanaat": []}
        satirlar.append("")
        satirlar.append("🔭 FARKLI AÇI (resmi Fed modelleri ve tahmin piyasaları):")
        satirlar.extend(ek_sonuc["satirlar"])

    satirlar.append("")
    satirlar.append("🧭 SONUÇ KANAATİ (DXY / Ons Altın / US10Y / Nasdaq):")
    satirlar.extend(sonuc_kanaati(secilenler, piyasa))
    if ek_sonuc:
        satirlar.extend(ek_sonuc["kanaat"])
    satirlar.append("")
    satirlar.append("⚠️ Yatırım tavsiyesi değildir, piyasa verilerine dayalı bilgilendirme amaçlıdır.")

    metin = "\n".join(satirlar)
    if len(metin) <= 3950:
        return [metin]

    parcalar = []
    mevcut = []
    uzunluk = 0
    for s in satirlar:
        if uzunluk + len(s) + 1 > 3900 and mevcut:
            parcalar.append("\n".join(mevcut))
            mevcut = [s]
            uzunluk = len(s)
        else:
            mevcut.append(s)
            uzunluk += len(s) + 1
    if mevcut:
        parcalar.append("\n".join(mevcut))
    return parcalar
