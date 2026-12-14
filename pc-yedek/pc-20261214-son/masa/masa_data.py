"""Databot PC sürümü (ana grup): 3★ ABD/Euro verisi notları. Takvim: ForexFactory haftalık JSON (ücretsiz).
Aşamalar (her açıklama saati T için bir kez): pre = T-75..T-15 dk (Beklenti notu: konsensüs/önceki, piyasa, 'Kanaatimce:', senaryo A/B),
t15 = T-15..T dk, post = T+3..T+60 dk, reaction = T..T+4 saat içinde >=%1 (BTC %2) hareket (veri öncesi anlık görüntüye göre; ek %1/%2 uzamada tekrar).
schtasks 5 dk'da bir çalıştırır; hafta içi. Yapay zekâ yalnızca kısa yorum yazar. Kullanım: masa_data.py [--dry-run] [--plan]"""
import sys
from datetime import timedelta
import masa_lib as M, masa_report as R, masa_move as MV
from masa_lib import fmt, pct_s

REACT = {"XAUUSD": 1.0, "US100": 1.0, "EURUSD": 1.0, "BTC": 2.0}


def groups_for(day):
    g = {}
    for e in M.ff_events():
        if e["dt"].date() == day:
            g.setdefault(e["dt"].strftime("%H:%M"), {"dt": e["dt"], "ev": []})["ev"].append(e)
    return [dict(time=k, **v) for k, v in sorted(g.items())]


def rows_txt(grp):
    return "\n".join(f"- {grp['time']} TSİ {e['cur']} {e['title']} | beklenti (konsensüs): {e['forecast']} | önceki: {e['previous']}" for e in grp["ev"])


def note(kind, grp, res, dxy, moves):
    t = grp["time"]; rows = rows_txt(grp)
    blocks = "\n".join(f"[{s}]\n{R.forex_block(r)}" for s, r in res.items() if "error" not in r)
    mv = "\n".join(f"{s} {pct_s(v['pct'])} (son {fmt(v['last'], s)}, ref {fmt(v['ref'], s)})" for s, v in moves.items())
    facts = blocks + "\n" + rows + "\n" + mv + "\n" + R.dxy_line(dxy)
    if kind == "pre":
        title = f"📅 BEKLENTİ NOTU – {t} TSİ (⭐⭐⭐)"
        ask = ("3★ veri öncesi beklenti notu yaz. Sırayla 'Konsensüs/önceki:' (yalnızca AÇIKLAMA'daki değerler; 'kaynakta yok' ise aynen yaz), "
               "'Piyasa ne fiyatlıyor:' (yalnızca verilen fiyat hareketi/DXY'ye dayanarak; bu bir piyasa yorumudur de), 'Kanaatimce:' (verinin beklentinin üstünde mi altında mı gelme ihtimali; konsensüs yoksa söyle), "
               "'Senaryo A:' ve 'Senaryo B:' (XAUUSD, US100, EURUSD, BTC için VERİ'deki iğne bölgelerinden hangisi test edilebilir).")
        tail = "⏰ Açıklamadan önce yeni giriş yok; teyit 30 dk gövde kapanışıyla."
    elif kind == "t15":
        title = f"📅 {t} TSİ veri – 15 dk kaldı"
        ask = "En fazla 5 cümle: fiyatın iğne bölgelerine göre konumu, DXY teyidi veya çelişkisi, açıklama sonrası neyin teyit sayılacağı. Sonra 'Kanaatimce:' (2 cümle, DXY'yi bir kez an)."
        tail = "⏰ Açıklama öncesi yeni giriş yok; 30 dk gövde kapanışı beklenir."
    elif kind == "post":
        title = f"📅 {t} TSİ veri – açıklama saati geçti"
        ask = ("Gerçekleşen rakamı bilmediğini açıkça belirt (ayrı kaynak gerekir). Fiyatın veri öncesine göre konumunu ve 30 dk gövde kapanışıyla teyit sayılacak seviyeleri en fazla 4 cümle yaz. Sonra 'Kanaatimce:' (2 cümle).")
        tail = "Teyit: 30 dk gövde kapanışı; günlük kapanış nihai teyittir."
    else:
        title = f"📅 {t} sonrası tepki"
        ask = "Veri sonrası eşiği aşan tepkiyi en fazla 4 cümleyle yorumla (yapıdaki yeri, iğne bölgeleri, DXY teyidi veya çelişkisi). Sonra 'Kanaatimce:' (2 cümle, DXY'yi bir kez an)."
        tail = "Teyit: 30 dk gövde kapanışı."
    r = M.llm(M.SYSTEM, f"{ask}\n\nAÇIKLAMA:\n{rows}\n\nFİYAT HAREKETİ:\n{mv}\n\nVERİ:\n{facts}", facts, max_tokens=900)
    body = r[0].strip() if r else "Kanaatimce: yapay zekâ yorumu şu an alınamadı; yalnızca olgular verildi."
    lines = [title, "", R.dxy_line(dxy), rows if kind == "pre" else "Fiyat: " + " | ".join(f"{s} {pct_s(v['pct'])}" for s, v in moves.items()), "", body, "", tail]
    if kind in ("pre", "t15"):
        lines += [""] + [R.igne_line(r) for r in res.values() if "error" not in r]
    return "\n".join(lines)


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"
    n = M.now()
    if n.weekday() >= 5:
        return 0
    grps = groups_for(n.date())
    if "--plan" in argv:
        for g in grps:
            T = g["dt"]
            print(g["time"], [e["title"] for e in g["ev"]], "pre", (T - timedelta(minutes=75)).strftime("%H:%M"), "t15", (T - timedelta(minutes=15)).strftime("%H:%M"), "post", (T + timedelta(minutes=3)).strftime("%H:%M"))
        return 0
    if not grps:
        return 0
    sp = M.os.path.join(M.STATE_DIR, "data.dry.json" if dry else "data.json"); st = M.load_json(sp, {})
    cache = {}

    def ctx():
        if "res" not in cache:
            cache["res"], cache["dxy"] = R.collect(M.SYMS, True, log=lambda m: M.log(m, "data"))
            cache["moves"] = {}
            for s in M.SYMS:
                try:
                    cache["moves"][s] = MV.snapshot(s)
                except Exception:
                    pass
        return cache["res"], cache["dxy"], cache["moves"]
    for g in grps:
        T = g["dt"]; key = f"{n:%Y-%m-%d}_{g['time']}"; rs = st.setdefault(key, {"done": [], "snap": None, "react": {}})
        due = []
        if T - timedelta(minutes=75) <= n < T - timedelta(minutes=15): due.append("pre")
        if T - timedelta(minutes=15) <= n < T: due.append("t15")
        if T + timedelta(minutes=3) <= n < T + timedelta(minutes=60): due.append("post")
        for kind in due:
            if kind in rs["done"]:
                continue
            res, dxy, moves = ctx()
            txt = note(kind, g, res, dxy, moves)
            ok = M.tg_send(txt, "main", dry=dry)
            if ok:
                R.journal_run("data", "data:" + kind, "main", res, txt, dry=dry, data_day=True, dxy=dxy,
                              extra={s: {"event": g["time"], "pct": round(v["pct"], 3)} for s, v in moves.items()})
                rs["done"].append(kind)
            M.log(f"{key} {kind} sent={ok}", "data")
        if rs["snap"] is None and T - timedelta(minutes=6) <= n < T + timedelta(minutes=5):
            _, _, moves = ctx(); rs["snap"] = {s: v["last"] for s, v in moves.items()}
        if rs["snap"] and T <= n <= T + timedelta(hours=4):
            _, _, moves = ctx(); fire = {}
            for s, v in moves.items():
                ref = rs["snap"].get(s)
                if not ref:
                    continue
                pct = (v["last"] - ref) / ref * 100
                stt = rs["react"].setdefault(s, {"up": None, "down": None}); d = "up" if pct > 0 else "down"; a = abs(pct)
                if a >= REACT[s] and (stt[d] is None or a >= stt[d] + REACT[s]):
                    stt[d] = a; fire[s] = dict(v, pct=pct, ref=ref)
            if fire:
                res, dxy, _ = ctx()
                txt = note("reaction", g, {s: res[s] for s in fire if s in res}, dxy, fire)
                ok = M.tg_send(txt, "main", dry=dry)
                if ok:
                    R.journal_run("data", "data:reaction", "main", {s: res[s] for s in fire if s in res}, txt, dry=dry, data_day=True, dxy=dxy,
                                  extra={s: {"event": g["time"], "pct": round(v["pct"], 3)} for s, v in fire.items()})
                M.log(f"{key} reaction {list(fire)} sent={ok}", "data")
    cutoff = f"{(n - timedelta(days=3)):%Y-%m-%d}"
    M.save_json(sp, {k: v for k, v in st.items() if k[:10] >= cutoff})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
