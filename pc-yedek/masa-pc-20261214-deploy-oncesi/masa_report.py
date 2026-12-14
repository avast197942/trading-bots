"""Message builders (Turkish, short). Numbers from masa_ind (code); LLM only writes the short commentary."""
import masa_lib as M, masa_ind as I
from masa_lib import fmt, num_tr, pct_s

SMT_PAIRS = {"XAUUSD": [("DXY", "DXY", True)], "EURUSD": [("DXY", "DXY", True)],
             "US100": [("ES", "ES", False), ("YM", "YM", False)], "BTC": [("ETH", "ETH", False)]}
ST = {"short": "SAT", "long": "AL"}


def collect(symbols=M.SYMS, data_day=False, log=M.log):
    """-> {sym: analysis dict}, dxy info. Network errors are recorded per symbol (never invented)."""
    cache, out = {}, {}

    def get(s):
        if s not in cache:
            try:
                cache[s] = M.bars(s)
            except Exception as e:
                log(f"data error {s}: {M.redact(type(e).__name__)}"); cache[s] = (None, None)
        return cache[s]

    for sym in symbols:
        d, live = get(sym)
        if not d:
            out[sym] = {"symbol": sym, "error": "veri alınamadı"}; continue
        pairs = []
        for nm, key, inv in SMT_PAIRS.get(sym, []):
            bb, _ = get(key)
            if bb:
                pairs.append((nm, bb, inv))
        try:
            out[sym] = I.analyze(sym, d, data_day, live, pairs)
        except Exception as e:
            log(f"analyze error {sym}: {type(e).__name__} {e}"); out[sym] = {"symbol": sym, "error": "hesaplanamadı"}
    dd, dl, src = None, None, None
    try:
        dd, dl, src = M.dxy_bars(log=log)
    except Exception as e:
        log(f"data error DXY: {M.redact(type(e).__name__)}")
    dxy = I.dxy_from_bars(dd, dl) if dd else None
    if dxy:
        dxy["src"] = src
    for sym, r in out.items():
        if "error" in r:
            continue
        r["dxy"] = dxy
        ham, why = I.decision(r)
        kar, why2, rel, over = I.apply_dxy(ham, why, sym, dxy)
        r["karar_ham"] = ham
        r["karar"] = kar
        r["karar_neden"] = why2
        r["dxy_rel"] = rel
        r["dxy_overrode"] = over
    return out, dxy


def _dxy_lv(pair, dec=2):
    name, val = pair if pair else (None, None)
    if name is None or val is None:
        return "veri yok"
    return f"{num_tr(val, dec)} ({name})"


def dxy_tag(r):
    return {"teyit": "DXY teyit ediyor", "celisiyor": "DXY çelişiyor"}.get((r or {}).get("dxy_rel"), "")


def karar_of(r):
    """Final karar (DXY filter already applied in collect). Fallback if analysis was built without collect."""
    if r.get("karar") is not None:
        return r["karar"], r.get("karar_neden") or ""
    ham, why = I.decision(r)
    kar, why2, rel, over = I.apply_dxy(ham, why, r.get("symbol"), r.get("dxy"))
    r["karar_ham"], r["karar"], r["karar_neden"], r["dxy_rel"], r["dxy_overrode"] = ham, kar, why2, rel, over
    return kar, why2


def dxy_line(dxy):
    """One-line DXY context for every trade-call message. Numbers from code only."""
    if not dxy:
        return "DXY: veri yok"
    e50 = num_tr(dxy["ema50"], 2) if dxy.get("ema50") is not None else "veri yok"
    e200 = num_tr(dxy["ema200"], 2) if dxy.get("ema200") is not None else "veri yok"
    rsi = num_tr(dxy["rsi"], 1) if dxy.get("rsi") is not None else "veri yok"
    pv = dxy["pivot"]
    src = dxy.get("src")
    tail = f" ({src})" if src and src != "Yahoo DX-Y.NYB" else ""
    return (f"DXY: {num_tr(dxy['px'], 2)} ({pct_s(dxy['chg'])}), {dxy['state']}; "
            f"EMA20 {num_tr(dxy['ema20'], 2)} / EMA50 {e50} / EMA200 {e200}, RSI {rsi}; "
            f"P {num_tr(pv['P'], 2)}, en yakın alt {_dxy_lv(dxy.get('near_s'))} / üst {_dxy_lv(dxy.get('near_r'))}"
            + tail)


def _dedupe(items, tol):
    out = []
    for v, k in items:
        if not out or abs(v - out[-1][0]) > tol:
            out.append((v, k))
    return out


def _near(levels, last, sym, n=2):
    tol = abs(last) * 0.0002
    up = _dedupe(sorted([(v, k) for k, v in levels.items() if v > last]), tol)[:n]
    dn = _dedupe(sorted([(v, k) for k, v in levels.items() if v < last], reverse=True), tol)[:n]
    return " · ".join(fmt(v, sym) for v, _ in dn) or "veri yok", " · ".join(fmt(v, sym) for v, _ in up) or "veri yok"


def levels_daily_weekly(r, sym):
    last = r["last"]
    dl = {"PDH": r["pdh"], "PDL": r["pdl"], **{k: r["pivot"][k] for k in ("P", "R1", "R2", "S1", "S2")}}
    wl = {}
    for px, nm in r["zones"]["all_pools"]:
        if any(t in nm for t in ("PW", "CW", "PM", "CM")):
            wl[nm] = px
    if r.get("pivot_w"):
        wl.update({"wP": r["pivot_w"]["P"], "wR1": r["pivot_w"]["R1"], "wS1": r["pivot_w"]["S1"]})
    return _near(dl, last, sym), _near(wl, last, sym), (last > r["pdh"] or last < r["pdl"])


def forex_block(r):
    sym = r["symbol"]
    if "error" in r:
        return f"{sym}: {r['error']}"
    f = lambda x: fmt(x, sym)
    kar, aciklama = karar_of(r)
    pv, z = r["pivot"], r["zones"]
    fb = r["fib"]; m = r["macd"]
    (dd, dr), (wd, wr), beyond = levels_daily_weekly(r, sym)
    tag = dxy_tag(r)
    L = [f"━ {sym} {f(r['last'])} ({pct_s(r['chg_pct'])}) ━ {kar}" + (f" · {tag}" if tag else "")]
    L.append(f"Pivot P {f(pv['P'])} R1 {f(pv['R1'])} R2 {f(pv['R2'])} S1 {f(pv['S1'])} S2 {f(pv['S2'])} | Fib 0,5 {f(fb['lv'][0.5])} · 0,618 {f(fb['lv'][0.618])} · 0,786 {f(fb['lv'][0.786])} (swing {f(fb['hi'])}–{f(fb['lo'])})")
    ma = f"EMA20/50/200 {f(r['ema20'])}/{f(r['ema50'])}/{f(r['ema200']) if r['ema200'] else 'veri yok'}"
    sm = f"SMA50/200 {f(r['sma50']) if r['sma50'] else 'veri yok'}/{f(r['sma200']) if r['sma200'] else 'veri yok'}"
    dec = 2 if sym == "EURUSD" else 1
    mac = f"MACD {num_tr(m[0], 4 if sym == 'EURUSD' else 1)}/{num_tr(m[1], 4 if sym == 'EURUSD' else 1)}" if m else "MACD veri yok"
    L.append(f"{ma} | {sm} | RSI {num_tr(r['rsi'], 1) if r['rsi'] is not None else 'veri yok'} | {mac}")
    ev = r["struct_event"]
    if ev:
        import re
        ev = re.sub(r"[\d.]+$", lambda mm: f(float(mm.group(0))), ev)
    smt = " | ".join(f"{k}: {v[1]}" for k, v in r["smt"].items()) or "veri yok"
    L.append(f"PA: dün {r['candle']}; yapı {r['structure']}" + (f"; {ev}" if ev else "") + f" | SMT {smt}")
    g = r["gann"]
    L.append(f"Gann(Sq9, kapanış {f(r['prev_close'])}) D {f(g['-45'])} · {f(g['-90'])} | R {f(g['+45'])} · {f(g['+90'])}")
    L.append(f"Günlük D {dd} | R {dr}")
    L.append(f"Haftalık D {wd} | R {wr}" + (" (günlük PDH/PDL aşıldı)" if beyond else ""))
    L.append(igne_line(r))
    ent, slv, tpv = [], [], []
    for side in ("long", "short"):
        zz = z.get(side)
        if zz:
            t1 = f(zz['tp1']) if zz.get('tp1') is not None else 'veri yok'; t2 = f(zz['tp2']) if zz.get('tp2') is not None else 'veri yok'
            ent.append(f"{side.capitalize()} giriş {f(zz['entry'])} SL {f(zz['sl'])} TP1 {t1} TP2 {t2}")
    if ent:
        L.append(" | ".join(ent))
    L += z["notes"]
    return "\n".join(L)


def igne_line(r):
    sym = r["symbol"]; z = r["zones"]; f = lambda x: fmt(x, sym)
    def part(side):
        zz = z.get(side)
        return f"{f(zz['zone'][0])}–{f(zz['zone'][1])} (SL {f(zz['sl'])})" if zz else "veri yok"
    return f"📍 İğne – {sym}: Long {part('long')} | Short {part('short')}"


def levels_doc(res, day):
    """watch/levels-compatible JSON (used by masa_alarm.py)."""
    doc = {"schema": 1, "date": day, "source": "masa PC (kod hesabı)", "instruments": {}}
    for sym, r in res.items():
        if "error" in r:
            continue
        z = r["zones"]; d = {}
        for side, key in (("long", "igne_long"), ("short", "igne_short")):
            if side in z:
                d[key] = z[side]["zone"]; d[key + "_sl"] = z[side]["sl"]
        d["plans"] = {s: {k: z[s].get(k) for k in ("entry", "sl", "tp1", "tp2")} for s in ("long", "short") if s in z}
        doc["instruments"][sym] = d
    return doc


def commentary(res, extra="", log=M.log, dxy=None):
    """One short LLM paragraph per message; returns text or None."""
    facts = dxy_line(dxy) + "\n" + "\n".join(f"[{s}]\n{forex_block(r)}" for s, r in res.items() if "error" not in r)
    if not any("error" not in r for r in res.values()):
        return None
    extra = (extra + " " if extra else "") + "DXY bağlamını dikkate al; 'Kanaatimce:' içinde DXY'nin teyit mi çelişki mi olduğunu bir kez söyle. DXY'de işlem önerme."
    user = ("Aşağıdaki hesaplanmış 1G verilerine dayanarak her enstrüman için TEK kısa cümle yaz (yönelim ve izlenecek bölge), "
            "sonra tek 'Kanaatimce:' paragrafı. En fazla 90 kelime. " + extra + "\n\nVERİ:\n" + facts)
    r = M.llm(M.SYSTEM, user, facts, max_tokens=500)
    return r[0].strip() if r else None


def ozet_box(r, data_time=None, early=False):
    """OZET_KURALI box (<= 9 lines) + iğne line."""
    sym = r["symbol"]; f = lambda x: fmt(x, sym)
    if "error" in r:
        return f"ÖZET – {sym}\nKarar: veri yok ({r['error']})"
    z = r["zones"]; kar, why = karar_of(r)
    sh, lo = z.get("short"), z.get("long")
    unit = " BTC" if sym == "BTC" else ""
    trend = r["bias"]
    lot = lambda side: "0,05" if (side == "short" and trend == "ayı") or (side == "long" and trend == "boğa") else "0,03"
    if early:
        kar = "BEKLE (Seviyeler 08:00'den sonra)"
    if data_time:
        kar = kar.replace("bekleyen emir", "")
    def part(zz, name, key):
        return f"{name} {f(zz[key]) if zz.get(key) is not None else 'veri yok'}" if zz else f"{name} yok"
    tag = dxy_tag(r)
    L = [f"ÖZET – {sym}", f"Karar: {kar}" + (f" ({data_time} sonrası)" if data_time and ("SAT" in kar or "AL" in kar) else "") + (f" · {tag}" if tag else "")]
    L.append(f"Güvenli giriş: {part(sh, 'SAT', 'entry')} (bekleyen) / {part(lo, 'AL', 'entry')} (bekleyen)")
    L.append(f"SL: {part(sh, 'SAT', 'sl')} | {part(lo, 'AL', 'sl')}")
    L.append(f"TP1: {f(sh['tp1']) if sh and sh.get('tp1') is not None else 'veri yok'} | TP2: {f(sh['tp2']) if sh and sh.get('tp2') is not None else 'veri yok'} (SAT) — AL: "
             f"{f(lo['tp1']) if lo and lo.get('tp1') is not None else 'veri yok'} | {f(lo['tp2']) if lo and lo.get('tp2') is not None else 'veri yok'}")
    L.append(f"Lot: SAT {lot('short')}{unit} / AL {lot('long')}{unit} (maks. 0,10)")
    L.append(f"Muhtemel iğne: yukarı {f(sh['zone'][0]) + '–' + f(sh['zone'][1]) if sh else 'veri yok'}, aşağı {f(lo['zone'][0]) + '–' + f(lo['zone'][1]) if lo else 'veri yok'}")
    return "\n".join(L)


# ------------------------------------------------------------------ journal (gün sonu tutarlılık analizi için kayıt)
def _act(karar):
    if karar.startswith("İŞLEM AL: SAT"):
        return "SAT", None
    if karar.startswith("İŞLEM AL: AL"):
        return "AL", None
    if karar.startswith("BEKLE → SAT"):
        return "BEKLE", "SAT"
    if karar.startswith("BEKLE → AL"):
        return "BEKLE", "AL"
    return "BEKLE", None


def _plan(zz):
    if not zz:
        return None
    return {"zone": zz["zone"], "entry": zz.get("entry"), "sl": zz["sl"], "tp1": zz.get("tp1"), "tp2": zz.get("tp2"), "pools": zz.get("pools")}


def journal_record(bot, kind, channel, res, text="", extra=None, data_day=False, ts=None, src="live", dxy=None):
    """One JSONL record per bot message: time, bot, channel, kanaat text and per symbol call
    (AL/SAT/BEKLE, long/short plan with iğne zone, entry, SL, TP1, TP2, bias)."""
    calls = []
    for sym, r in res.items():
        if "error" in r:
            continue
        karar, _ = karar_of(r); act, wait = _act(karar)
        c = {"symbol": sym, "act": act, "wait_side": wait, "karar": karar, "dir": r["bias"], "last": r["last"], "atr": r["atr"],
             "chg_pct": round(r["chg_pct"], 3), "score": r["score"], "long": _plan(r["zones"].get("long")), "short": _plan(r["zones"].get("short"))}
        if r.get("dxy_rel"):
            c["dxy_rel"] = r["dxy_rel"]
            c["dxy_overrode"] = bool(r.get("dxy_overrode"))
            if r.get("karar_ham") and r["karar_ham"] != karar:
                c["karar_ham"] = r["karar_ham"]
        if extra and sym in extra:
            c["extra"] = extra[sym]
        calls.append(c)
    k = ""
    if text and "Kanaatimce:" in text:
        k = text[text.find("Kanaatimce:"):].split("\n\n")[0].strip()[:400]
    n = ts or M.now()
    rec = {"v": 1, "ts": n.isoformat(timespec="seconds"), "bot": bot, "kind": kind, "channel": channel, "src": src,
           "data_day": bool(data_day), "kanaat": k, "calls": calls}
    if dxy:
        rec["dxy"] = {"px": dxy["px"], "chg": round(dxy["chg"], 3), "state": dxy.get("state"),
                      "ema_trend": dxy.get("ema_trend"), "rsi": None if dxy.get("rsi") is None else round(dxy["rsi"], 1),
                      "strong_up": bool(dxy.get("strong_up")), "strong_down": bool(dxy.get("strong_down")),
                      "src": dxy.get("src")}
    return rec


def journal_run(bot, kind, channel, res, text="", dry=False, dxy=None, **kw):
    """Append the record to state/journal.jsonl (dry-run: journal.dry.jsonl). Wrapped: never raises, never breaks a bot."""
    try:
        return M.journal_append(journal_record(bot, kind, channel, res, text, dxy=dxy, **kw), dry=dry)
    except Exception as e:
        M.log("journal_run error " + type(e).__name__ + " " + str(e)[:80], "journal")
        return False
