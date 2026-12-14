# -*- coding: utf-8 -*-
"""Ek döngü (27.11.2026; schtasks 'Masa Ek Takvim COT Yogunlasma', 5 dk'da bir, gizli VBS). Ücretsiz, Grok kotası 0, emir YOK.
Tek hedef: ForexBot grubu (-1004294339593, TELEGRAM_BOT_TOKEN, masa_lib 'levels'). Heartbeat: state\\heartbeat_ek_dongu.txt (her çalışmada).
1) Takvim uyarısı: yüksek etkili ABD verisinden 60 ve 15 dk önce (aynı saatteki veriler tek mesaj; günde en fazla 8; tekrar yok).
   Kaynak: masa botlarıyla ORTAK FF önbelleği (state\\ff_takvim_ortak.json) - FF'ye ikinci kez gidilmez.
2) COT haftalık: Cumartesi 09:00 TSİ'den itibaren (Pazartesi 23:59'a kadar, saatte en fazla 1 CFTC sorgusu). Eski tarih koruması:
   CFTC rapor tarihi son gönderilenle aynıysa ya da 10 günden eskiyse GÖNDERMEZ.
3) Yoğunlaşma özet grafiği (tüm takip listesi, PNG + kısa başlık): hafta içi 09:05 TSİ günlük; Pazar 20:00 TSİ haftalık. Günde 1.
Kullanım: ek_dongu.py [--dry-run] [--zorla takvim|cot|ozet] [--kurulum-testi]"""
import json, os, sys, time
from datetime import datetime, timedelta
import masa_lib as M, akis_lib as A
import takvim_lib as T
import cot_lib as C
import ek_ortak as O
import yogunlasma_lib as Y

LOG = "ek_dongu"


def log(m):
    M.log(M.redact(m), LOG)


def st_yol(ad, dry):
    return os.path.join(M.STATE_DIR, f"ek_{ad}{'.dry' if dry else ''}.json")


def takvim(dry, simdi, zorla=False):
    ol, kaynak, hata = T.ortak_olaylar()
    yol = st_yol("takvim", dry); st = M.load_json(yol, {})
    if zorla:          # test: ilk olayı 60 dk penceresine çek (kaydetmez)
        if not ol:
            return f"takvim: olay yok ({kaynak} {hata})"
        e = dict(ol[0]); e["zaman"] = (simdi + timedelta(minutes=58)).isoformat()
        msj, _ = T.uyari_mesajlari([e], {}, simdi=simdi)
        for m in msj:
            M.tg_send(m, "levels", dry=True)
        return f"takvim zorla: {len(msj)} örnek mesaj (yalnız ekrana)"
    msj, st = T.uyari_mesajlari(ol, st, simdi=simdi, pencereler=(60, 15), tolerans_dk=7, gunluk_sinir=8)
    gonderilen = 0
    for m in msj:
        if M.tg_send(m, "levels", dry=dry):
            gonderilen += 1
    M.save_json(yol, st)
    if msj:
        log(f"takvim uyarısı {gonderilen}/{len(msj)} gönderildi")
    return f"takvim {len(ol)} olay ({kaynak}{'; ' + hata if hata else ''}), bugün {st.get('sayac', 0)} uyarı"


def cot(dry, simdi, zorla=False):
    pencere = (simdi.weekday() == 5 and simdi.hour >= 9) or simdi.weekday() in (6, 0)
    yol = st_yol("cot", dry); st = M.load_json(yol, {})
    if not (pencere or zorla):
        return "cot pencere dışı"
    hafta = (simdi - timedelta(days=(simdi.weekday() - 5) % 7)).strftime("%Y-%m-%d")   # bu döngünün cumartesisi
    if st.get("hafta") == hafta and st.get("bitti") and not zorla:
        return f"cot bu hafta tamam ({st.get('son_tarih')})"
    if time.time() - st.get("son_sorgu", 0) < 3600 and not zorla:
        return "cot: son sorgudan 60 dk geçmedi"
    st["son_sorgu"] = time.time(); st["hafta"] = hafta; M.save_json(yol, st)
    sonuc = C.analiz(C.veri_cek())
    C.kaydet(sonuc, os.path.join(M.STATE_DIR, "cot_son.json"))      # SS analizinin COT satırı da bunu okur
    tarih = max((x.get("tarih", "") for x in sonuc.values()), default="")
    yas = (simdi.date() - datetime.strptime(tarih, "%Y-%m-%d").date()).days if tarih else 99
    if tarih == st.get("son_tarih") and not zorla:
        log(f"COT: CFTC tarihi değişmedi ({tarih}); gönderilmedi")
        return f"cot: yeni rapor yok ({tarih})"
    if yas > 10 and not zorla:
        log(f"COT: rapor {yas} gün eski ({tarih}); gönderilmedi")
        return f"cot: rapor eski ({tarih}, {yas} gün)"
    metin = C.haftalik_rapor(sonuc)
    ok = M.tg_send(metin, "levels", dry=dry or zorla)
    if ok and not zorla:
        st.update(son_tarih=tarih, bitti=True, gonderim=simdi.isoformat(timespec="seconds")); M.save_json(yol, st)
        log(f"COT haftalık gönderildi ({tarih})")
    return f"cot gönderildi={bool(ok)} ({tarih})"


def olcek_notu(sonuclar):
    n = []
    for r in sonuclar:
        if r.get("sym") in Y.VADELI and r.get("kaynak") == "fxssi_oanda":
            n.append(f"{r['sym']} {'vadeli ölçeğe çevrildi' if r.get('olcek') in Y.VADELI.values() else 'SPOT ölçeğinde (çevrilemedi)'}")
    return ("; ".join(n) + ". ") if n else ""


def ozet_uret(simdi, baslik_ek):
    syms, extra = O.takip_listesi()
    sonuclar, satir = [], []
    for s in syms:
        try:
            r, last = O.yogun(s, extra=extra)
            r["_last"] = last
        except Exception as e:
            r = {"sym": s, "kaynak": "yok", "durum": "hata", "bantlar": {"long": [], "short": []}, "havuz": [], "uyari": [type(e).__name__]}; last = None
        sonuclar.append(r)
        en = []
        for yon in ("long", "short"):
            bb = r["bantlar"].get(yon) or []
            if bb and last:
                en.append(f"{yon.upper()} {Y._f(bb[0]['lo'], last)}–{Y._f(bb[0]['hi'], last)}")
        etk = {"fxssi_oanda": "OANDA", "kripto_oi_tahmin": "tahmin", "coinglass": "Coinglass"}.get(r["kaynak"], "havuz")
        if not en and r["havuz"] and last:
            en = [f"{h['yon'].upper()} iğne {Y._f(h['lo'], last)}–{Y._f(h['hi'], last)}" for h in r["havuz"]]
        satir.append(f"{s} ({etk}): " + (" · ".join(en) if en else "veri yok"))
    yol = os.path.join(O.YDIR, f"ozet_{simdi:%Y%m%d}.png")
    os.makedirs(O.YDIR, exist_ok=True)
    # grafik fonksiyonu son fiyatı r['price'] yerine canlı fiyatla çizsin
    for r in sonuclar:
        if r.get("_last"):
            r["price"] = r["_last"]
    Y.ozet_grafik(sonuclar, yol)
    bas = (f"🎯 Long/Short yoğunlaşma {baslik_ek} – {simdi:%d.%m.%Y %H:%M} TSİ\n" + "\n".join(satir) +
           "\nKırmızı=long, yeşil=short, gri=masa iğne bölgesi. OANDA ~24 sa gecikmeli. " + olcek_notu(sonuclar) + "BTC/ETH TAHMİN (Coinglass yoksa). Emir yok.")
    return yol, bas


def ozet(dry, simdi, zorla=False):
    gun = simdi.weekday()
    if zorla:
        tur = "günlük"
    elif gun <= 4 and (9, 5) <= (simdi.hour, simdi.minute) < (12, 0):
        tur = "günlük"
    elif gun == 6 and (20, 0) <= (simdi.hour, simdi.minute) < (23, 0):
        tur = "haftalık"
    else:
        return "özet pencere dışı"
    yol = st_yol("ozet", dry); st = M.load_json(yol, {})
    if st.get("gun") == f"{simdi:%Y-%m-%d}" and st.get("bitti") and not zorla:
        return "özet bugün gönderildi"
    if time.time() - st.get("son_deneme", 0) < 1500 and not zorla:
        return "özet: son denemeden 25 dk geçmedi"
    st.update(son_deneme=time.time(), gun=f"{simdi:%Y-%m-%d}"); M.save_json(yol, st)
    png, bas = ozet_uret(simdi, tur)
    ok = O.foto_gonder(png, bas, dry=dry or zorla)
    if ok and not zorla:
        st["bitti"] = True; M.save_json(yol, st); log(f"yoğunlaşma özeti ({tur}) gönderildi")
    return f"özet {tur} gönderildi={bool(ok)}"


def kurulum_testi(dry, simdi):
    png, bas = ozet_uret(simdi, "(kurulum testi)")
    bas = ("✅ Kurulum testi – ForexBot ek botları: takvim uyarısı (60/15 dk), Cumartesi COT raporu, günlük yoğunlaşma grafiği, "
           "SS analizinde senaryo/COT/olay riski satırları.\n" + bas.split("\n", 1)[1])
    return O.foto_gonder(png, bas, dry=dry)


def main(argv):
    dry = "--dry-run" in argv or os.environ.get("MASA_DRYRUN") == "1"
    simdi = M.now()
    zorla = argv[argv.index("--zorla") + 1] if "--zorla" in argv else ""
    if "--kurulum-testi" in argv:
        ok = kurulum_testi(dry, simdi); print("kurulum testi:", ok); return 0 if ok else 1
    notlar, hata = [], []
    for ad, fn in (("takvim", takvim), ("cot", cot), ("ozet", ozet)):
        if zorla and zorla != ad:
            continue
        try:
            notlar.append(fn(dry, simdi, zorla == ad))
        except Exception as e:
            hata.append(ad); notlar.append(f"{ad} HATA {type(e).__name__}"); log(f"{ad} hatası: {type(e).__name__} {str(e)[:150]}")
    if not dry and not zorla:
        A.heartbeat("ek_dongu", not hata, "; ".join(notlar))
    print(" | ".join(notlar))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
