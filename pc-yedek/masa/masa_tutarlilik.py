"""Gün sonu tutarlılık analizi (PC, ücretsiz; Grok kotası 0). Botların gün içi çağrılarını (state/journal.jsonl) aynı günün
gerçek fiyat hareketiyle karşılaştırır: bölgelere dokunma, giriş dolumu, TP1/TP2/SL sırası, yön isabeti (gün sonu fiyatına göre),
botların kendi içinde ve birbiriyle tutarlılığı. Tüm oranlar KODLA hesaplanır; yapay zekâ yalnızca kısa 'Kanaatimce:' yazar
(free_llm, sayı koruması). 7/30 günlük skor tablosu state/tutarlilik.json.

Gönderim: forexbot -> levels (-1004294339593, TELEGRAM_BOT_TOKEN) ; sabah/move/data -> ana grup (-1002497758371, MAIN_TELEGRAM_BOT_TOKEN) ;
saatlik -> TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (saatlik_rapor.py ile aynı hedef; değişken yoksa gönderilmez).
Kullanım: masa_tutarlilik.py [--dry-run] [--date YYYY-MM-DD] [--reconstruct] [--no-llm] [--force] [--include-dry] [--no-send] [--selftest]
  --no-send      geriye dönük skor güncellemesi: değerlendirir, state/tutarlilik.json'a yazar, hiçbir şey göndermez
  --dry-run      hiçbir şey göndermez, gerçek skor dosyasına yazmaz (state/tutarlilik.dry.json)
  --reconstruct  günlükte o güne ait sabah/forexbot kaydı yoksa 09:30/10:00 anlık verisiyle seviye mantığını YENİDEN HESAPLAR
                 (gerçek bot çıktısı değildir; mesajda açıkça etiketlenir). Üretimde kullanılmaz.
Fiyat referansı: değerlendirme anındaki (23:15 TSİ) fiyat = 'gün sonu'; vadeli kapanış (NY 17:00) birkaç saat sonradır."""
import sys, os, json
from collections import defaultdict
from datetime import datetime, timedelta
import masa_lib as M, masa_report as R, masa_ind as I
from masa_lib import fmt, pct_s, num_tr

BOT_TR = {"sabah": "Sabah listesi", "forexbot": "Forexbot", "move": "Hareket botu", "data": "Veri notları", "saatlik": "Saatlik kırılım", "yon": "Beklenen yön notu"}
BOT_ORDER = ["sabah", "yon", "move", "data", "forexbot", "saatlik"]
CH_ORDER = ["main", "levels", "saatlik"]
CH_TR = {"main": "ana grup", "levels": "forexbot kanalı", "saatlik": "saatlik rapor kanalı"}
SC_PATH = os.path.join(M.STATE_DIR, "tutarlilik.json")
KEEP_DAYS = 45

TUT_SYSTEM = """Sen bir trading masasının gün sonu denetçisisin, Türkçe yazarsın. Kurallar:
- Yalnızca VERİ'deki rakamları aynen kullan; yeni rakam üretme, hesaplama yapma.
- Emir verme, yatırım tavsiyesi verme. Emoji, madde işareti yok. Olguyu yorumdan ayır.
- Yön isabeti bölümü varsa en az bir kez yön isabet yüzdesini ve (varsa) en dikkat çeken hatalı yönü ile olası nedenini an.
- Yanıtın TAMAMI tek paragraf olsun ve "Kanaatimce:" ile başlasın (en fazla 2 cümle): botların bugün ne kadar isabetli ve tutarlı olduğu, en dikkat çeken tek sorun; VERİ'de DXY uyumu varsa onu bir kez an. "YENİDEN ÜRETİLDİ" uyarısı bir hata değil, yalnızca veri kaynağı etiketidir; onu sorun diye anma."""


# ------------------------------------------------------------------ journal
def tsd(epoch):
    return datetime.fromtimestamp(epoch, M.TZ)


def load_records(day, include_dry=False):
    out = []
    paths = [M.JOURNAL] + ([M.JOURNAL.replace(".jsonl", ".dry.jsonl")] if include_dry else [])
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line); t = datetime.fromisoformat(r["ts"]).astimezone(M.TZ)
                    except Exception:
                        continue
                    if t.date() == day:
                        r["_t"] = t; out.append(r)
        except FileNotFoundError:
            pass
    out.sort(key=lambda r: r["_t"])
    return out


def prune_journal():
    try:
        cut = (M.now() - timedelta(days=KEEP_DAYS)).isoformat()
        with open(M.JOURNAL, encoding="utf-8") as f:
            lines = f.readlines()
        keep = [l for l in lines if (json.loads(l).get("ts", "9") if l.strip().startswith("{") else "9") >= cut]
        if len(keep) != len(lines):
            with open(M.JOURNAL + ".tmp", "w", encoding="utf-8") as f:
                f.writelines(keep)
            os.replace(M.JOURNAL + ".tmp", M.JOURNAL)
    except Exception:
        pass


# ------------------------------------------------------------------ reconstruction (etiketli, yalnız --reconstruct)
def reconstruct(day, plan_bots=(("sabah", "morning", "main", 9, 30), ("forexbot", "slot", "levels", 10, 0))):
    """Re-runs the deterministic daily level logic as of 09:30 / 10:00 TSİ for `day` (no future leakage in today's bar)."""
    recs = []
    data_day = False
    try:
        data_day = any(e["dt"].date() == day for e in M.ff_events())
    except Exception:
        pass
    cache = {}
    for bot, kind, ch, hh, mm in plan_bots:
        cut = datetime(day.year, day.month, day.day, hh, mm, tzinfo=M.TZ); cutep = int(cut.timestamp())
        res = {}
        for s in M.SYMS:
            try:
                if s not in cache:
                    cache[s] = (M.bars(s, "1d")[0], M.bars(s, "30m")[0])
                d, b30 = cache[s]
                d = [dict(x) for x in d if tsd(x["t"]).date() <= day]
                if not d or tsd(d[-1]["t"]).date() != day:
                    continue
                part = [x for x in b30 if d[-1]["t"] <= x["t"] and x["t"] + 1800 <= cutep]
                if not part:
                    continue
                d[-1] = {"t": d[-1]["t"], "o": d[-1]["o"], "h": max(x["h"] for x in part), "l": min(x["l"] for x in part), "c": part[-1]["c"]}
                res[s] = I.analyze(s, d, data_day, part[-1]["c"], None)
            except Exception as e:
                M.log(f"reconstruct {s} {type(e).__name__}", "tutarlilik")
        dxy = None
        try:
            dd, dl, src = M.dxy_bars(log=lambda m: M.log(m, "tutarlilik"))
            if dd:
                dd = [x for x in dd if tsd(x["t"]).date() <= day]
                live = None
                if dd and tsd(dd[-1]["t"]).date() == day:
                    live = dd[-1]["c"]
                dxy = I.dxy_from_bars(dd, live)
                if dxy:
                    dxy["src"] = src
        except Exception as e:
            M.log(f"reconstruct DXY {type(e).__name__}", "tutarlilik")
        for s, rr in list(res.items()):
            if "error" in rr:
                continue
            rr["dxy"] = dxy
            ham, why = I.decision(rr)
            kar, why2, rel, over = I.apply_dxy(ham, why, s, dxy)
            rr["karar_ham"], rr["karar"], rr["karar_neden"], rr["dxy_rel"], rr["dxy_overrode"] = ham, kar, why2, rel, over
        if res:
            r = R.journal_record(bot, kind, ch, res, "", data_day=data_day, ts=cut, src="reconstructed", dxy=dxy)
            r["_t"] = cut; recs.append(r)
    return recs


# ------------------------------------------------------------------ price action
def intraday(sym, since):
    """Intraday bars from `since` (epoch). Prefers 5m (last ~2 days); falls back to 30m. -> (bars, step_sec)"""
    b, step = [], 300
    try:
        b, _ = M.bars(sym, "5m")
    except Exception:
        b = []
    if not b or b[0]["t"] > since:
        try:
            b, _ = M.bars(sym, "30m"); step = 1800
        except Exception:
            pass
    return [x for x in b if x["t"] >= since], step


def sig_dir(c):
    """+1 long view, -1 short view, 0 neutral (code: act/pending side, else bias)."""
    if c["act"] == "AL":
        return 1
    if c["act"] == "SAT":
        return -1
    if c["act"] == "KIRILIM":
        return 1 if c["dir"] == "boğa" else -1
    if c.get("wait_side"):
        return 1 if c["wait_side"] == "AL" else -1
    return {"boğa": 1, "ayı": -1}.get(c["dir"], 0)


def sim_plan(side, p, last, atr, bars):
    long_ = side == "long"
    lo, hi = sorted(p["zone"]); entry, sl, tp1, tp2 = p["entry"], p["sl"], p.get("tp1"), p.get("tp2")
    res = {"touched": False, "filled": False, "outcome": "dolmadı", "tp2": False, "ambig": False, "wick": "-"}
    if (long_ and last <= sl) or (not long_ and last >= sl):
        res["outcome"] = "geçersiz"; return res
    react = 0.5 * atr if atr else 0.003 * last
    if lo <= last <= hi:
        res["touched"] = True
    filled = (last <= entry) if long_ else (last >= entry)
    phase = 0; t_i = 0 if res["touched"] else None
    if filled:
        res["filled"] = True; res["touched"] = True; t_i = 0; res["outcome"] = "açık"
    for i, b in enumerate(bars):
        if not res["touched"] and b["l"] <= hi and b["h"] >= lo:
            res["touched"] = True; t_i = i
        sl_hit = (b["l"] <= sl) if long_ else (b["h"] >= sl)
        tp1_hit = tp1 is not None and ((b["h"] >= tp1) if long_ else (b["l"] <= tp1))
        tp2_hit = tp2 is not None and ((b["h"] >= tp2) if long_ else (b["l"] <= tp2))
        if not res["filled"]:
            if (long_ and b["l"] <= entry) or (not long_ and b["h"] >= entry):
                res["filled"] = True; res["touched"] = True; t_i = i if t_i is None else t_i
                if sl_hit:                       # fill bar: only SL is judged (order inside the bar unknown)
                    res["outcome"] = "SL"; res["ambig"] = True; break
                res["outcome"] = "açık"
            continue
        if res["outcome"] in ("SL", "TP2"):
            break
        if phase == 0:
            if sl_hit and tp1_hit:
                res["outcome"] = "SL"; res["ambig"] = True; break
            if sl_hit:
                res["outcome"] = "SL"; break
            if tp1_hit:
                res["outcome"] = "TP1"; phase = 1
                if tp2_hit:
                    res["outcome"] = "TP2"; res["tp2"] = True; break
        else:
            if tp2_hit:
                res["outcome"] = "TP2"; res["tp2"] = True; break
            if sl_hit:
                break
    if res["touched"]:   # iğne: dokunuştan sonra bölgeden ≥0,5 ATR geri tepki mi, yoksa SL mi?
        after = bars[t_i:] if t_i is not None else bars
        broke = any(((b["l"] <= sl) if long_ else (b["h"] >= sl)) for b in after)
        away = (max((b["h"] for b in after), default=hi) - hi) if long_ else (lo - min((b["l"] for b in after), default=lo))
        res["wick"] = "kırıldı" if broke else ("tuttu" if away >= react else "belirsiz")
    return res


H4 = 4 * 3600


def verdict(delta, sd, band):
    """Direction verdict for a signal: doğru / yanlış / nötr (|move| < band). None for neutral signals."""
    if sd == 0:
        return None
    mv = 0 if abs(delta) < band else (1 if delta > 0 else -1)
    return "nötr" if mv == 0 else ("doğru" if mv == sd else "yanlış")


def eval_call(c, bars, end_px, ts=None, step=300, end_ep=None):
    last, atr = c["last"], c.get("atr")
    out = {"symbol": c["symbol"], "plans": {}}
    delta = end_px - last
    band = 0.15 * atr if atr else 0.0005 * last
    mv = 0 if abs(delta) < band else (1 if delta > 0 else -1)
    sd = sig_dir(c)
    out["sd"] = sd; out["delta_pct"] = delta / last * 100
    if sd == 0:
        flat_ok = abs(delta) <= (0.5 * atr if atr else 0.003 * last)
        out["dir"] = "yatay_ok" if flat_ok else "yatay_bad"
    else:
        out["dir"] = "nötr" if mv == 0 else ("doğru" if mv == sd else "yanlış")
    for side in ("long", "short"):
        if c.get(side):
            out["plans"][side] = sim_plan(side, c[side], last, atr, bars)
    if c["act"] == "KIRILIM":
        lv = c.get("level")
        out["brk_held"] = (end_px > lv) if c["dir"] == "boğa" else (end_px < lv) if lv is not None else None
    ex = c.get("extra") or {}
    if "ref" in ex and ex.get("pct"):
        out["mv_hold"] = (end_px - ex["ref"]) * ex["pct"] > 0
    # --- Yön isabeti: ilk 4 saat ve gün sonu; BEKLE için kaçırılan hareket
    up = max((b["h"] for b in bars), default=last) - last
    down = last - min((b["l"] for b in bars), default=last)
    out["up"], out["down"] = up, down
    out["h4"] = None
    if ts is not None and end_ep is not None and ts + H4 <= end_ep:
        done = [b for b in bars if b["t"] + step <= ts + H4]
        if done:
            d4 = done[-1]["c"] - last
            out["h4"] = {"px": done[-1]["c"], "pct": d4 / last * 100, "dir": verdict(d4, sd, band)}
    out["day_dir"] = verdict(delta, sd, band)
    out["missed"] = None
    if sd == 0:
        thr = 1.0 * atr if atr else 0.006 * last
        big = max(up, down)
        if big >= thr:
            out["missed"] = {"dir": "yukarı" if up >= down else "aşağı", "pct": (big if up >= down else -big) / last * 100, "atr": (big / atr) if atr else None}
    return out


# ------------------------------------------------------------------ consistency
def consistency(events):
    """events: list of dict(t, bot, sym, sd, c). Returns flips (same bot reverses its own view), cross (different bots oppose within 2 h), drifts."""
    flips, cross, drift = [], [], []
    by = defaultdict(list)
    for e in events:
        by[e["sym"]].append(e)
    for sym, evs in by.items():
        evs.sort(key=lambda e: e["t"])
        # self flip-flops
        lastsd = {}
        for e in evs:
            if e["sd"] == 0:
                continue
            p = lastsd.get(e["bot"])
            if p and p["sd"] != e["sd"]:
                flips.append({"sym": sym, "bot": e["bot"], "t0": p["t"], "t1": e["t"], "sd0": p["sd"], "sd1": e["sd"]})
            lastsd[e["bot"]] = e
        # cross-bot contradictions: nearest preceding opposite call of ANOTHER bot within 120 min (count each pair once)
        seen = set()
        nz = [e for e in evs if e["sd"] != 0]
        for i, e in enumerate(nz):
            for p in reversed(nz[:i]):
                if (e["t"] - p["t"]) > 7200:
                    break
                if p["bot"] != e["bot"] and p["sd"] != e["sd"]:
                    k = (p["bot"], e["bot"], p["t"] // 3600, e["t"] // 3600)
                    if k not in seen:
                        seen.add(k); cross.append({"sym": sym, "a": p, "b": e})
                    break
        # level drift: same bot, same side entry moves >0.5 ATR during the day
        for bot in {e["bot"] for e in evs}:
            for side in ("long", "short"):
                es = [e["c"][side]["entry"] for e in evs if e["bot"] == bot and e["c"].get(side) and e["c"][side].get("entry") is not None]
                atr = next((e["c"]["atr"] for e in evs if e["bot"] == bot and e["c"].get("atr")), None)
                if len(es) >= 2 and atr and (max(es) - min(es)) > 0.5 * atr:
                    drift.append({"sym": sym, "bot": bot, "side": side, "lo": min(es), "hi": max(es)})
    return flips, cross, drift


# ------------------------------------------------------------------ run one day
def evaluate_day(day, recs, end):
    """-> dict(bots={bot: counters}, lines={bot: [..]}, flips, cross, drift, end_px={sym:px}, recon=bool)"""
    syms = sorted({c["symbol"] for r in recs for c in r["calls"]}, key=lambda s: M.SYMS.index(s) if s in M.SYMS else 9)
    first_t = {s: min(int(r["_t"].timestamp()) for r in recs if any(c["symbol"] == s for c in r["calls"])) for s in syms}
    bars, end_px, end_note, steps = {}, {}, {}, {}
    endep = int(end.timestamp())
    for s in syms:
        b, step = intraday(s, first_t[s] - 3600)
        steps[s] = step
        b = [x for x in b if x["t"] < endep]
        bars[s] = b
        if b:
            end_px[s] = b[-1]["c"]; end_note[s] = tsd(b[-1]["t"] + step)
    C = defaultdict(lambda: defaultdict(int))
    detail = defaultdict(lambda: defaultdict(list))   # bot -> sym -> [(call, eval)]
    events, seen_plans, wrong = [], set(), []
    for r in recs:
        bot = r["bot"]; t = r["_t"]
        for c in r["calls"]:
            s = c["symbol"]
            if s not in end_px:
                C[bot]["no_data"] += 1; continue
            sub = [x for x in bars[s] if x["t"] >= int(t.timestamp())]
            ev = eval_call(c, sub, end_px[s], ts=int(t.timestamp()), step=steps[s], end_ep=endep)
            detail[bot][s].append((t, c, ev))
            k = C[bot]
            k["calls"] += 1
            if ev["sd"] == 0:
                k["wait_n"] += 1; k["wait_ok"] += ev["dir"] == "yatay_ok"
                k["miss_n"] += 1; k["miss_hit"] += bool(ev.get("missed"))
            else:
                k["dir_" + {"doğru": "ok", "yanlış": "bad", "nötr": "flat"}[ev["dir"]]] += 1
                if ev.get("h4") and ev["h4"]["dir"]:
                    k["d4_" + {"doğru": "ok", "yanlış": "bad", "nötr": "flat"}[ev["h4"]["dir"]]] += 1
                if ev["dir"] == "yanlış":
                    wrong.append({"bot": bot, "sym": s, "t": t, "c": c, "ev": ev})
                rel = c.get("dxy_rel")
                if rel in ("teyit", "celisiyor") and ev["dir"] in ("doğru", "yanlış"):
                    pref = "dxy_teyit" if rel == "teyit" else "dxy_celis"
                    k[pref + "_n"] += 1
                    k[pref + "_ok"] += ev["dir"] == "doğru"
                if c.get("dxy_overrode"):
                    k["dxy_over_n"] += 1
                    if ev["dir"] in ("doğru", "yatay_ok"):
                        k["dxy_over_ok"] += 1
            if "brk_held" in ev and ev["brk_held"] is not None:
                k["brk_n"] += 1; k["brk_held"] += bool(ev["brk_held"])
            if "mv_hold" in ev:
                k["mv_n"] += 1; k["mv_hold"] += bool(ev["mv_hold"])
            events.append({"t": int(t.timestamp()), "bot": bot, "sym": s, "sd": ev["sd"], "c": c})
            for side, pe in ev["plans"].items():
                key = (bot, s, side, tuple(c[side]["zone"]), c[side]["sl"])
                if key in seen_plans:
                    continue
                seen_plans.add(key)
                k["plans"] += 1
                if pe["outcome"] == "geçersiz":
                    k["p_inv"] += 1; continue
                k["p_touch"] += pe["touched"]; k["p_fill"] += pe["filled"]
                k["p_tp1"] += pe["outcome"] in ("TP1", "TP2"); k["p_tp2"] += pe["outcome"] == "TP2"
                k["p_sl"] += pe["outcome"] == "SL"; k["p_open"] += (pe["filled"] and pe["outcome"] == "açık")
                k["ambig"] += pe["ambig"]
                k["w_ok"] += pe["wick"] == "tuttu"; k["w_bad"] += pe["wick"] == "kırıldı"
                if (c["act"] in ("AL", "SAT") or c.get("wait_side")) and sig_dir(c) == (1 if side == "long" else -1):
                    k["sig_n"] += 1; k["sig_fill"] += pe["filled"]; k["sig_tp1"] += pe["outcome"] in ("TP1", "TP2"); k["sig_sl"] += pe["outcome"] == "SL"
    flips, cross, drift = consistency(events)
    for f in flips:
        C[f["bot"]]["flips"] += 1
    for x in cross:
        C[x["a"]["bot"]]["cross"] += 1
        if x["b"]["bot"] != x["a"]["bot"]:
            C[x["b"]["bot"]]["cross"] += 1
    for d in drift:
        C[d["bot"]]["drift"] += 1
    wrong_g = group_wrong(wrong, day, end, endep, bars, steps)
    return {"C": {b: dict(v) for b, v in C.items()}, "detail": detail, "flips": flips, "cross": cross, "drift": drift,
            "end_px": end_px, "end_note": end_note, "syms": syms, "wrong": wrong_g, "bars": bars, "steps": steps}


# ------------------------------------------------------------------ yön hataları: gruplama + olası neden (kod tahmini)
def _px_at(bars, ep):
    p = None
    for b in bars:
        if b["t"] <= ep:
            p = b["c"]
        else:
            break
    return p


def group_wrong(wrong, day, end, endep, bars, steps):
    """Groups repeated wrong signals (same bot, symbol, direction); adds `causes` (olası neden; deterministic rules, not proof)."""
    if not wrong:
        return []
    ctx = {"dxy": None, "events": None}
    try:
        db, _ = M.bars("DXY", "5m")
        if not db or db[0]["t"] > int(min(w["t"] for w in wrong).timestamp()) - 3600:
            db, _ = M.bars("DXY", "30m")
        ctx["dxy"] = [x for x in db if x["t"] < endep]
    except Exception as e:
        M.log("wrong-cause DXY " + type(e).__name__, "tutarlilik")
    try:
        ctx["events"] = [e for e in M.ff_events() if e["dt"].date() == day and e["dt"] < end]
    except Exception as e:
        M.log("wrong-cause calendar " + type(e).__name__, "tutarlilik")
    groups = {}
    for w in wrong:
        groups.setdefault((w["bot"], w["sym"], w["ev"]["sd"]), []).append(w)
    out = []
    for (bot, sym, sd), ws in groups.items():
        w0 = ws[0]; c, ev = w0["c"], w0["ev"]; t0 = int(w0["t"].timestamp()); causes = []
        if sym in ("XAUUSD", "EURUSD") and ctx["dxy"]:
            p0 = _px_at(ctx["dxy"], t0); p1 = ctx["dxy"][-1]["c"] if ctx["dxy"] else None
            if p0 and p1:
                dp = (p1 / p0 - 1) * 100
                if (sd > 0 and dp >= 0.15) or (sd < 0 and dp <= -0.15):
                    causes.append(f"DXY çağrıdan gün sonuna {pct_s(dp)} ({'yükseldi' if dp > 0 else 'düştü'}), {sym} yönüne ters")
        if c.get("dxy_rel") == "celisiyor":
            causes.append("çağrı anında DXY zaten yönle çelişiyordu")
        for e in (ctx["events"] or []):
            if e["dt"].timestamp() >= t0:
                causes.append(f"3★ {e['dt']:%H:%M} {e['title']} verisinden sonra hareket")
                if sum(1 for x in causes if x.startswith("3★")) >= 2:
                    break
        if ev.get("h4") and ev["h4"]["dir"] == "doğru":
            causes.append("ilk 4 saat doğru gitti, gün sonuna doğru tersine döndü")
        if abs(c.get("score") or 0) == 3:
            causes.append("sinyal skoru eşikteydi (|skor|=3, zayıf)")
        side = "long" if sd > 0 else "short"
        if ev["plans"].get(side) and not ev["plans"][side]["filled"] and c.get("act") == "BEKLE":
            causes.append("bekleyen giriş hiç dolmadı (yön çağrısı işleme dönüşmedi)")
        out.append({"bot": bot, "sym": sym, "sd": sd, "times": [w["t"] for w in ws], "c": c, "ev": ev, "causes": causes[:3]})
    out.sort(key=lambda g: g["times"][0])
    return out


# ------------------------------------------------------------------ scoreboard
def rate(a, b):
    return None if not b else a / b * 100


def pc(x):
    return "veri yok" if x is None else "%" + f"{x:.0f}"


def rolling(sc_days, day, n):
    tot = defaultdict(lambda: defaultdict(int)); ndays = defaultdict(int)
    for d, bots in sc_days.items():
        dd = datetime.strptime(d, "%Y-%m-%d").date()
        if 0 <= (day - dd).days < n:
            for b, c in bots.items():
                ndays[b] += 1
                for k, v in c.items():
                    tot[b][k] += v
    return tot, ndays


def sb_line(tot, nd, bot, label):
    c = tot.get(bot)
    if not c or not nd.get(bot):
        return f"{label}: veri yok"
    parts = []
    if c.get("p_fill"):
        parts.append(f"dolan plan {c['p_fill']}: TP1 önce {c.get('p_tp1', 0)}, SL önce {c.get('p_sl', 0)}")
    if c.get("brk_n"):
        parts.append(f"kırılım tuttu {pc(rate(c.get('brk_held', 0), c['brk_n']))} (n={c['brk_n']})")
    if c.get("flips") or c.get("cross"):
        parts.append(f"dönüş {c.get('flips', 0)}, çelişki {c.get('cross', 0)}")
    if c.get("dxy_teyit_n") or c.get("dxy_celis_n"):
        parts.append("DXY teyit " + pc(rate(c.get("dxy_teyit_ok", 0), c.get("dxy_teyit_n", 0))) + f" (n={c.get('dxy_teyit_n', 0)}), çelişen " + pc(rate(c.get("dxy_celis_ok", 0), c.get("dxy_celis_n", 0))) + f" (n={c.get('dxy_celis_n', 0)})")
    return f"{label} ({nd[bot]} gün): " + (" · ".join(parts) if parts else "plan/kırılım verisi yok (yön için aşağıdaki bölüm)")


# ------------------------------------------------------------------ text
PLAN_TR = {"long": "Long", "short": "Short"}


def plan_txt(side, p, pe, sym):
    f = lambda x: fmt(x, sym)
    z = f"{PLAN_TR[side]} {f(p['zone'][0])}–{f(p['zone'][1])}"
    o = pe["outcome"]
    if o == "geçersiz":
        return f"{z}: geçersiz (fiyat zaten SL ötesindeydi)"
    if not pe["touched"]:
        return f"{z}: dokunulmadı"
    if not pe["filled"]:
        return f"{z}: dokunuldu, giriş {f(p['entry'])} dolmadı"
    tail = {"TP1": f"TP1 {f(p['tp1'])} önce ✔", "TP2": f"TP2 {f(p['tp2'])} dahil ✔✔", "SL": f"SL {f(p['sl'])} önce ✘" + (" (aynı mumda belirsiz→SL)" if pe["ambig"] else ""),
            "açık": "TP/SL olmadı, açık"}[o]
    w = {"tuttu": ", iğne tuttu", "kırıldı": ", iğne kırıldı"}.get(pe["wick"], "")
    return f"{z}: dolu → {tail}{w}"


def bot_section(bot, ev, detail, end_px, C):
    c = C.get(bot, {})
    L = [f"▪ {BOT_TR[bot]} – {c.get('calls', 0)} çağrı"]
    for sym in ev["syms"]:
        items = detail[bot].get(sym)
        if not items:
            continue
        t0, c0, e0 = items[0]
        n_ok = sum(1 for _, _, e in items if e["dir"] == "doğru"); n_bad = sum(1 for _, _, e in items if e["dir"] == "yanlış")
        n_flat = sum(1 for _, _, e in items if e["dir"] in ("nötr",)); n_w = sum(1 for _, _, e in items if e["sd"] == 0)
        mv = f"{pct_s(e0['delta_pct'])}"
        dirp = []
        if n_ok + n_bad + n_flat:
            dirp.append(f"yön {n_ok}✔ {n_bad}✘" + (f" {n_flat}≈" if n_flat else ""))
        if n_w:
            dirp.append(f"yatay görüş {n_w}")
        extra = ""
        ex = c0.get("extra") or {}
        if "ref" in ex:
            extra = f" · hareket {pct_s(ex['pct'])} → " + ("sürdü ✔" if e0.get("mv_hold") else "geri döndü ✘")
        if c0["act"] == "KIRILIM":
            extra = f" · kırılım {fmt(c0.get('level'), sym)} → " + ("tuttu ✔" if e0.get("brk_held") else "tutmadı ✘")
        head = f"{sym} {c0.get('karar') or ('KIRILIM ' + c0['dir'] if c0['act'] == 'KIRILIM' else 'kırılım yok')} ({t0:%H:%M}) → gün sonu {fmt(end_px[sym], sym)}, {mv}" + extra
        L.append(head)
        for side in ("long", "short"):
            if side in e0["plans"]:
                L.append("  " + plan_txt(side, c0[side], e0["plans"][side], sym))
    n_pl = c.get("plans", 0)
    if n_pl:
        L.append(f"Planlar: {n_pl} | dokunulan {c.get('p_touch', 0)} | dolan {c.get('p_fill', 0)} | TP1 önce {c.get('p_tp1', 0)} (TP2 {c.get('p_tp2', 0)}) | SL önce {c.get('p_sl', 0)} | açık {c.get('p_open', 0)}"
                 + (f" | iğne tuttu {c.get('w_ok', 0)}, kırıldı {c.get('w_bad', 0)}" if c.get("w_ok") or c.get("w_bad") else ""))
    if c.get("dxy_teyit_n") or c.get("dxy_celis_n") or c.get("dxy_over_n"):
        bits = []
        if c.get("dxy_teyit_n"):
            bits.append("teyitli yön " + pc(rate(c.get("dxy_teyit_ok", 0), c["dxy_teyit_n"])) + f" (n={c['dxy_teyit_n']})")
        if c.get("dxy_celis_n"):
            bits.append("çelişen yön " + pc(rate(c.get("dxy_celis_ok", 0), c["dxy_celis_n"])) + f" (n={c['dxy_celis_n']})")
        if c.get("dxy_over_n"):
            bits.append(f"DXY ile BEKLE'ye çekilen {c['dxy_over_n']}" + (f", uygun kalan {c.get('dxy_over_ok', 0)}" if c.get("dxy_over_ok") else ""))
        L.append("DXY uyumu: " + " · ".join(bits))
    return L


MARK = {"doğru": "✔", "yanlış": "✘", "nötr": "≈"}


def sig_label(c):
    if c["act"] == "KIRILIM":
        return "KIRILIM " + ("YUKARI" if c["dir"] == "boğa" else "AŞAĞI")
    if c["act"] == "YÖN":
        return "YÖN " + {"boğa": "YUKARI", "ayı": "AŞAĞI"}.get(c["dir"], "YATAY")
    if c["act"] == "BEKLE" and c.get("wait_side"):
        return "BEKLE→" + c["wait_side"]
    return c["act"] if c["act"] != "YOK" else "kırılım yok"


def yon_pct_line(tot, nd, bot, key, label):
    """today/7g/30g direction hit-rate (nötr hariç): key 'dir' (gün sonu) or 'd4' (ilk 4 saat)."""
    def one(n):
        t, d = rolling_cache[n]
        c = t.get(bot) or {}
        ok, bad = c.get(key + "_ok", 0), c.get(key + "_bad", 0)
        return f"{pc(rate(ok, ok + bad))} (n={ok + bad})"
    return f"{label}: bugün {one(1)} · 7g {one(7)} · 30g {one(30)}"


rolling_cache = {}


def yon_section(bot, ev, sc_days, day):
    """'Yön isabeti' block for one bot: every signal (AL/SAT/BEKLE) with ilk-4-saat and gün-sonu verdict, BEKLE missed-move notes,
    hit-rate today/7g/30g, wrong-direction list with olası neden."""
    C = ev["C"].get(bot, {}); detail = ev["detail"]
    for n in (1, 7, 30):
        rolling_cache[n] = rolling(sc_days, day, n)
    L = [f"▪ {BOT_TR[bot]} – Yön isabeti"]
    missed_notes = []
    for sym in ev["syms"]:
        items = detail[bot].get(sym)
        if not items:
            continue
        toks = []   # (time, label, key, text)
        for t, c, e in items:
            lab = sig_label(c)
            if e["sd"] == 0:
                if e.get("missed"):
                    m = e["missed"]
                    toks.append((t, lab, "m" + m["dir"], f"→ kaçırılan hareket {m['dir']}"))
                    missed_notes.append(f"{sym} {t:%H:%M} {lab}: fiyat {m['dir']} {pct_s(m['pct'])}" + (f" ({num_tr(m['atr'], 1)} ATR)" if m.get("atr") else "") + " gitti, bot yön vermedi")
                else:
                    ok_ = e["dir"] == "yatay_ok"
                    toks.append((t, lab, "yok" if ok_ else "yno", "→ yatay kaldı ✔" if ok_ else "→ yatay değil ✘"))
            else:
                h4m = MARK.get(e["h4"]["dir"], "–") if e.get("h4") else "–"
                full = f"4s {h4m} gün {MARK[e['dir']]} ({pct_s(e['delta_pct'])})" if len(items) <= 3 else f"4s {h4m}/gün {MARK[e['dir']]}"
                toks.append((t, lab, h4m + MARK[e["dir"]], full))
        out_t, i = [], 0
        while i < len(toks):
            j = i
            while j + 1 < len(toks) and toks[j + 1][1] == toks[i][1] and toks[j + 1][2] == toks[i][2]:
                j += 1
            if j - i >= 2:   # 3+ identical consecutive signals -> one compact token
                tx = toks[i][3].split(" (")[0] if toks[i][2][0] != "m" else toks[i][3]
                out_t.append(f"{toks[i][0]:%H:%M}–{toks[j][0]:%H:%M} ({j - i + 1}×) {toks[i][1]} {tx}")
            else:
                out_t.extend(f"{t:%H:%M} {lab} {tx}" for t, lab, _, tx in toks[i:j + 1])
            i = j + 1
        toks = out_t
        L.append(f"{sym}: " + " · ".join(toks))
    ok, bad, flat = C.get("dir_ok", 0), C.get("dir_bad", 0), C.get("dir_flat", 0)
    h_ok, h_bad = C.get("d4_ok", 0), C.get("d4_bad", 0)
    if ok + bad + flat:
        L.append(f"Gün sonu: {ok} DOĞRU / {bad} YANLIŞ / {flat} nötr. İlk 4 saat: {h_ok} DOĞRU / {h_bad} YANLIŞ" + (f" / {C.get('d4_flat', 0)} nötr." if C.get("d4_flat") else "."))
    if C.get("miss_n"):
        L.append(f"BEKLE/yatay sinyal: {C['miss_n']} | yatay kalan {C['wait_ok'] if 'wait_ok' in C else 0} | kaçırılan hareket {C.get('miss_hit', 0)}")
    L.append(yon_pct_line(None, None, bot, "dir", "Yön isabeti (gün sonu, nötr hariç)"))
    L.append(yon_pct_line(None, None, bot, "d4", "Yön isabeti (ilk 4 saat)"))
    for m in missed_notes[:3]:
        L.append("Kaçırılan hareket: " + m)
    ws = [g for g in ev.get("wrong", []) if g["bot"] == bot]
    if ws:
        L.append(f"Hatalı yön ({len(ws)} grup):")
        for g in ws[:5]:
            ts = ", ".join(f"{t:%H:%M}" for t in g["times"][:4]) + (f" +{len(g['times']) - 4}" if len(g["times"]) > 4 else "")
            L.append(f"- {g['sym']} {'AL' if g['sd'] > 0 else 'SAT'} ({ts}) → gün sonu {pct_s(g['ev']['delta_pct'])} YANLIŞ. Olası neden: " + ("; ".join(g["causes"]) if g["causes"] else "belirgin neden bulunamadı") + ".")
        if len(ws) > 5:
            L.append(f"  (+{len(ws) - 5} grup daha)")
    elif ok + bad:
        L.append("Hatalı yön: yok ✔")
    return L


def build_messages(day, recs, ev, sc_days, recon, end, no_llm=False, led_st=None):
    """-> {channel: text}"""
    C = ev["C"]; detail = ev["detail"]
    bots_in = [b for b in BOT_ORDER if b in C]
    by_ch = defaultdict(list)
    for b in bots_in:
        chs = {r["channel"] for r in recs if r["bot"] == b}
        by_ch[sorted(chs)[0]].append(b)
    cons_lines = []
    for f in ev["flips"]:
        cons_lines.append(f"{f['sym']}: {BOT_TR[f['bot']]} kendi görüşünü çevirdi ({tsd(f['t0']):%H:%M} {'AL' if f['sd0'] > 0 else 'SAT'} → {tsd(f['t1']):%H:%M} {'AL' if f['sd1'] > 0 else 'SAT'})")
    for x in ev["cross"]:
        a, b = x["a"], x["b"]
        cons_lines.append(f"{x['sym']}: {BOT_TR[a['bot']]} {tsd(a['t']):%H:%M} {'AL' if a['sd'] > 0 else 'SAT'} ↔ {BOT_TR[b['bot']]} {tsd(b['t']):%H:%M} {'AL' if b['sd'] > 0 else 'SAT'}" + lead_txt(sc_days, day, a, b))
    for d in ev["drift"]:
        cons_lines.append(f"{d['sym']}: {BOT_TR[d['bot']]} {PLAN_TR[d['side']]} giriş seviyesi gün içinde {fmt(d['lo'], d['sym'])}–{fmt(d['hi'], d['sym'])} arasında kaydı")
    out = {}
    for ch in CH_ORDER:
        bl = by_ch.get(ch)
        if not bl:
            continue
        head = f"🧾 Gün sonu tutarlılık analizi – {day:%d.%m.%Y} (gün sonu fiyatı: " + (f"{end:%H:%M} TSİ" if end.date() == day else "24:00 TSİ") + ")"
        L = [head]
        if recon:
            L.append("⚠️ YENİDEN ÜRETİLDİ: günlükte bu günün kaydı yok; sabah/forexbot seviyeleri o günün 09:30/10:00 verisiyle aynı kodla yeniden hesaplandı. Gerçek bot mesajı değildir.")
        else:
            L.append(f"Kaynak: botların gün içi kayıtları ({sum(C[b].get('calls', 0) for b in bl)} çağrı).")
        dxy_recs = [r for r in recs if r.get("dxy") and r["bot"] in bl]
        if dxy_recs:
            d = dxy_recs[-1]["dxy"]
            rsi = "veri yok" if d.get("rsi") is None else num_tr(d["rsi"], 1)
            L.append(f"DXY (son kayıt): {num_tr(d['px'], 2)} ({pct_s(d['chg'])}), {d.get('state') or 'veri yok'}, RSI {rsi}.")
        for b in bl:
            L.append("")
            L += bot_section(b, ev, detail, ev["end_px"], C)
        mine = [l for l, x in zip(cons_lines, [None] * len(cons_lines))]
        bl_names = {BOT_TR[b] for b in bl}
        mine = [l for l in cons_lines if any(n in l for n in bl_names)]
        L.append("")
        L.append("Tutarlılık: " + (f"{len(mine)} bulgu" if mine else "gün içinde dönüş veya çelişki yok ✔"))
        L += ["- " + l for l in mine[:5]]
        t7, n7 = rolling(sc_days, day, 7); t30, n30 = rolling(sc_days, day, 30)
        for b in bl:
            L.append(sb_line(t7, n7, b, f"7g {BOT_TR[b]}"))
            L.append(sb_line(t30, n30, b, f"30g {BOT_TR[b]}"))
        if led_st is not None:       # sanal işlem defteri + karne satırları (hata verirse gün sonu mesajı yine gider)
            try:
                import masa_karne as K
                L += [""] + K.daily_lines(day, bl, sc_days, led_st)
            except Exception as ex:
                M.log("karne/defter satırı " + type(ex).__name__ + " " + str(ex)[:80], "tutarlilik")
        partA = "\n".join(L)
        B = [f"🧭 YÖN İSABETİ – {day:%d.%m.%Y} (sinyal sonrası fiyat: ilk 4 saat ve gün sonu; olası nedenler kod tahminidir, kesin neden değildir)"]
        for b in bl:
            B.append("")
            B += yon_section(b, ev, sc_days, day)
        partB = "\n".join(B)
        facts = partA + "\n\n" + partB
        com = None
        if not no_llm:
            try:
                r = M.llm(TUT_SYSTEM, "Aşağıdaki gün sonu değerlendirmesine dayanarak tek paragraf 'Kanaatimce:' yaz.\n\nVERİ:\n" + facts, facts, max_tokens=250)
                com = r[0].strip() if r else None
            except Exception as e:
                M.log("llm error " + type(e).__name__, "tutarlilik")
        if not com:
            com = fallback_comment(bl, C, mine)
        out[ch] = [partA, partB + "\n\n" + com]
    return out


def lead_txt(sc_days, day, a, b):
    """Çelişen iki botta 'öne çıkan görüş': son 30 gün gün sonu yön isabeti en yüksek bot (masa_karne.lead_view). Hata verirse boş döner."""
    try:
        import masa_karne as K
        bot, acc, n, note = K.lead_view(sc_days, day, a["bot"], b["bot"])
        if not bot:
            return f" → öne çıkan görüş belirlenemedi ({note})"
        e = a if a["bot"] == bot else b
        return f" → öne çıkan görüş: {BOT_TR[bot]} {'AL' if e['sd'] > 0 else 'SAT'} (30g yön isabeti %{acc:.0f}, n={n}; {note})"
    except Exception as ex:
        M.log("lead_txt " + type(ex).__name__, "tutarlilik")
        return ""


def fallback_comment(bl, C, cons):
    g = lambda k: sum(C[b].get(k, 0) for b in bl)
    parts = [f"yön çağrılarında {g('dir_ok')} doğru, {g('dir_bad')} yanlış"]
    if g("p_fill"):
        parts.append(f"dolan {g('p_fill')} planda TP1 önce {g('p_tp1')}, SL önce {g('p_sl')}")
    if g("brk_n"):
        parts.append(f"kırılımların {g('brk_held')}/{g('brk_n')} tanesi gün sonunda tuttu")
    s = "Kanaatimce: " + "; ".join(parts) + "."
    s += f" Tutarlılıkta {len(cons)} bulgu var." if cons else " Gün içinde tutarlılık bozulmadı."
    return s + " (Yapay zekâ yorumu alınamadı; kod özeti.)"


# ------------------------------------------------------------------ send
def send(text, ch, dry, note=True):
    if ch in ("main", "levels"):
        return M.tg_send(text, ch, dry=dry, note=note)
    # saatlik: same target as saatlik_rapor.py (TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID); skipped when not configured
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if dry:
        print(f"----- DRY-RUN (saatlik rapor kanalı, chat {'TELEGRAM_CHAT_ID' if chat else 'TANIMSIZ'}, {len(text)} karakter) -----\n{text}\n-----", flush=True)
        return True
    if not tok or not chat:
        M.log("saatlik channel not configured (TELEGRAM_CHAT_ID); nothing sent", "tutarlilik"); return False
    import urllib.parse, urllib.request
    ok = True
    text = _analiz_ekleri(text)
    for i in range(0, len(text), 4000):
        for _hedef in _rutin_hedefler(chat):
            _p = {"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"}
            _p.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
            body = urllib.parse.urlencode(_p).encode()
            try:
                r = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body), timeout=30).read().decode())
                ok = ok and bool(r.get("ok"))
            except Exception as e:
                M.log("telegram error: " + M.redact(type(e).__name__ + " " + str(e))[:150], "tutarlilik"); ok = False
    return ok


# ------------------------------------------------------------------ self test (ağ yok)
def selftest():
    B = lambda o, h, l, c: {"t": 0, "o": o, "h": h, "l": l, "c": c}
    long_p = {"zone": [95, 100], "entry": 100, "sl": 90, "tp1": 110, "tp2": 120}
    short_p = {"zone": [100, 105], "entry": 100, "sl": 110, "tp1": 90, "tp2": 80}
    T = [("long TP2", sim_plan("long", long_p, 105, 5, [B(105, 106, 99, 101), B(101, 112, 100, 111), B(111, 121, 110, 120)]), "TP2"),
         ("long TP1 then SL", sim_plan("long", long_p, 105, 5, [B(105, 106, 99, 101), B(101, 112, 100, 111), B(111, 111, 89, 90)]), "TP1"),
         ("long SL first", sim_plan("long", long_p, 105, 5, [B(105, 106, 99, 101), B(101, 102, 89, 90)]), "SL"),
         ("same bar TP1+SL -> SL ambiguous", sim_plan("long", long_p, 105, 5, [B(105, 106, 99, 101), B(101, 112, 89, 100)]), "SL"),
         ("never touched", sim_plan("long", long_p, 105, 5, [B(105, 108, 101, 104)]), "dolmadı"),
         ("short filled open", sim_plan("short", short_p, 95, 5, [B(95, 101, 94, 99)]), "açık"),
         ("short TP1", sim_plan("short", short_p, 95, 5, [B(95, 101, 94, 99), B(99, 100, 89, 90)]), "TP1"),
         ("already beyond SL", sim_plan("long", long_p, 85, 5, [B(85, 86, 84, 85)]), "geçersiz")]
    bad = 0
    for name, r, want in T:
        ok = r["outcome"] == want; bad += not ok
        print(("OK  " if ok else "FAIL"), name, r["outcome"], "touched" if r["touched"] else "", r["wick"])
    c1 = {"symbol": "X", "act": "AL", "wait_side": None, "dir": "boğa", "last": 100, "atr": 10, "long": None, "short": None}
    e = eval_call(c1, [], 90); print("OK  " if e["dir"] == "yanlış" else "FAIL", "AL then -10 -> yanlış"); bad += e["dir"] != "yanlış"
    ev = [{"t": 0, "bot": "sabah", "sym": "X", "sd": 1, "c": c1}, {"t": 3600, "bot": "forexbot", "sym": "X", "sd": -1, "c": c1},
          {"t": 7200, "bot": "forexbot", "sym": "X", "sd": 1, "c": c1}]
    fl, cr, dr = consistency(ev); ok = len(fl) == 1 and len(cr) >= 1
    print("OK  " if ok else "FAIL", f"flips={len(fl)} cross={len(cr)}"); bad += not ok
    # Yön isabeti: 4s doğru, gün sonu yanlış; BEKLE'de kaçırılan hareket
    Bt = lambda t, o, h, l, c: {"t": t, "o": o, "h": h, "l": l, "c": c}
    bars = [Bt(0, 100, 102, 99, 101), Bt(14000, 101, 106, 100, 105), Bt(18000, 105, 105, 88, 90)]
    e = eval_call(c1, bars, 90, ts=0, step=300, end_ep=19000)
    ok = e["h4"] and e["h4"]["dir"] == "doğru" and e["day_dir"] == "yanlış"
    print("OK  " if ok else "FAIL", "4s doğru / gün sonu yanlış:", e["h4"] and e["h4"]["dir"], e["day_dir"]); bad += not ok
    e = eval_call(c1, bars, 90, ts=0, step=300, end_ep=10000)
    ok = e["h4"] is None; print("OK  " if ok else "FAIL", "4s dolmadıysa None"); bad += not ok
    c2 = dict(c1, act="BEKLE", dir="yatay", wait_side=None)
    e = eval_call(c2, bars, 101, ts=0, step=300, end_ep=19000)
    ok = e["missed"] and e["missed"]["dir"] == "aşağı" and e["h4"]["dir"] is None
    print("OK  " if ok else "FAIL", "BEKLE kaçırılan hareket:", e["missed"]); bad += not ok
    ok = verdict(5, 1, 1.5) == "doğru" and verdict(-5, 1, 1.5) == "yanlış" and verdict(1, 1, 1.5) == "nötr" and verdict(5, 0, 1) is None
    print("OK  " if ok else "FAIL", "verdict"); bad += not ok
    cy = {"symbol": "X", "act": "YÖN", "wait_side": None, "dir": "ayı", "last": 100, "atr": 10, "long": None, "short": None, "karar": "YÖN AŞAĞI (orta)"}
    e = eval_call(cy, [], 90)
    ok = sig_dir(cy) == -1 and e["dir"] == "doğru" and sig_label(cy) == "YÖN AŞAĞI" and "yon" in BOT_TR
    print("OK  " if ok else "FAIL", "beklenen yön notu (act=YÖN) değerlendirmesi"); bad += not ok
    ok = lead_txt({"2026-11-18": {"sabah": {"dir_ok": 1, "dir_bad": 5}, "forexbot": {"dir_ok": 8, "dir_bad": 2}}}, datetime(2026, 11, 18).date(),
                  {"bot": "sabah", "sd": 1}, {"bot": "forexbot", "sd": -1}).startswith(" → öne çıkan görüş: Forexbot SAT")
    print("OK  " if ok else "FAIL", "çelişkide öne çıkan görüş: 30g yön isabeti yüksek bot"); bad += not ok
    return 1 if bad else 0


# ------------------------------------------------------------------ main
def main(argv):
    if "--selftest" in argv:
        return selftest()
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"
    force = "--force" in argv
    n = M.now(); day = n.date()
    if "--date" in argv:
        day = datetime.strptime(argv[argv.index("--date") + 1], "%Y-%m-%d").date()
    end = n if day == n.date() else datetime(day.year, day.month, day.day, tzinfo=M.TZ) + timedelta(days=1)
    recs = load_records(day, include_dry="--include-dry" in argv)
    recon = False
    if "--reconstruct" in argv and day.weekday() < 5:
        have = {r["bot"] for r in recs}
        add = [r for r in reconstruct(day) if r["bot"] not in have]
        if add:
            recon = True; recs = sorted(recs + add, key=lambda r: r["_t"])
    recs = [r for r in recs if r["calls"] and r["_t"] < end]
    if not recs:
        M.log(f"{day}: günlükte kayıt yok; atlandı", "tutarlilik")
        print(f"{day}: günlükte kayıt yok (journal.jsonl); gönderilecek bir şey yok.")
        return 0
    ev = evaluate_day(day, recs, end)
    led_st = None
    try:       # sanal işlem defteri (paper trading, emir YOK): günü yeniden hesaplayıp state/sanal_defter.json'a yazar (dry-run: .dry.json)
        import masa_defter as D
        D.update_day(day, recs, ev, end, dry=dry, recon=recon)
        led_st = D.load(dry)
    except Exception as ex:
        M.log("sanal defter hatası " + type(ex).__name__ + " " + str(ex)[:100], "tutarlilik")
    sc = M.load_json(SC_PATH, {"days": {}, "sent": {}})
    sc.setdefault("days", {}); sc.setdefault("sent", {})
    if not recon:   # reconstructed days never enter the real scoreboard
        sc["days"][f"{day}"] = ev["C"]
    if "--no-send" in argv:   # geriye dönük skor güncellemesi: değerlendirir, skor dosyasını yazar, HİÇBİR ŞEY göndermez
        if not dry and not recon:
            M.save_json(SC_PATH, sc)
        M.log(f"{day} rescored (no-send) bots={sorted(ev['C'])}", "tutarlilik")
        print(f"{day}: skor güncellendi (gönderim yok): " + ", ".join(f"{b} yön {c.get('dir_ok', 0)}✔/{c.get('dir_bad', 0)}✘" for b, c in sorted(ev['C'].items())))
        return 0
    # dry-run: scoreboard is read from the real file but written to tutarlilik.dry.json
    msgs = build_messages(day, recs, ev, sc["days"] if not recon else {**sc["days"], f"{day}": ev["C"]}, recon, end, no_llm="--no-llm" in argv, led_st=led_st)
    if "--json" in argv:
        print(json.dumps(ev["C"], ensure_ascii=False, indent=1))
    ok_all = True
    for ch, parts in msgs.items():
        done = sc["sent"].setdefault(f"{day}", [])
        if not dry and not force and ch in done:
            M.log(f"{day} {ch} already sent; skipped", "tutarlilik"); continue
        ok = True
        for i, text in enumerate(parts):
            ok = send(text, ch, dry, note=(i == len(parts) - 1)) and ok
        if ok and not dry and ch not in done:
            done.append(ch)
        ok_all = ok_all and ok
    keep = sorted(sc["days"])[-KEEP_DAYS:]
    sc["days"] = {k: sc["days"][k] for k in keep}; sc["sent"] = {k: v for k, v in sc["sent"].items() if k in sc["days"] or k == f"{day}"}
    if dry or recon:
        M.save_json(SC_PATH.replace(".json", ".dry.json"), sc)
    else:
        M.save_json(SC_PATH, sc); prune_journal()
    M.log(f"{day} evaluated bots={sorted(ev['C'])} channels={list(msgs)} ok={ok_all} dry={dry} recon={recon}", "tutarlilik")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


def _rutin_hedefler(chat):
    """Zamanlanmis rutin analiz hedefleri: ForexBot -> Islem Analizi + General; diger -> [{}]. (telegram_konular.rutin_hedefler)"""
    try:
        import telegram_konular as _TK
        return _TK.rutin_hedefler(chat)
    except Exception:
        return [{}]


def _analiz_ekleri(metin):
    """Takvim veri gunu etiketi + ABD 10Y satiri; hata olursa metin aynen."""
    try:
        import telegram_konular as _TK
        metin = _TK.etiketle(metin)
    except Exception:
        pass
    try:
        import us10y as _U
        metin = _U.ekle(metin)
    except Exception:
        pass
    return metin
