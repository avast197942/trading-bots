# -*- coding: utf-8 -*-
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

MASA_HOME = os.environ.get("MASA_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if MASA_HOME not in sys.path: sys.path.insert(0, MASA_HOME)

from forexbot.config import settings
try: import masa_lib as M, masa_ind as I, ekonomik_takvim as EK
except ImportError as e: print(f"❌ Import hatası: {e}"); sys.exit(1)

from forexbot.setup_skor import hesapla_skor
from forexbot.setup_telegram import gonder_setup

TSI = timezone(timedelta(hours=3))
STATE_DIR = Path(MASA_HOME) / "state"
LOG_FILE = STATE_DIR / "setup_log.jsonl"
DEFTER_FILE = STATE_DIR / "sinyal_defteri.jsonl"
CACHE_DIR = STATE_DIR / "setup_cache"
CACHE_TTL = 3600

# Yahoo ticker mapping (masa_lib.SRC'de olmayanlar için fallback)
SEMBOLLER = {
    "USDJPY": "JPY=X",
    "XAUUSD": "GC=F",
    "EURUSD": "EURUSD=X",
    "CADCHF": "CADCHF=X",
    "AUDCAD": "AUDCAD=X",
    "US100": "NQ=F",
    "GER40": "^GDAXI",
}

def log(msg): 
    if M: M.log(M.redact(msg), "setup_tarayici")

def cache_get(key):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True); path = CACHE_DIR / f"{key}.json"
        if not path.exists(): return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("data") if time.time() - data.get("ts", 0) <= CACHE_TTL else None
    except: return None

def cache_set(key, data):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (CACHE_DIR / f"{key}.json").write_text(json.dumps({"ts": time.time(), "data": data}, ensure_ascii=False), encoding="utf-8")
    except: pass

def yahoo_bars(sembol, interval, period):
    """Masa_lib.bars varsa kullan, yoksa doğrudan yahoo fallback."""
    cache_key = f"yahoo_{sembol}_{interval}_{period}"
    cached = cache_get(cache_key)
    if cached: return cached.get("bars", []), cached.get("live")
    try:
        # Önce masa_lib üzerinden dene (SRC destekliyorsa)
        if hasattr(M, "bars") and sembol in getattr(M, "SRC", {}) and interval in ("1d", "1h", "30m", "5m"):
            bars, live = M.bars(sembol, interval)
        elif hasattr(M, "bars") and sembol in getattr(M, "SRC", {}):
            # masa_lib.bars() haftalık aralığı desteklemez (KeyError): doğrudan Yahoo
            bars, live = M.yahoo(M.SRC[sembol][1], interval, period)
        else:
            # Fallback: doğrudan Yahoo ticker
            ticker = SEMBOLLER.get(sembol, sembol)
            bars, live = M.yahoo(ticker, interval, period)
        cache_set(cache_key, {"bars": bars, "live": live})
        return bars, live
    except Exception as e:
        log(f"Yahoo hatası ({sembol} {interval}): {type(e).__name__}")
        return [], None

def analyze_tf(sembol, bars, live):
    if len(bars) < 30: return {}
    try: return I.analyze(sembol, bars, False, live, None)
    except Exception as e:
        log(f"Analiz hatası ({sembol}): {type(e).__name__}")
        return {}

def takvim_olaylari_al():
    try:
        if hasattr(EK, "ortak_olaylar"):
            ol, _, _ = EK.ortak_olaylar()
        else:
            # PC'deki ekonomik_takvim.py'de ortak_olaylar yok: canlı kaynaklardan okuyan olaylar_al() kullanılır
            ol, _ = EK.olaylar_al()
            ol = ol or []
        simdi_ts = time.time()
        out = []
        for e in ol:
            para = e.get("para", e.get("country", ""))
            ad = e.get("ad", e.get("baslik", e.get("title", "")))
            etki = e.get("etki", e.get("impact", ""))
            yildiz = 3 if etki == "High" else (2 if etki == "Medium" else 1)
            if simdi_ts - 86400 <= e["t"] <= simdi_ts + 86400:
                out.append({"t": e["t"], "para": para, "ad": ad, "yildiz": yildiz})
        return out
    except Exception as e:
        log(f"Takvim hatası: {type(e).__name__}")
        return []

def dxy_durumu_al():
    try:
        bars, live = M.bars("DXY", "1d") if "DXY" in getattr(M, "SRC", {}) else M.yahoo("DX-Y.NYB", "1d", "2y")
        if not bars or not live: return None
        chg = ((live - bars[-2]["c"]) / bars[-2]["c"]) * 100 if len(bars) >= 2 else 0
        return {"px": live, "chg": chg, "state": "güçleniyor" if chg > 0.3 else "zayıflıyor" if chg < -0.3 else "yatay", "strong_up": chg > 0.5, "strong_down": chg < -0.5}
    except Exception as e:
        log(f"DXY hatası: {type(e).__name__}")
        return None

# SMT ilişkili çiftler (genel analiz masa_report.SMT_PAIRS ile aynı; salt okunur kopya)
SMT_PAIRS = {"XAUUSD": [("DXY", True)], "EURUSD": [("DXY", True)], "US100": [("ES", False), ("YM", False)]}

def smt_hesapla(sembol, bars_1d):
    """-> None (tanımlı çift yok) | [] (veri yok) | [(ad, kod, metin)]"""
    pairs = SMT_PAIRS.get(sembol)
    if not pairs: return None
    out = []
    for ad, inv in pairs:
        try:
            if ad == "DXY" and hasattr(M, "dxy_bars"):
                _d = M.dxy_bars(); bb = _d[0] if isinstance(_d, tuple) else _d
            elif ad in getattr(M, "SRC", {}):
                bb, _ = M.bars(ad, "1d")
            else:
                bb = None
            if bb and bars_1d:
                kod, metin = I.smt(bars_1d, bb, inv)
                if metin != "veri yok": out.append((ad, kod, metin))
        except Exception as e:
            log(f"SMT hatası ({sembol}/{ad}): {type(e).__name__}")
    return out

def tara_sembol(sembol, takvim, dxy):
    yahoo = SEMBOLLER.get(sembol)
    if not yahoo: return None
    bars_1d, live_1d = yahoo_bars(sembol, "1d", "6mo")
    bars_2h, _ = yahoo_bars(sembol, "1h", "60d")
    bars_30dk, _ = yahoo_bars(sembol, "30m", "60d")
    bars_haftalik, _ = yahoo_bars(sembol, "1wk", "1y")
    if not bars_1d or not bars_30dk or not live_1d: return None
    
    # 2H grouping — zaman bazlı, eksik barlara dayanıklı
    bars_2h_grouped = []
    i = 0
    while i < len(bars_2h) - 1:
        b1 = bars_2h[i]
        b2 = bars_2h[i + 1]
        # Ardışık 1H barları (yaklaşık 3600s fark) grupla
        if abs(b2["t"] - b1["t"] - 3600) < 600:  # ±10 dk tolerans
            bars_2h_grouped.append({
                "t": b1["t"], "o": b1["o"],
                "h": max(b1["h"], b2["h"]),
                "l": min(b1["l"], b2["l"]),
                "c": b2["c"],
                "v": b1.get("v", 0) + b2.get("v", 0)
            })
            i += 2
        else:
            # Tek bar kalırsa atla veya tek başına ekle
            i += 1
    if not bars_2h_grouped and bars_2h:
        bars_2h_grouped = bars_2h[:]  # fallback

    tf_1d = analyze_tf(sembol, bars_1d, live_1d)
    tf_2h = analyze_tf(sembol, bars_2h_grouped, live_1d)
    tf_30dk = analyze_tf(sembol, bars_30dk, live_1d)
    if not tf_1d or not tf_30dk: return None
    try:
        from forexbot.setup_ek2 import gostergeleri_hesapla
        gost = gostergeleri_hesapla(bars_1d, live_1d, bars_haftalik)
    except Exception as e:
        log(f"Ek gösterge hatası ({sembol}): {type(e).__name__}"); gost = {}
    try: smt_sonuc = smt_hesapla(sembol, bars_1d)
    except Exception: smt_sonuc = [] if sembol in SMT_PAIRS else None
    return {"gostergeler": gost, "smt": smt_sonuc, "sembol": sembol, "tf_1d": tf_1d, "tf_2h": tf_2h, "tf_30dk": tf_30dk, "haftalik": bars_haftalik, "takvim": takvim, "dxy": dxy, "live": live_1d}

GUNLUK_DURUM_FILE = Path(MASA_HOME) / "state" / "setup_gunluk_durum.json"

def gunluk_durum_gonder(simdi, puanlar, setup_var_bugun):
    """Gunde bir kez (09:00 TSİ sonrası ilk çalışmada) Setup Tarayıcı konusuna durum notu. Hata tarayıcıyı durdurmaz."""
    try:
        if simdi.hour < 9: return
        bugun = simdi.strftime("%Y-%m-%d")
        try: durum = json.loads(GUNLUK_DURUM_FILE.read_text(encoding="utf-8"))
        except Exception: durum = {}
        if durum.get("gun") == bugun: return
        if setup_var_bugun:
            durum = {"gun": bugun, "setup_var": True}
            GUNLUK_DURUM_FILE.parent.mkdir(parents=True, exist_ok=True)
            GUNLUK_DURUM_FILE.write_text(json.dumps(durum), encoding="utf-8")
            return
        thread_id = settings.setup_chat_id
        if not thread_id:
            log("Günlük durum: SETUP_CHAT_ID yok"); return
        from forexbot.setup_telegram import _send_message
        try:
            import us10y
            us = us10y.satir()
        except Exception:
            us = "ABD 10Y: veri yok"
        satirlar = []
        for s in SEMBOLLER:
            v = puanlar.get(s)
            satirlar.append(f"  {s}: " + ("veri yok" if v is None else f"1D puan {v:+d}"))
        metin = ("🎯 Setup Tarayıcı çalışıyor — bugün 75+ setup yok\n"
                 "Semboller (1D puan, sinyal için en az ±1 gerekir):\n" + "\n".join(satirlar) +
                 f"\n🏦 {us}\n⏰ {simdi:%d.%m.%Y %H:%M} TSİ")
        mid = _send_message(metin, int(thread_id))
        if mid:
            GUNLUK_DURUM_FILE.parent.mkdir(parents=True, exist_ok=True)
            GUNLUK_DURUM_FILE.write_text(json.dumps({"gun": bugun, "message_id": mid}), encoding="utf-8")
            log(f"Günlük durum notu gönderildi (mid: {mid})")
        else:
            log("Günlük durum notu gönderilemedi")
    except Exception as e:
        log(f"Günlük durum hatası: {type(e).__name__}")

def main():
    parser = argparse.ArgumentParser(description="Setup Tarayıcı v2")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--sembol", type=str)
    parser.add_argument("--cache-temizle", action="store_true")
    args = parser.parse_args()
    
    dry = args.dry_run or os.environ.get("MASA_DRYRUN") == "1"
    simdi = M.now() if M else datetime.now(TSI)
    if args.cache_temizle:
        import shutil
        if CACHE_DIR.exists(): shutil.rmtree(CACHE_DIR)
        log("Cache temizlendi"); return 0

    log(f"Setup tarayıcı başladı ({simdi:%H:%M} TSİ)")
    dxy = dxy_durumu_al()
    takvim = takvim_olaylari_al()
    semboller = [args.sembol] if args.sembol else list(SEMBOLLER.keys())
    sonuclar = []
    puanlar = {}
    
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(tara_sembol, s, takvim, dxy): s for s in semboller}
        for future in as_completed(futures):
            try:
                sonuc = future.result()
                if sonuc: sonuclar.append(sonuc)
                try:
                    if sonuc and sonuc.get("tf_1d"):
                        from forexbot.setup_skor import _tf_skor
                        puanlar[futures[future]] = _tf_skor(sonuc["tf_1d"])
                except Exception: pass
            except Exception as e: log(f"{futures[future]} hata: {type(e).__name__}")
    
    gonderilen = 0
    setup_var = False
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    for sonuc in sonuclar:
        skor = hesapla_skor(sonuc["sembol"], sonuc["tf_1d"], sonuc["tf_2h"], sonuc["tf_30dk"], sonuc["haftalik"], simdi, sonuc["dxy"], sonuc["takvim"], sonuc.get("smt"), sonuc.get("gostergeler"))
        if skor:
            setup_var = True
            log(f"✅ {sonuc['sembol']} setup bulundu (skor: {skor.skor_session})")
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": simdi.isoformat(), "sembol": skor.sembol, "yon": skor.yon, "skor": skor.skor, "skor_session": skor.skor_session, "giris": skor.giris, "sl": skor.sl, "tp1": skor.tp1, "rr": skor.rr, "veri_gunu": skor.veri_gunu, "dxy_durum": skor.dxy_durum, "session_carpan": skor.session_carpan}, ensure_ascii=False) + "\n")
            try:
                from forexbot.setup_telegram import vix_canli_al
                _vix_val = vix_canli_al()
            except Exception:
                _vix_val = None
            try:
                STATE_DIR.mkdir(parents=True, exist_ok=True)
                _kayit = {
                    "id": f"{skor.sembol}_{skor.yon}_{simdi:%Y%m%d_%H%M}",
                    "ts": simdi.isoformat(),
                    "sembol": skor.sembol,
                    "yon": skor.yon,
                    "giris": skor.giris,
                    "sl": skor.sl,
                    "tp1": skor.tp1,
                    "tp2": skor.tp2,
                    "rr": skor.rr,
                    "skor": skor.skor,
                    "skor_session": skor.skor_session,
                    "vix": _vix_val,
                    "canli": bool(getattr(settings, "setup_canli_gonderim", False)) and not dry,
                }
                with open(DEFTER_FILE, "a", encoding="utf-8") as _df:
                    _df.write(json.dumps(_kayit, ensure_ascii=False) + "\n")
            except Exception as _de:
                log(f"Sinyal defteri yazma hatası: {type(_de).__name__}")
            if not getattr(settings, "setup_canli_gonderim", False):
                try:
                    _lp = Path(__file__).resolve().parents[1] / "logs" / "setup_bulunan_kapali.jsonl"
                    with open(_lp, "a", encoding="utf-8") as _f:
                        _f.write(json.dumps({"ts": simdi.isoformat(), "sembol": skor.sembol, "yon": skor.yon, "skor": skor.skor, "skor_session": skor.skor_session, "giris": skor.giris, "sl": skor.sl, "tp1": skor.tp1, "rr": skor.rr, "not": "canli gonderim kapali"}, ensure_ascii=False) + "\n")
                except Exception: pass
                log(f"🔒 {skor.sembol} setup bulundu ama canlı gönderim kapalı (skor: {skor.skor_session})")
            elif not dry and gonder_setup(skor, simdi): gonderilen += 1
        else: log(f"⚪ {sonuc['sembol']} setup yok")
    
    log(f"Setup tarayıcı bitti: {gonderilen} setup gönderildi")
    if not dry:
        gunluk_durum_gonder(simdi, puanlar, setup_var)
    # Heartbeat güvenli çağrı (varsa)
    if not dry and M and hasattr(M, "heartbeat"):
        try: M.heartbeat("setup_tarayici", True, f"{len(sonuclar)} sembol, {gonderilen} setup")
        except Exception as e: log(f"Heartbeat hatası: {type(e).__name__}")
    return 0

if __name__ == "__main__": sys.exit(main())
