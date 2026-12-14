"""Sabah plani ve pazar aksami haftalik ozet (KA-20 / D). Yayin kapisi: ayar yayin_sabah_plan / yayin_haftalik (karne-only donemde kapali -> yalniz kayit).
--sabah   : hafta ici 09:20 civari, FoReX Bizim Isimiz icin gunluk plan: rejim, akis sirasi, bugunku 3* veri ve MB kararlari + iki senaryo plani.
--haftalik: pazar 21:00, haftanin akis karnesi (sanal defter), budama durumu, gelecek haftanin MB kararlari.
Cikti: state\\akis_rapor_<tur>.txt"""
import os, sys
from datetime import timedelta
import akis_lib as A, masa_lib as M, masa_defter as D


def sabah():
    n = M.now()
    sg = A.oku("akis_sinyal.json"); fz = A.oku("faiz.json"); bag = A.oku("akis_baglam.json")
    s = sg.get("sinyal", {})
    L = [f"☀️ SABAH PLANI | {n:%d.%m.%Y} | Para akışı + faiz", f"Rejim: {sg.get('rejim', 'veri yok')}"]
    sira = sorted(((k, v.get("akis_seans", 0)) for k, v in s.items() if "akis_seans" in v), key=lambda x: -x[1])
    if sira:
        L.append("Akış sırası: " + " > ".join(f"{k}({v:+.1f})".replace(".", ",") for k, v in sira))
    for k, v in s.items():
        if v.get("guven"):
            yon = "AL" if v["teknik_yon"] > 0 else "SAT"
            p = v.get("plan") or {}
            L.append(f"• {k}: {yon} {v['guven']}" + (" ⚠️ akışa aykırı" if v.get("aykiri") else "")
                     + (f" | bölge {A.fmt(p['bolge'][0], k)}–{A.fmt(p['bolge'][1], k)} SL {A.fmt(p.get('sl'), k)} TP1 {A.fmt(p.get('tp1'), k)}" if p.get("bolge") else ""))
        elif v.get("teknik_yon") == 0:
            L.append(f"• {k}: BEKLE")
        ig = A.igne_satiri(k, v.get("igne"), v.get("akis_seans", 0), v.get("teknik_yon", 0))
        if ig and v.get("teknik_yon") is not None:
            L.append("   " + ig)
    g = fz.get("getiri") or {}
    L.append(f"Faiz: ABD 2Y %{A.fmt(g.get('US2Y'), 'X10')} 10Y %{A.fmt(g.get('US10Y'), 'X10')} 2s10s {A.fmt(fz.get('egri_2s10s_bp'), 'BP')} bp"
             + (f" | reel 10Y %{A.fmt(fz['reel10']['son'], 'XAGUSD')}" if fz.get("reel10") else "")
             + (f" | Fed tonu {(fz.get('fed_ton_ozet') or {}).get('yorum')}" if (fz.get("fed_ton_ozet") or {}).get("yorum") else ""))
    lk = (fz.get("likidite") or {}).get("net")
    if lk:
        L.append(f"Likidite (Fed bilanço − TGA − RRP): {M.num_tr(lk['son_milyar'], 0)} mlr USD, haftalık {lk['degisim_milyar']:+.0f} mlr → {lk['yorum']}".replace(".0 ", " "))
    v3 = fz.get("veri_3yildiz_bugun") or []
    if v3:
        L.append("📅 Bugün 3★: " + "; ".join(f"{e['zaman']} {e['cur']} {e['baslik']} (bkl {e['beklenti']}, önc {e['onceki']})" for e in v3[:6]))
        L.append(f"Kural: veriden {A.ayar()['veri_once_dk']} dk önce / {A.ayar()['veri_sonra_dk']} dk sonra yeni sinyal yok.")
    for sc in fz.get("senaryolar") or []:
        L += [f"🏦 {sc['mb']} kararı {sc['zaman'][11:16]} TSİ (beklenti {sc['beklenti']})", f"  Senaryo A: {sc['A']}", f"  Senaryo B: {sc['B']}", f"  {sc['kural']}"]
    eg = bag.get("egilim") or {}
    if eg:
        L.append("Haftalık bağlam: " + "; ".join(f"{k} {'+' if v['yon'] > 0 else '−' if v['yon'] < 0 else '0'}" for k, v in eg.items()))
    L.append("Bilgi amaçlıdır, yatırım tavsiyesi değildir.")
    return "\n".join(L)


def haftalik():
    n = M.now(); d1 = n.date(); d0 = d1 - timedelta(days=6)
    st = A.oku("akis_defter.json", {"days": {}})
    tr = [t for k, v in st.get("days", {}).items() if f"{d0}" <= k <= f"{d1}" for t in v.get("trades", [])]
    sm = D.summarize(tr)
    L = [f"📊 HAFTALIK PARA AKIŞI KARNESİ | {d0:%d.%m} – {d1:%d.%m.%Y}",
         f"Sanal defter: {sm['signals']} sinyal, {sm['closed']} kapanan, isabet " + (f"%{sm['win_rate']:.0f}" if sm["win_rate"] is not None else "—")
         + f", toplam {D.rfmt(sm['total_r'], True)}, en büyük düşüş {sm['max_dd_r']:.2f}R".replace(".", ",")]
    per = {}
    for t in D.closed(tr):
        per.setdefault(t["sym"], []).append(t)
    for s, v in sorted(per.items()):
        x = D.summarize(v); L.append(f"• {s}: {x['closed']} işlem, {D.rfmt(x['total_r'])}")
    ko = A.oku("akis_karne_ozet.json")
    for k, v in (ko.get("son30_guven") or {}).items():
        L.append(f"Son 30 gün {k}: {v['closed']} işlem, {D.rfmt(v['total_r'])}" + (f", isabet %{v['win_rate']:.0f}" if v.get("win_rate") is not None else ""))
    bd = A.oku("akis_budama.json").get("budanan") or {}
    L.append("Budanan (yalnız izlenen): " + (", ".join(f"{k} ({v})" for k, v in bd.items()) if bd else "yok"))
    fz = A.oku("faiz.json")
    mb = [k for k in fz.get("mb_takvim") or [] if not k["gecti"]]
    if mb:
        L.append("Gelecek MB kararları: " + "; ".join(f"{k['mb']} {k['zaman'][:16].replace('T', ' ')}" for k in mb))
    a = A.ayar()
    L += [f"Mod: {'KARNE-ONLY (Telegram yayını kapalı)' if not a['yayin_15dk'] else 'yayında'}", "Bilgi amaçlıdır, yatırım tavsiyesi değildir."]
    return "\n".join(L)


def main(argv):
    if "--haftalik" in argv:
        txt, which, key, ad = haftalik(), "main", "yayin_haftalik", "haftalik"
    else:
        if M.now().weekday() >= 5 and "--zorla" not in argv:
            return 0
        txt, which, key, ad = sabah(), "main", "yayin_sabah_plan", "sabah"
    st = A.oku("akis_rapor_durum.json")
    anahtar = f"{ad}_{M.now():%Y-%m-%d}"
    with open(os.path.join(A.STATE, f"akis_rapor_{ad}.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    if st.get(anahtar) and "--zorla" not in argv:
        A.heartbeat("akis_rapor", True, f"{ad} bugün zaten üretildi"); return 0
    r = A.gonder(txt, which, key)
    st[anahtar] = str(r); A.yaz("akis_rapor_durum.json", {k: v for k, v in st.items() if k[-10:] >= f"{(M.now() - timedelta(days=10)):%Y-%m-%d}"})
    A.heartbeat("akis_rapor", True, f"{ad}: {r}")
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_rapor", lambda: main(sys.argv[1:])))
