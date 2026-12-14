"""Sabah 1D emir listesi PC sürümü (ana grup): hafta içi ~09:25 TSİ. Seviyeler/giriş/SL/TP/iğne tamamen kodla hesaplanır;
yapay zekâ yalnızca kısa yorum yazar. OZET_KURALI.md biçimi (ÖZET kutusu <=9 satır + iğne satırı + toplu iğne tablosu).
Veri günü (3★) ise iğne havuzları haftalık+aylık; uzak (>1,5 ATR) ise haftalık+günlük + '⚠️ Uzak seviye' notu.
Not: PC sürümünde grafik PNG/PDF ve para akışı (flow) yoktur. Kullanım: masa_sabah.py [--dry-run] [--force]"""
import sys
import masa_lib as M, masa_report as R, masa_data as D, masa_move as MV

DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"; force = "--force" in argv
    n = M.now(); sp = M.os.path.join(M.STATE_DIR, "sabah.json"); st = M.load_json(sp, {})
    day = f"{n:%Y-%m-%d}"
    if not dry and not force and (st.get("last") == day or n.weekday() >= 5 or not (9 <= n.hour < 12)):
        return 0
    grps = []
    try:
        grps = D.groups_for(n.date())
    except Exception as e:
        M.log("calendar error " + type(e).__name__, "sabah")
    data_day = bool(grps)
    res, dxy = R.collect(M.SYMS, data_day, log=lambda m: M.log(m, "sabah"))
    first_t = next((g["time"] for g in grps if g["dt"] > n), None)
    early = n.hour < 8
    head = [f"📋 GÜNLÜK ANALİZ + 1D BEKLEYEN EMİR LİSTESİ – {n.day} {['','Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık'][n.month]} {n.year} {DAYS[n.weekday()]} ({n:%H:%M} TSİ)",
            "Kapsam: XAUUSD, US100, EURUSD, BTC. Yalnızca günlük (1D); kırılım ancak günlük gövde kapanışıyla teyit edilir. Fiyatlar canlı Yahoo/Hyperliquid, seviyeler kodla hesaplanmıştır.",
            R.dxy_line(dxy)]
    if data_day:
        head.append("📅 ⭐⭐⭐ VERİ GÜNÜ: " + " | ".join(f"{g['time']} TSİ {e['title']}" for g in grps for e in g['ev']) + ". İğne ve SL'ler HAFTALIK + AYLIK havuzlara göre; uzak olanlarda ⚠️ haftalık+günlük geri dönüş.")
        if first_t:
            head.append(f"⏰ {first_t} öncesi yeni giriş yok; bekleyen emirler veriden önce kurulmamalı.")
    com = R.commentary(res, log=lambda m: M.log(m, "sabah"), dxy=dxy)
    head.append(com if com else "Yorum: yapay zekâ yorumu şu an alınamadı; yalnızca kod hesapları gösterildi.")
    parts = ["\n".join(head)]
    if grps:
        try:
            moves = {s: MV.snapshot(s) for s in M.SYMS}
        except Exception:
            moves = {}
        g0 = grps[0]
        parts[0] += "\n\n" + D.note("pre", g0, res, dxy, moves).split("\n\n", 1)[1].rsplit("\n\n", 1)[0] if moves else ""
    for s in M.SYMS:
        r = res[s]
        blk = [R.forex_block(r), "", R.ozet_box(r, first_t if data_day else None, early), R.dxy_line(dxy), f"⏰ {first_t} öncesi giriş yok" if first_t else "", R.igne_line(r) if "error" not in r else ""]
        parts.append("\n".join(x for x in blk if x is not None))
    parts.append("📍 MUHTEMEL İĞNE SEVİYELERİ (" + n.strftime("%d.%m") + (", veri günü – haftalık+aylık havuzlar" if data_day else "") + ", tahmini)\n" + "\n".join(R.igne_line(res[s]).replace("📍 İğne – ", "") for s in M.SYMS if "error" not in res[s]))
    M.save_json(M.os.path.join(M.STATE_DIR, f"levels_{day}.json"), R.levels_doc(res, day))
    ok = True
    for p in parts:
        ok = M.tg_send(p, "main", dry=dry) and ok
    if ok:  # gün sonu tutarlılık günlüğü (masa_tutarlilik.py)
        R.journal_run("sabah", "morning", "main", res, parts[0], dry=dry, data_day=data_day, dxy=dxy)
    if ok and not dry:
        st["last"] = day; M.save_json(sp, st); M.log("sent morning list", "sabah")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
