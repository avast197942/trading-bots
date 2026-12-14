"""Ana Birlestirici (KA-20 / B+D). 15 dk'da bir (akis botlarindan ~5 dk sonra). Emir YOK.
Akis skorlari (FX/Emtia/Endeks/Kripto) + Baglam + Faiz botu + MEVCUT teknik analiz (masa_report.collect / masa_ind: pivot, Fibonacci,
PA/yapi, SMT, RSI, MACD, EMA/SMA, Gann, igne bolgeleri, DXY filtresi) -> yon + guven (YUKSEK/DUSUK).
Celiskide sinyal YINE verilir: '⚠️ Para akış yönüne aykırı' + gunluk/haftalik/aylik destek-direnc (en yakin seviyeler).
Risk: 3* veriden 15 dk once/30 dk sonra ve MB kararindan 30 dk sonra sinyal yok; gunluk sanal zarar siniri ve kayip serisinde dur;
rejim (risk-on/off) ve seans agirligi; 30 gun budama (akis_karne). Ilk 2 hafta KARNE-ONLY: mesaj yalniz kayit (ayar yayin_15dk).
Cikti: state\\akis_sinyal.json, state\\akis_journal.jsonl (sanal defter girdisi), state\\akis_son_mesaj.txt"""
import json, os, sys, time
from datetime import datetime, timedelta, timezone
import akis_lib as A, masa_lib as M, masa_ind as I, masa_report as R

SYMS = ("XAUUSD", "XAGUSD", "US100", "EURUSD", "GBPUSD", "USDJPY", "BTC", "ETH")
EXTRA_SRC = {"XAGUSD": ("yahoo", "SI=F"), "GBPUSD": ("yahoo", "GBPUSD=X"), "USDJPY": ("yahoo", "JPY=X"), "ETH": ("bars", "ETH")}
BOT_OF = {"XAUUSD": "akis_emtia", "XAGUSD": "akis_emtia", "US100": "akis_endeks", "EURUSD": "akis_fx", "GBPUSD": "akis_fx",
          "USDJPY": "akis_fx", "BTC": "akis_kripto", "ETH": "akis_kripto"}
RISKLI = ("US100", "BTC", "ETH")
JOURNAL = os.path.join(A.STATE, "akis_journal.jsonl")


def teknik(log):
    res, dxy = R.collect(M.SYMS, False, log=lambda m: A.log(m, "akis_birlestirici"))
    data_day = False
    for sym, (src, key) in EXTRA_SRC.items():
        try:
            d, live = (M.bars(key, "1d") if src == "bars" else M.yahoo(key, "1d", "2y"))
            r = I.analyze(sym, d, data_day, live, None)
            if "error" not in r:
                r["dxy"] = dxy
                R.karar_of(r)
            res[sym] = r
            res[sym]["_d"] = d
        except Exception as e:
            res[sym] = {"symbol": sym, "error": type(e).__name__}
    return res, dxy


def gunluk_bars(sym, r):
    if r.get("_d"):
        return r["_d"]
    try:
        return M.bars(sym, "1d")[0]
    except Exception:
        return None


def sr_seviyeleri(sym, d, last):
    """Gunluk/haftalik/aylik destek-direnc: pivotlar, PDH/PDL, PWH/PWL, PMH/PML, haftalik/aylik acilis."""
    lv = []
    if not d or len(d) < 40:
        return None, None, []
    prev = d[-2]
    p = I.pivots(prev["h"], prev["l"], prev["c"])
    lv += [(p[k], f"G-{k}") for k in ("S1", "S2", "R1", "R2", "P")]
    lv += [(prev["h"], "PDH"), (prev["l"], "PDL")]
    w = I.weekly(d)
    if len(w) >= 2:
        pw = I.pivots(w[-2]["h"], w[-2]["l"], w[-2]["c"])
        lv += [(pw[k], f"H-{k}") for k in ("S1", "R1", "P")] + [(w[-2]["h"], "PWH"), (w[-2]["l"], "PWL"), (w[-1]["o"], "Haftalık açılış")]
    m = I.monthly(d)
    if len(m) >= 2:
        pm = I.pivots(m[-2]["h"], m[-2]["l"], m[-2]["c"])
        lv += [(pm[k], f"A-{k}") for k in ("S1", "R1", "P")] + [(m[-2]["h"], "PMH"), (m[-2]["l"], "PML"), (m[-1]["o"], "Aylık açılış")]
    alt = sorted([x for x in lv if x[0] < last], key=lambda x: -x[0])
    ust = sorted([x for x in lv if x[0] > last], key=lambda x: x[0])
    return (alt[0] if alt else None), (ust[0] if ust else None), alt[:3] + ust[:3]


def defter_bugun():
    """Akis sanal defteri: bugunku kapanan islemler -> (toplam R, ust uste SL sayisi)."""
    st = A.oku("akis_defter.json", {"days": {}})
    tr = (st.get("days", {}).get(f"{M.now():%Y-%m-%d}") or {}).get("trades", [])
    cl = [t for t in tr if t.get("status") == "kapandı"]
    tot = sum(t.get("r", 0) for t in cl)
    seri = 0
    for t in sorted(cl, key=lambda t: t.get("exit_t") or 0, reverse=True):
        if t.get("outcome") == "SL":
            seri += 1
        else:
            break
    return tot, seri


def main():
    t0 = time.time(); a = A.ayar(); n = M.now()
    bots = {b: A.oku(f"{b}.json") for b in ("akis_fx", "akis_emtia", "akis_endeks", "akis_kripto")}
    taze = {b: (time.time() - v.get("epoch", 0) < 40 * 60) for b, v in bots.items()}
    bag = A.oku("akis_baglam.json"); faiz = A.oku("faiz.json")
    rejim = (bots["akis_endeks"].get("ek") or {}).get("rejim", "KARIŞIK")
    seans_ad, seans_w = A.seans(n)
    evs = A.takvim()
    res, dxy = teknik(A.log)
    budama = A.oku("akis_budama.json").get("budanan", {})
    gun_R, kayip = defter_bugun()
    dur = gun_R <= a["gunluk_zarar_R"] or kayip >= a["kayip_serisi"]
    onceki = A.oku("akis_sinyal.json").get("sinyal", {})
    dtk = A.oku("dunya_takvim_karar.json")   # 🌍 dunya_takvim.py (takvim ajanı) senaryo/oylama özeti: YALNIZ BİLGİ, karar mantığı değişmez
    dtk = dtk.get("sembol_ozet", {}) if time.time() - dtk.get("epoch", 0) < 26 * 3600 else {}
    out, calls, satir = {}, [], []
    for sym in SYMS:
        r = res.get(sym) or {}
        b = BOT_OF[sym]; fl = (bots[b].get("skor") or {}).get(sym)
        if "error" in r or not r:
            out[sym] = {"durum": "teknik veri yok"}; continue
        F = fl["skor"] if fl and taze[b] else 0
        Fw = F * seans_w.get(sym, 1.0)
        kar, neden = R.karar_of(r); act, wait = R._act(kar)
        T = 1 if (act == "AL" or wait == "AL") else -1 if (act == "SAT" or wait == "SAT") else 0
        d = gunluk_bars(sym, r); last = r["last"]
        sup, res_, yakin = sr_seviyeleri(sym, d, last)
        bg = (bag.get("egilim") or {}).get(sym, {})
        info = {"akis": F, "akis_seans": round(Fw, 2), "akis_neden": (fl or {}).get("neden", []), "akis_taze": taze[b], "teknik": kar,
                "teknik_yon": T, "bias": r.get("bias"), "son": last, "baglam": bg.get("yon", 0), "rejim": rejim, "seans": seans_ad,
                "destek": sup, "direnc": res_, "igne": A.igne_ozet(r.get("zones"))}
        if dtk.get(sym):
            info["dunya_takvim"] = dtk[sym]
        if T == 0:
            info.update(durum="sinyal yok", guven=None, not_="akış güçlü, teknik teyit bekleniyor" if abs(Fw) >= 2 else "")
            out[sym] = info; continue
        ayk = (Fw > 0 and T < 0) or (Fw < 0 and T > 0)
        if ayk:
            guven = "DÜŞÜK"
        elif abs(Fw) >= 2:
            guven = "YÜKSEK"
        else:
            guven = "DÜŞÜK"
        if bg.get("yon") and not ayk:
            if bg["yon"] == T and guven == "DÜŞÜK" and abs(Fw) >= 1:
                guven = "YÜKSEK"; info["baglam_not"] = "bağlam aynı yönde: güven yükseltildi"
            elif bg["yon"] == -T and guven == "YÜKSEK":
                guven = "DÜŞÜK"; info["baglam_not"] = "bağlam ters yönde: güven düşürüldü"
        if sym in RISKLI and ((rejim == "RISK-OFF" and T > 0) or (rejim == "RISK-ON" and T < 0)) and guven == "YÜKSEK":
            guven = "DÜŞÜK"; info["rejim_not"] = f"{rejim} rejimine ters"
        info.update(guven=guven, aykiri=ayk)
        kk, kneden = A.karartma(sym, evs, n)
        if kk:
            info.update(durum="askıda", neden=kneden)
        elif dur:
            info.update(durum="durdu", neden=f"günlük sanal sonuç {gun_R:+.2f}R / üst üste {kayip} SL")
        elif budama.get(sym):
            info.update(durum="budandı (yalnız izleme)", neden=budama[sym])
        else:
            info["durum"] = "aktif"
        side = "long" if T > 0 else "short"
        z = (r.get("zones") or {}).get(side)
        if z:
            info["plan"] = {"bolge": z["zone"], "giris": z.get("entry"), "sl": z.get("sl"), "tp1": z.get("tp1"), "tp2": z.get("tp2")}
        out[sym] = info
        if info["durum"] == "aktif" and z:
            c = {"symbol": sym, "act": act, "wait_side": wait, "karar": kar, "dir": r["bias"], "last": last, "atr": r["atr"],
                 "chg_pct": round(r["chg_pct"], 3), "score": r["score"], "long": R._plan((r.get("zones") or {}).get("long")) if T > 0 else None,
                 "short": R._plan((r.get("zones") or {}).get("short")) if T < 0 else None,
                 "extra": {"akis": F, "guven": guven, "aykiri": ayk, "rejim": rejim, "seans": seans_ad}}
            o = onceki.get(sym) or {}
            yeni = (o.get("durum") != "aktif" or o.get("teknik_yon") != T or (o.get("plan") or {}).get("giris") != info["plan"]["giris"]
                    or o.get("guven") != guven)
            if yeni:
                calls.append(c)
    # mesaj
    fx = bots["akis_fx"].get("ek") or {}; em = bots["akis_emtia"].get("ek") or {}; kr = bots["akis_kripto"].get("ek") or {}
    rot = [x for x in [em.get("rotasyon")] + (kr.get("rotasyon") or []) if x]
    akis_sira = sorted(((s, v["akis_seans"]) for s, v in out.items() if "akis_seans" in v), key=lambda x: -x[1])
    L = [f"🔄 PARA AKIŞI | {n:%d.%m.%Y %H:%M} TSİ | seans: {seans_ad}",
         f"Rejim: {rejim} | USD: {fx.get('usd_yon', 'veri yok')} | ABD 10Y: %{A.fmt((faiz.get('getiri') or {}).get('US10Y'), 'X10')} (15 dk: {A.fmt(faiz.get('us10y_15dk_bp'), 'BP')} bp) | 2s10s: {A.fmt(faiz.get('egri_2s10s_bp'), 'BP')} bp",
         "Akış sırası (güçlü→zayıf): " + " > ".join(f"{s}({v:+.1f})".replace(".", ",") for s, v in akis_sira),
         ("Rotasyon: " + ", ".join(rot)) if rot else "Rotasyon: belirgin kayma yok", ""]
    for sym in SYMS:
        v = out.get(sym, {})
        if "teknik_yon" not in v:
            continue
        if v.get("durum") == "sinyal yok":
            L.append(f"{sym:7} akış {v['akis']:+d} | teknik BEKLE" + (f" ({v['not_']})" if v.get("not_") else ""))
            ig = A.igne_satiri(sym, v.get("igne"), v.get("akis_seans", 0), 0)
            if ig:
                L.append("   " + ig)
            continue
        yon = "AL" if v["teknik_yon"] > 0 else "SAT"
        p = v.get("plan") or {}
        s = (f"{sym:7} akış {v['akis']:+d} | teknik {yon} ➜ {v['guven']} GÜVEN" + (" ↑" if yon == "AL" else " ↓")
             + (f" | giriş {A.fmt(p.get('giris'), sym)} SL {A.fmt(p.get('sl'), sym)} TP1 {A.fmt(p.get('tp1'), sym)}" if p else ""))
        ig = A.igne_satiri(sym, v.get("igne"), v.get("akis_seans", 0), v["teknik_yon"])
        if ig:
            s += "\n   " + ig
        if v.get("aykiri"):
            sp, rs = v.get("destek"), v.get("direnc")
            s += (f"\n   ⚠️ Para akış yönüne aykırı. Yakın seviyeler: destek {A.fmt(sp[0], sym)} ({sp[1]})" if sp else "\n   ⚠️ Para akış yönüne aykırı.") \
                 + (f", direnç {A.fmt(rs[0], sym)} ({rs[1]})" if rs else "")
        if v.get("durum") != "aktif":
            s += f"\n   ⏸ {v['durum']}: {v.get('neden', '')}"
        L.append(s)
    yk = A.yaklasan(None, 6, evs)
    if yk:
        L += ["", "⏰ Yaklaşan 3★: " + "; ".join(f"{e['dt']:%H:%M} {e['cur']} {e['title']}" for e in yk[:4])]
    dts = [(s_, v) for s_, v in dtk.items() if s_ in SYMS and -1800 <= v.get("t", 0) - time.time() <= 24 * 3600]
    if dts:
        L.append("🌍 Takvim ajanı: " + "; ".join(
            f"{s_} {v.get('saat_tsi', '')} {v.get('olay', '')} → beklenti yönü "
            + ("⬆️" if (v.get("beklenti_yonu") or 0) > 0 else "⬇️" if (v.get("beklenti_yonu") or 0) < 0 else "➖")
            + f" ({v.get('ajan_karari') or '-'})" for s_, v in dts[:4]))
    bc = (bag.get("egilim") or {})
    L += ["", "Bağlam (haftalık/günlük): " + "; ".join(f"{s} {'+' if v['yon'] > 0 else '−' if v['yon'] < 0 else '0'}" for s, v in bc.items() if s in SYMS),
          f"Risk: işlem başı %{a['risk_pct']:g}; günlük sanal {gun_R:+.2f}R".replace(".", ",") + (" — YENİ SİNYAL DURDU" if dur else ""),
          "Bilgi amaçlıdır, yatırım tavsiyesi değildir."]
    msg = "\n".join(L)
    if os.environ.get("MASA_DRYRUN") == "1":      # deneme: Telegram'a gondermez, defter/durum dosyalarina yazmaz
        print(msg)
        with open(os.path.join(A.STATE, "akis_son_mesaj_dry.txt"), "w", encoding="utf-8") as f:
            f.write(msg)
        return 0
    with open(os.path.join(A.STATE, "akis_son_mesaj.txt"), "w", encoding="utf-8") as f:
        f.write(msg)
    durum_gonder = None
    if calls:
        rec = {"v": 1, "ts": n.isoformat(timespec="seconds"), "bot": "akis", "kind": "akis", "channel": "karne", "src": "live", "calls": calls}
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
        durum_gonder = A.gonder(msg, "levels", "yayin_15dk")
    A.yaz("akis_sinyal.json", {"ts": n.isoformat(timespec="seconds"), "epoch": int(time.time()), "sinyal": out, "rejim": rejim, "seans": seans_ad,
                               "gun_R": gun_R, "kayip_serisi": kayip, "durdu": dur, "yeni_kayit": [c["symbol"] for c in calls],
                               "gonderim": durum_gonder, "akis_taze": taze})
    A.heartbeat("akis_birlestirici", True, f"{len(out)} sembol, {len(calls)} yeni kayıt, {round(time.time() - t0, 1)} sn"
                + ("" if all(taze.values()) else f"; bayat akış: {[k for k, v in taze.items() if not v]}"))
    A.log(f"birlestirici: yeni {[c['symbol'] for c in calls]} rejim {rejim} gonderim {durum_gonder}", "akis")
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_birlestirici", main))
