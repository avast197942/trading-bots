"""HAFTALIK BOT KARNESİ + günlük 'karne' satırları + 'öne çıkan görüş' (PC, ücretsiz; yapay zekâ YOK, tüm rakamlar kodla).
Girdi: state/tutarlilik.json (günlük skor: yön isabeti gün sonu / ilk 4 saat, plan TP1/SL sayıları) ve state/sanal_defter.json (sanal işlemler).
Çıktı: her botun kendi kanalına (ana grup: sabah/hareket/veri/beklenen yön; forexbot kanalı: forexbot; saatlik kanalı: saatlik) haftalık karne:
  yön isabeti (gün sonu + ilk 4 saat), TP/SL isabeti, sinyal sayısı, sanal K/Z (R), en iyi ve en zayıf bot.
En iyi/en zayıf ölçütü: gün sonu yön isabeti (nötr hariç, en az MIN_N çağrı); eşitlikte sanal net R. Yetersiz veri varsa belirtilir.
Öne çıkan görüş: botlar aynı enstrümanda çelişince son 30 gün gün sonu yön isabeti en yüksek botun görüşü (en az MIN_N çağrı).
Görev: cuma 23:30 TSİ (23:15 günlük analizden sonra); PC geç açılırsa cumartesi 02:00'ye kadar yakalar, hafta başına bir kez.
Kullanım: masa_karne.py [--dry-run] [--date YYYY-MM-DD] [--force] [--selftest]   (dry-run: hiçbir şey göndermez, *.dry.json okur/yazmaz)"""
import sys, os
from datetime import datetime, timedelta
import masa_lib as M
import masa_defter as D

MIN_N = 5
BOT_CH = {"sabah": "main", "yon": "main", "move": "main", "data": "main", "forexbot": "levels", "saatlik": "saatlik"}
KARNE_PATH = os.path.join(M.STATE_DIR, "karne.json")
MON = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def _T():
    import masa_tutarlilik as T
    return T


def week_window(day):
    return day - timedelta(days=day.weekday()), day


def agg(sc_days, d0, d1):
    tot = {}
    for d, bots in sc_days.items():
        dd = datetime.strptime(d, "%Y-%m-%d").date()
        if d0 <= dd <= d1:
            for b, c in bots.items():
                t = tot.setdefault(b, {})
                for k, v in c.items():
                    t[k] = t.get(k, 0) + v
    return tot


def dir_acc(c):
    ok, bad = c.get("dir_ok", 0), c.get("dir_bad", 0)
    return (ok / (ok + bad) * 100 if ok + bad else None), ok + bad


def pct(x):
    return "veri yok" if x is None else f"%{x:.0f}"


def lead_view(sc_days, day, a, b, n=30):
    """İki bot çelişince öne çıkan: son n günde gün sonu yön isabeti yüksek olan (her ikisinin de en az MIN_N çağrısı varsa; yalnız biri
    yeterliyse o). -> (bot, acc, nobs, note) ; kimse yeterli değilse (None, None, None, 'veri yetersiz')."""
    tot = agg(sc_days, day - timedelta(days=n - 1), day)
    st = {}
    for bot in (a, b):
        acc, k = dir_acc(tot.get(bot, {}))
        st[bot] = (acc, k)
    ok = [bt for bt in (a, b) if st[bt][0] is not None and st[bt][1] >= MIN_N]
    if not ok:
        return None, None, None, "yeterli geçmiş veri yok"
    best = sorted(ok, key=lambda bt: (-st[bt][0], -st[bt][1]))[0]
    if len(ok) == 1:
        return best, st[best][0], st[best][1], "diğer botun verisi yetersiz"
    other = a if best == b else b
    return best, st[best][0], st[best][1], f"{_T().BOT_TR[other]} %{st[other][0]:.0f}"


def led_for(led_st, d0, d1, bots=None):
    return D.trades_between(led_st, d0, d1, bots)


def bot_line(bot, c, trades):
    T = _T()
    acc, n = dir_acc(c)
    ok, bad = c.get("dir_ok", 0), c.get("dir_bad", 0)
    calls = ok + bad + c.get("dir_flat", 0)
    parts = [f"yön çağrısı {calls}" + (f" (yatay/BEKLE {c['wait_n']})" if c.get("wait_n") else "")]
    parts.append(f"gün sonu yön {pct(acc)} ({ok}✔/{bad}✘)" if n else "gün sonu yön: veri yok")
    h_ok, h_bad = c.get("d4_ok", 0), c.get("d4_bad", 0)
    parts.append(f"ilk 4 saat {pct(h_ok / (h_ok + h_bad) * 100 if h_ok + h_bad else None)} ({h_ok}✔/{h_bad}✘)" if h_ok + h_bad else "ilk 4 saat: veri yok")
    if c.get("p_fill"):
        parts.append(f"plan: dolan {c['p_fill']}, TP1 önce {c.get('p_tp1', 0)}, SL önce {c.get('p_sl', 0)}")
    elif c.get("plans"):
        parts.append(f"plan {c['plans']}, dolan 0")
    cl = D.closed(trades)
    if cl:
        s = D.summarize(trades)
        parts.append(f"sanal: {s['closed']} işlem, {D.rfmt(s['total_r'])}, kazanma {pct(s['win_rate'])}")
    else:
        parts.append("sanal: işlem yok")
    return f"▪ {T.BOT_TR[bot]}: " + " · ".join(parts)


def ranking(tot, led_trades_by_bot):
    q = []
    for bot, c in tot.items():
        acc, n = dir_acc(c)
        if acc is not None and n >= MIN_N:
            r = sum(t["r"] for t in D.closed(led_trades_by_bot.get(bot, [])))
            q.append((bot, acc, n, r))
    q.sort(key=lambda x: (-x[1], -x[3], -x[2]))
    return q


def best_worst_line(q):
    T = _T()
    if not q:
        return f"🏆 En iyi / ⚠️ en zayıf bot: en az {MIN_N} yön çağrısı olan bot yok, bu hafta belirlenemedi."
    f = lambda x: f"{T.BOT_TR[x[0]]} (yön %{x[1]:.0f}, n={x[2]}, sanal {D.rfmt(x[3])})"
    s = "🏆 En iyi bot: " + f(q[0])
    if len(q) >= 2:
        s += " · ⚠️ En zayıf: " + f(q[-1])
    else:
        s += f" · en zayıf için yeterli veri yok (yalnız bir bot ≥{MIN_N} çağrı)"
    return s


def by_bot(trades):
    d = {}
    for t in trades:
        d.setdefault(t["bot"], []).append(t)
    return d


def build_weekly(day, sc_days, led_st):
    """-> {channel: text} (kanaldaki botlar + genel en iyi/zayıf)."""
    T = _T()
    d0, d1 = week_window(day)
    tot = agg(sc_days, d0, d1)
    trades = led_for(led_st, d0, d1)
    tb = by_bot(trades)
    q = ranking(tot, tb)
    ndays = len({d for d in sc_days if d0 <= datetime.strptime(d, "%Y-%m-%d").date() <= d1})
    lead = None
    tot30 = agg(sc_days, day - timedelta(days=29), day)
    qq = [(b, ) + dir_acc(c) for b, c in tot30.items() if dir_acc(c)[0] is not None and dir_acc(c)[1] >= MIN_N]
    qq.sort(key=lambda x: (-x[1], -x[2]))
    if qq:
        lead = f"Çelişkide öne çıkan görüş (son 30 gün gün sonu yön isabeti en yüksek bot): {T.BOT_TR[qq[0][0]]} %{qq[0][1]:.0f} (n={qq[0][2]})"
    out = {}
    for ch in T.CH_ORDER:
        bl = [b for b in T.BOT_ORDER if BOT_CH.get(b) == ch and b in tot]
        if not bl:
            continue
        L = [f"📊 HAFTALIK BOT KARNESİ – {d0:%d.%m}–{d1:%d.%m.%Y} ({MON[d0.weekday()]}–{MON[d1.weekday()]}, {ndays} gün veri)"]
        L.append(f"Kanal: {T.CH_TR[ch]}")
        L.append("")
        for b in bl:
            L.append(bot_line(b, tot[b], tb.get(b, [])))
        L.append("")
        mine = [t for t in trades if t["bot"] in bl]
        s = D.summarize(mine)
        if s["closed"]:
            oc = s["oc"]
            L.append(f"📒 Sanal defter (bu kanaldaki botlar): sinyal {s['signals']}, dolan {s['filled']}, dolmayan/iptal {s['unfilled']} · toplam {D.rfmt(s['total_r'], True)}, "
                     f"kazanma {pct(s['win_rate'])} ({s['wins']}/{s['closed']}), ort. {D.rfmt(s['avg_r'])}, maks. düşüş {D.rfmt(-s['max_dd_r']) if s['max_dd_r'] else '0,00R'} · "
                     f"TP {oc.get('TP', 0)}, SL {oc.get('SL', 0)}, başa baş {oc.get('BE', 0)}, gün sonu {oc.get('GS', 0)}")
        else:
            L.append(f"📒 Sanal defter (bu kanaldaki botlar): sinyal {s['signals']}, dolan 0 → bu hafta sanal işlem açılmadı.")
        L.append(best_worst_line(q))
        if lead:
            L.append(lead)
        L.append("Not: sanal hesap 10.000 USD, işlem başı %1 risk (1R=100 USD); yalnızca basit spread varsayımı (XAUUSD 0,35 USD, US100 1,5 puan, EURUSD 0,00012, BTC 30 USD), komisyon/kayma yok; "
                 "borsaya gerçek emir gitmez. Sıralama gün sonu yön isabetine göre; az veriyle yanıltıcı olabilir.")
        out[ch] = "\n".join(L)
    return out


def daily_lines(day, bl, sc_days, led_st):
    """23:15 mesajı için kısa 'sanal defter' ve 'karne' satırları (bu kanaldaki botlar)."""
    T = _T()
    out = []
    today = [t for t in led_for(led_st, day, day) if t["bot"] in bl]
    s = D.summarize(today)
    if s["signals"] == 0:
        out.append("📒 Sanal defter (sanal 10.000 USD, işlem başı %1 risk): bugün sanal işlem sinyali yok.")
    else:
        oc = s["oc"]
        out.append(f"📒 Sanal defter (sanal 10.000 USD, işlem başı %1 risk): sinyal {s['signals']}, dolan {s['filled']}, dolmayan/iptal {s['unfilled']}"
                   + (f" · kapanan {s['closed']} (TP {oc.get('TP', 0)}, SL {oc.get('SL', 0)}, başa baş {oc.get('BE', 0)}, gün sonu kapanış {oc.get('GS', 0)}) · günün sonucu {D.rfmt(s['total_r'], True)} net" if s["closed"] else " · açılan işlem yok"))
    d0, d1 = week_window(day)
    tot = agg(sc_days, d0, d1)
    bits = []
    for b in bl:
        acc, n = dir_acc(tot.get(b, {}))
        bits.append(f"{T.BOT_TR[b]} {pct(acc)}" + (f" (n={n})" if n else ""))
    wk = D.summarize(led_for(led_st, d0, d1, set(bl)))
    out.append(f"🏅 Karne ({MON[d0.weekday()]}–bugün, gün sonu yön isabeti): " + " · ".join(bits) + (f" | sanal hafta {D.rfmt(wk['total_r'])} ({wk['closed']} işlem)" if wk["closed"] else " | sanal hafta: işlem yok") + ". Haftalık karne cuma 23:30'da.")
    return out


# ------------------------------------------------------------------ main
def _wk_key(day):
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def main(argv):
    if "--selftest" in argv:
        return selftest()
    T = _T()
    dry = "--dry-run" in argv
    force = "--force" in argv
    n = M.now(); day = n.date()
    if "--date" in argv:
        day = datetime.strptime(argv[argv.index("--date") + 1], "%Y-%m-%d").date()
    elif not dry and not force:
        if not ((n.weekday() == 4 and n.hour >= 23) or (n.weekday() == 5 and n.hour < 2)):
            return 0                                   # yalnız cuma 23:00 sonrası (veya geç açılan PC: cumartesi 02:00'ye kadar)
        if n.weekday() == 5:
            day = day - timedelta(days=1)
    sc = M.load_json(T.SC_PATH.replace(".json", ".dry.json") if dry and os.path.exists(T.SC_PATH.replace(".json", ".dry.json")) else T.SC_PATH, {"days": {}})
    led = D.load(dry)
    if not sc.get("days"):
        M.log("karne: skor verisi yok; atlandı", "karne"); print("skor verisi yok"); return 0
    msgs = build_weekly(day, sc["days"], led)
    st = M.load_json(KARNE_PATH, {"sent": {}})
    key = _wk_key(day)
    done = st["sent"].setdefault(key, [])
    ok_all = True
    for ch, text in msgs.items():
        if not dry and not force and ch in done:
            M.log(f"karne {key} {ch} zaten gönderildi", "karne"); continue
        ok = T.send(text, ch, dry, note=True)
        if ok and not dry and ch not in done:
            done.append(ch)
        ok_all = ok_all and ok
    if not dry:
        st["sent"] = dict(sorted(st["sent"].items())[-12:]); M.save_json(KARNE_PATH, st)
    M.log(f"karne {key} kanallar={list(msgs)} ok={ok_all} dry={dry}", "karne")
    return 0 if ok_all else 1


def selftest():
    bad = 0
    def chk(name, ok):
        nonlocal bad
        print(("OK  " if ok else "FAIL"), name); bad += (not ok)
    day = datetime(2026, 11, 20).date()
    sc = {"2026-11-18": {"forexbot": {"dir_ok": 12, "dir_bad": 4, "d4_ok": 8, "d4_bad": 1, "calls": 24}, "sabah": {"dir_ok": 1, "dir_bad": 3},
                         "saatlik": {"dir_ok": 16, "dir_bad": 7}},
          "2026-11-19": {"forexbot": {"dir_ok": 2, "dir_bad": 2}, "sabah": {"dir_ok": 3, "dir_bad": 1}}}
    b, acc, n, note = lead_view(sc, day, "forexbot", "sabah")
    chk("öne çıkan görüş: forexbot (14/20=%70) > sabah (4/8=%50)", b == "forexbot" and abs(acc - 70) < 1e-9 and n == 20)
    b, acc, n, note = lead_view(sc, day, "move", "data")
    chk("veri yoksa öne çıkan yok", b is None)
    b, *_ = lead_view(sc, day, "move", "sabah")
    chk("yalnız biri yeterliyse o", b == "sabah")
    tot = agg(sc, *week_window(day))
    q = ranking(tot, {})
    chk("sıralama: saatlik (%70) / forexbot %70→ n büyük olan? en iyi ≥ en zayıf", len(q) == 3 and q[0][1] >= q[-1][1] and q[-1][0] == "sabah")
    trade = lambda bot, r: {"bot": bot, "status": "kapandı", "r": r, "outcome": "TP1" if r > 0 else "SL", "t_sig": 1, "exit_t": 2, "day": "2026-11-18", "sym": "X", "status": "kapandı"}
    txt = build_weekly(day, sc, {"days": {"2026-11-18": {"trades": [trade("forexbot", 1.0), trade("forexbot", -1.0), trade("sabah", 0.5)]}}})
    chk("haftalık mesaj: her kanal + en iyi/zayıf + sanal satırı", set(txt) == {"main", "levels", "saatlik"} and all("En iyi bot" in t for t in txt.values()) and "Sanal defter" in txt["levels"])
    print(txt["levels"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
