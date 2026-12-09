"""Movebot PC sürümü (ana grup -1002497758371): günlük hareket izleyici. Eşik: XAUUSD/US100/EURUSD %2, BTC %4 (önceki kapanışa göre).
Önceki kapanış: XAU/US100/EURUSD = NY 17:00 kapanışı (1s bar), BTC = Hyperliquid 1g (00:00 UTC). Yeniden tetik: ek %1 (BTC %2) uzama
veya önceki kapanışın ters tarafına dönüş (bir kez). Hafta içi 5 dk'da bir (schtasks); 00:00-08:00 TSİ sessiz; hafta sonu yalnız BTC.
Yapay zekâ yalnızca eşik aşılınca kısa yorum yazar (ücretsiz modeller). Kullanım: masa_move.py [--dry-run] [--check]"""
import sys
from datetime import datetime, timedelta, timezone
import masa_lib as M, masa_report as R, masa_ind as I
from masa_lib import fmt, pct_s

THR = {"XAUUSD": (2.0, 1.0), "US100": (2.0, 1.0), "EURUSD": (2.0, 1.0), "BTC": (4.0, 2.0)}
REV_MIN = 0.05


def _nth_sunday(y, m, n):
    d = datetime(y, m, 1, tzinfo=timezone.utc)
    d += timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1))
    return d


def ny_offset_hours(utc):
    """US DST: 2nd Sunday March 07:00Z .. 1st Sunday Nov 06:00Z -> UTC-4 else UTC-5 (no tzdata needed)."""
    s = _nth_sunday(utc.year, 3, 2).replace(hour=7); e = _nth_sunday(utc.year, 11, 1).replace(hour=6)
    return -4 if s <= utc < e else -5


def last_ny_close_utc(now_utc):
    """Most recent 17:00 America/New_York instant <= now (UTC)."""
    for back in (0, 1, 2):
        d = (now_utc - timedelta(days=back)).replace(hour=0, minute=0, second=0, microsecond=0)
        off = ny_offset_hours(d + timedelta(hours=12))
        c = d + timedelta(hours=17 - off)
        if c <= now_utc:
            return c
    return now_utc


def snapshot(sym):
    """-> dict(last, ref, pct) vs previous NY-17:00 close (BTC: previous HL daily close)."""
    if sym == "BTC":
        d, live = M.bars("BTC", "1d")
        last = live or d[-1]["c"]; ref = d[-2]["c"]
    else:
        b, live = M.bars(sym, "1h")
        cut = int(last_ny_close_utc(datetime.now(timezone.utc)).timestamp())
        before = [x for x in b if x["t"] + 3600 <= cut]
        if not before:
            raise ValueError("no ref bar")
        ref = before[-1]["c"]; last = live or b[-1]["c"]
        if datetime.now(timezone.utc).timestamp() - b[-1]["t"] > 3600 * 3 and datetime.now(timezone.utc).weekday() < 5:
            raise ValueError("stale quote")
    return {"symbol": sym, "last": float(last), "ref": float(ref), "pct": (last / ref - 1) * 100}


def evaluate(st, pct, thr, step):
    s = dict(st or {}); s.setdefault("up", None); s.setdefault("down", None); s.setdefault("last_dir", None); s["rev_done"] = list(s.get("rev_done") or [])
    d = "up" if pct > 0 else "down"; a = abs(pct); reasons = []
    ld = s["last_dir"]
    if ld and d != ld and a >= REV_MIN and ld not in s["rev_done"]:
        reasons.append("reversal"); s["rev_done"].append(ld)
    if a >= thr:
        if s[d] is None:
            reasons.append("initial")
        elif a >= s[d] + step:
            reasons.append("extend")
    if reasons:
        if a >= thr:
            s[d] = a if s[d] is None else max(s[d], a)
        s["last_dir"] = d
        return "+".join(reasons), s
    return None, s


REASON_TR = {"initial": "ilk eşik aşımı", "extend": "hareket uzadı", "reversal": "önceki kapanışın ters tarafına dönüş"}


def message(fire, dxy_pct, res, dxy):
    head = []
    for x in fire:
        s = x["symbol"]
        head.append(f"🚨 {s} günlük hareket {pct_s(x['pct'])} ({fmt(x['ref'], s)} → {fmt(x['last'], s)}; eşik %{THR[s][0]:g}; "
                    + " + ".join(REASON_TR.get(r, r) for r in x["reason"].split("+")) + ")")
    head.append(R.dxy_line(dxy))
    blocks = "\n".join(f"[{x['symbol']}]\n{R.forex_block(res[x['symbol']])}" for x in fire if x["symbol"] in res and "error" not in res[x["symbol"]])
    facts = blocks + "\n" + "\n".join(head)
    user = ("Aşağıdaki enstrümanlarda günlük hareket eşiği aşıldı. Her enstrüman için en fazla 3 cümle yaz: hareketin yapıdaki yeri "
            "(EMA/RSI/pivot/SMT verisine dayanarak), izlenen iğne bölgeleri, DXY teyidi veya çelişkisi. Sonra tek 'Kanaatimce:' paragrafı (DXY'yi bir kez an). Düz metin.\n\nVERİ:\n" + facts)
    r = M.llm(M.SYSTEM, user, facts, max_tokens=700)
    body = r[0].strip() if r else "Kanaatimce: yapay zekâ yorumu şu an alınamadı; yalnızca olgular ve seviyeler gösterildi."
    ig = "\n".join(R.igne_line(res[x["symbol"]]) for x in fire if x["symbol"] in res and "error" not in res[x["symbol"]])
    return "\n".join(head) + "\n\n" + body + ("\n\n" + ig if ig else "")


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"
    n = M.now(); weekend = n.weekday() >= 5
    syms = ("BTC",) if weekend else M.SYMS
    snap = {}
    for s in syms:
        try:
            snap[s] = snapshot(s)
        except Exception as e:
            M.log(f"{s} ERR {M.redact(type(e).__name__ + ' ' + str(e))[:80]}", "move")
    if "--check" in argv:
        for s, v in snap.items():
            print(f"{s:7s} last={fmt(v['last'], s)} ref={fmt(v['ref'], s)} {pct_s(v['pct'])} [eşik %{THR[s][0]:g}]")
        return 0
    M.log("check " + " | ".join(f"{s} {pct_s(v['pct'])}" for s, v in snap.items()), "move")
    if n.hour < 8 and not dry:
        return 0
    sp = M.os.path.join(M.STATE_DIR, "move.dry.json" if dry else "move.json"); st = M.load_json(sp, {"days": {}})
    fire = []
    for s, v in snap.items():
        key = f"{s}|{n:%Y-%m-%d}"
        reason, st["days"][key] = evaluate(st["days"].get(key), v["pct"], *THR[s])
        if reason:
            fire.append(dict(v, reason=reason))
    if fire:
        res, dxy = R.collect([x["symbol"] for x in fire], data_day=False, log=lambda m: M.log(m, "move"))
        dpct = dxy["chg"] if dxy else None
        text = message(fire, dpct, res, dxy)
        ok = M.tg_send(text, "main", dry=dry)
        if ok:  # gün sonu tutarlılık günlüğü (masa_tutarlilik.py)
            R.journal_run("move", "move", "main", res, text, dry=dry, dxy=dxy,
                          extra={x["symbol"]: {"pct": round(x["pct"], 3), "ref": x["ref"], "reason": x["reason"]} for x in fire})
        M.log(f"fire {[x['symbol'] for x in fire]} sent={ok}", "move")
        if not ok and not dry:
            return 1
    keep = sorted({k.split("|")[1] for k in st["days"]})[-5:]
    st["days"] = {k: v for k, v in st["days"].items() if k.split("|")[1] in keep}
    M.save_json(sp, st)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
