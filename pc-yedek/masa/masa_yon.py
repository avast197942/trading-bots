"""Beklenen yön notu (ana grup -1002497758371, MAIN_TELEGRAM_BOT_TOKEN): her sabah 10:00 TSİ, kısa. Ücretsiz, LLM YOK (tüm rakam ve yargılar koddan).
Yön tayini = oylama: EMA20/50, SMA50/200, RSI, MACD, yapı (HH-HL/LH-LL), PA (dünkü mum), SMT, Fib 0,5, DXY (ters ilişkili semboller),
GÜNLÜK pivot/PDH-PDL ve HAFTALIK pivot/PWH-PWL konumu (kırılım ±2, pivot ±1, destek/dirence yakınlık ±1). Gann ve Fib seviyeleri oylamaya Fib 0,5 ile girer.
Çıktı: "<SEMBOL> <fiyat>: Beklenti yukarı/aşağı yöndedir (zayıf|orta|güçlü)" | yatay/kararsız; 2-3 gerekçe; günlük D/R + haftalık D/R.
Sabah listesiyle (masa_sabah, ~09:00, aynı kanal) çelişmez: sabah listesinin 'bias'ı ile zıt çıkan yön YATAY/KARARSIZ'a çekilir.
Hafta sonu: yalnız BTC (7/24 açık), DXY satırı 'kapalı'. Günde bir kez; 10:00-10:59 penceresinde (PC geç açılırsa yakalar).
Kullanım: masa_yon.py [--dry-run] [--force]   (--dry-run: yazdır, gönderme, state yazma)"""
import sys
import masa_lib as M, masa_report as R, masa_ind as I
from masa_lib import fmt, num_tr, pct_s

DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
NEAR_ATR = 0.3          # destek/dirence bu kadar ATR yakınsa 'seviyede' sayılır
T_YON, T_ORTA, T_GUCLU = 4, 8, 13   # |skor| eşikleri (en fazla 21)


def _levels(r):
    last = r["last"]; pv = r["pivot"]
    daily = {"PDH": r["pdh"], "PDL": r["pdl"], **{k: pv[k] for k in ("P", "R1", "R2", "S1", "S2")}}
    weekly = {}
    for px, nm in r["zones"]["all_pools"]:
        if any(t in nm for t in ("PW", "CW")):
            weekly[nm] = px
    if r.get("pivot_w"):
        w = r["pivot_w"]
        weekly.update({"wP": w["P"], "wR1": w["R1"], "wR2": w["R2"], "wS1": w["S1"], "wS2": w["S2"]})
    return daily, weekly


def _near(levels, last):
    sup = max(((v, k) for k, v in levels.items() if v < last), default=None)
    res = min(((v, k) for k, v in levels.items() if v > last), default=None)
    return sup, res


def votes(r, dxy, weekend):
    """-> list of (weight, kategori, metin). Pozitif = yukarı, negatif = aşağı. Rakamlar r'den (kod)."""
    sym, last, atr = r["symbol"], r["last"], r["atr"]
    V = []
    ema = (1 if last > r["ema20"] else -1) + (1 if last > r["ema50"] else -1) + (1 if r["ema20"] > r["ema50"] else -1)
    V.append((ema, "ema", "EMA20/50 " + ("üstünde" if ema > 0 else "altında") if abs(ema) >= 2 else "EMA20/50 karışık"))
    if r.get("sma50"):
        V.append((1 if last > r["sma50"] else -1, "sma", "SMA50 " + ("üstü" if last > r["sma50"] else "altı")))
    if r.get("sma200"):
        V.append((1 if last > r["sma200"] else -1, "sma", "SMA200 " + ("üstü" if last > r["sma200"] else "altı")))
    if r.get("rsi") is not None:
        w = 1 if r["rsi"] > 55 else -1 if r["rsi"] < 45 else 0
        V.append((w, "rsi", f"RSI {num_tr(r['rsi'], 1)}"))
    if r.get("macd"):
        V.append((1 if r["macd"][2] > 0 else -1, "macd", "MACD " + ("pozitif" if r["macd"][2] > 0 else "negatif")))
    st = r["structure"]
    if st.startswith("yüks") or st.startswith("düş"):
        V.append((1 if st.startswith("yüks") else -1, "yapı", "yapı " + ("HH-HL" if st.startswith("yüks") else "LH-LL")))
    cd = r.get("candle") or ""
    if "boğa" in cd or "alt fitil" in cd:
        V.append((1, "pa", f"PA: dün {cd}"))
    elif "ayı" in cd or "üst fitil" in cd:
        V.append((-1, "pa", f"PA: dün {cd}"))
    for nm, (code, _) in (r.get("smt") or {}).items():
        if code in ("boğa", "ayı"):
            V.append((1 if code == "boğa" else -1, "smt", f"SMT {nm}: {code}"))
    fb = r["fib"]["lv"][0.5]
    V.append((1 if last > fb else -1, "fib", "Fib 0,5 " + ("üstü" if last > fb else "altı")))
    # ---- günlük + haftalık destek/direnç konumu
    daily, weekly = _levels(r)
    pv, pw = r["pivot"], r.get("pivot_w")
    V.append((1 if last > pv["P"] else -1, "gpiv", "günlük pivot " + ("üstü" if last > pv["P"] else "altı")))
    if last > r["pdh"]:
        V.append((2, "gkir", "günlük PDH üstüne kırılım"))
    elif last < r["pdl"]:
        V.append((-2, "gkir", "günlük PDL altına kırılım"))
    gs, gr = _near(daily, last)
    if gs and (last - gs[0]) <= NEAR_ATR * atr:
        V.append((1, "gdr", f"günlük desteğe yakın ({gs[1]})"))
    if gr and (gr[0] - last) <= NEAR_ATR * atr:
        V.append((-1, "gdr", f"günlük dirence yakın ({gr[1]})"))
    if pw:
        V.append((1 if last > pw["P"] else -1, "hpiv", "haftalık pivot " + ("üstü" if last > pw["P"] else "altı")))
    pwh = next((px for px, nm in r["zones"]["all_pools"] if "PWH" in nm), None)
    pwl = next((px for px, nm in r["zones"]["all_pools"] if "PWL" in nm), None)
    if pwh is not None and last > pwh:
        V.append((2, "hkir", "haftalık PWH üstüne kırılım"))
    elif pwl is not None and last < pwl:
        V.append((-2, "hkir", "haftalık PWL altına kırılım"))
    ws, wr = _near(weekly, last)
    if ws and (last - ws[0]) <= NEAR_ATR * atr:
        V.append((1, "hdr", f"haftalık desteğe yakın ({ws[1]})"))
    if wr and (wr[0] - last) <= NEAR_ATR * atr:
        V.append((-1, "hdr", f"haftalık dirence yakın ({wr[1]})"))
    # ---- DXY (ters ilişki; hafta sonu kapalı)
    if dxy and not weekend and sym in I.DXY_INVERSE:
        w = -2 if dxy.get("strong_up") else 2 if dxy.get("strong_down") else -1 if dxy["state"] == "güçleniyor" else 1 if dxy["state"] == "zayıflıyor" else 0
        if w:
            V.append((w, "dxy", f"DXY {dxy['state']}"))
    return V, (gs, gr), (ws, wr)


def judge(r, dxy, weekend):
    """-> dict(yon, guc, skor, nedenler, daily, weekly). Çelişki kuralı: sabah listesi bias'ı ile zıt yön -> YATAY/KARARSIZ."""
    V, dl, wl = votes(r, dxy, weekend)
    S = sum(w for w, _, _ in V)
    if S >= T_YON:
        yon = "YUKARI"
    elif S <= -T_YON:
        yon = "AŞAĞI"
    else:
        yon = "YATAY"
    conflict = (yon == "YUKARI" and r["bias"] == "ayı") or (yon == "AŞAĞI" and r["bias"] == "boğa")
    if conflict:
        yon = "YATAY"
    a = abs(S)
    guc = None if yon == "YATAY" else ("güçlü" if a >= T_GUCLU else "orta" if a >= T_ORTA else "zayıf")
    byw = sorted([v for v in V if v[0] != 0], key=lambda v: -abs(v[0]))
    if yon == "YATAY":
        up = [v for v in byw if v[0] > 0][:1]; dn = [v for v in byw if v[0] < 0][:1]
        why = [t + " ↑" for _, _, t in up] + [t + " ↓" for _, _, t in dn]
        if conflict:
            why.append("sabah listesi yönüyle çelişiyor")
    else:
        sg = 1 if yon == "YUKARI" else -1
        why = [t for w, _, t in byw if w * sg > 0][:3]
        # günlük/haftalık seviye konumu mutlaka gerekçede görünsün
        lvl = next((t for w, k, t in byw if w * sg > 0 and k in ("gkir", "hkir", "gpiv", "hpiv", "gdr", "hdr")), None)
        if lvl and lvl not in why:
            why = why[:2] + [lvl]
        opp = next((t for w, k, t in byw if w * sg < 0 and abs(w) >= 2), None)
        if opp:
            why.append("karşı sinyal: " + opp)
        rv = r.get("rsi")
        if rv is not None and ((yon == "AŞAĞI" and rv < 30) or (yon == "YUKARI" and rv > 70)):
            why.append("dikkat: RSI " + ("aşırı satım, tepki yükselişi olabilir" if yon == "AŞAĞI" else "aşırı alım, geri çekilme olabilir"))
    return {"yon": yon, "guc": guc, "skor": S, "nedenler": why, "daily": dl, "weekly": wl, "conflict": conflict, "votes": V}


def lvl_txt(pair, sym):
    sup, res = pair
    d = f"D {fmt(sup[0], sym)} ({sup[1]})" if sup else "D veri yok"
    r = f"R {fmt(res[0], sym)} ({res[1]})" if res else "R veri yok"
    return f"{d} / {r}"


def line(r, j):
    sym = r["symbol"]
    if j["yon"] == "YUKARI":
        head = f"Beklenti yukarı yöndedir ({j['guc']})"
    elif j["yon"] == "AŞAĞI":
        head = f"Beklenti aşağı yöndedir ({j['guc']})"
    else:
        head = "Beklenti yatay/kararsız yöndedir"
    return (f"▪ {sym} {fmt(r['last'], sym)} ({pct_s(r['chg_pct'])}): {head}. " + ", ".join(j["nedenler"]) + "."
            f"\n   Günlük {lvl_txt(j['daily'], sym)} | Haftalık {lvl_txt(j['weekly'], sym)}")


def dxy_text(dxy, weekend):
    if weekend:
        return "DXY: hafta sonu piyasa kapalı (Cuma kapanışı geçerli, yön oylamasına katılmadı)."
    if not dxy:
        return "DXY: veri yok (yön oylamasına katılmadı)."
    etki = {"güçleniyor": "dolar güçleniyor, XAUUSD/EURUSD/US100/BTC için baskı", "zayıflıyor": "dolar zayıflıyor, varlıklar için destek"}.get(dxy["state"], "dolar yatay, etkisi nötr")
    rsi = "veri yok" if dxy.get("rsi") is None else num_tr(dxy["rsi"], 1)
    return f"DXY {num_tr(dxy['px'], 2)} ({pct_s(dxy['chg'])}), {dxy['state']}, RSI {rsi}: {etki}."


LAST_CALLS = []     # son build()'in tutarlılık günlüğü çağrıları (yalnız gerçek gönderimden sonra yazılır)
DIR_BIAS = {"YUKARI": "boğa", "AŞAĞI": "ayı"}


def journal_call(sym, r, j):
    """Beklenen yön notunun gün sonu tutarlılık analizi için günlük kaydı (masa_tutarlilik: act='YÖN', SL/TP yok -> sanal deftere girmez)."""
    yon = j["yon"]
    return {"symbol": sym, "act": "YÖN", "wait_side": None, "karar": "YÖN " + yon + ("" if yon == "YATAY" else f" ({j['guc']})"),
            "dir": DIR_BIAS.get(yon, "yatay"), "last": r["last"], "atr": r.get("atr"), "chg_pct": round(r.get("chg_pct") or 0, 3),
            "score": j["skor"], "long": None, "short": None}


def build(n, weekend, log=M.log):
    LAST_CALLS.clear()
    syms = ("BTC",) if weekend else M.SYMS
    res, dxy = R.collect(syms, False, log=lambda m: log(m, "yon"))
    L = [f"🧭 BEKLENEN YÖN – {n:%d.%m.%Y} {DAYS[n.weekday()]} {n:%H:%M} TSİ", dxy_text(dxy, weekend)]
    ok = 0
    for s in syms:
        r = res[s]
        if "error" in r:
            L.append(f"▪ {s}: {r['error']}"); continue
        j = judge(r, dxy, weekend); L.append(line(r, j)); ok += 1
        try:
            LAST_CALLS.append(journal_call(s, r, j))
        except Exception as e:
            log("journal_call " + type(e).__name__, "yon")
        if "--debug" in sys.argv:
            print(f"[debug] {s} skor={j['skor']} bias={r['bias']} oylar=" + "; ".join(f"{w:+d} {t}" for w, _, t in j["votes"]))
    try:
        import masa_data as D
        grps = D.groups_for(n.date())
        if grps:
            L.append("📅 3★ bugün: " + " | ".join(f"{g['time']} {e['title']}" for g in grps for e in g["ev"])[:200] + " (veri öncesi yön değişebilir)")
    except Exception as e:
        log("calendar error " + type(e).__name__, "yon")
    L.append("Göstergeler: EMA/SMA, RSI, MACD, PA, SMT, Fib, pivot, günlük+haftalık destek-direnç, DXY. Teyit: 30 dk gövde kapanışı; günlük kapanış nihaidir.")
    return "\n".join(L), ok


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"; force = "--force" in argv
    n = M.now(); sp = M.os.path.join(M.STATE_DIR, "yon.json"); st = M.load_json(sp, {})
    day = f"{n:%Y-%m-%d}"
    if not dry and not force and (st.get("last") == day or n.hour != 10):
        return 0
    weekend = n.weekday() >= 5
    text, ok = build(n, weekend)
    if not ok:
        M.log("hiçbir enstrüman için veri yok; gönderilmedi", "yon")
        return 1
    sent = M.tg_send(text, "main", dry=dry)
    if sent and not dry:
        st["last"] = day; M.save_json(sp, st); M.log("sent beklenen yon", "yon")
        try:   # gün sonu tutarlılık analizi ve karne için kayıt (hata verirse not yine de gitmiştir)
            if LAST_CALLS:
                M.journal_append({"v": 1, "ts": n.isoformat(timespec="seconds"), "bot": "yon", "kind": "yon", "channel": "main", "src": "live",
                                  "data_day": False, "kanaat": "", "calls": list(LAST_CALLS)})
        except Exception as e:
            M.log("journal " + type(e).__name__, "yon")
    return 0 if sent else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
