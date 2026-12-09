import os as _o, sys as _s
_m = _o.path.join(_o.path.expanduser("~"), "kaya", "masa")
if _m not in _s.path:
    _s.path.insert(0, _m)
# Kaya saatlik kirilim raporu - XAUUSD, US100, EURUSD, BTC
# Seviyeler kodla hesaplanir (uydurma yok); yorum ucretsiz LLM'e (LiteLLM) yazdirilir.
import json, os, sys, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

TSI = timezone(timedelta(hours=3))
DRY = "--dry" in sys.argv
UA = {"User-Agent": "Mozilla/5.0"}

def get(url, data=None, headers=None, timeout=30):
    h = dict(UA); h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def yahoo(sym, interval, rng):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval={interval}&range={rng}"
    r = get(u)["chart"]["result"][0]
    q = r["indicators"]["quote"][0]; out = []
    for i, t in enumerate(r["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c): continue
        out.append({"t": t, "o": o, "h": h, "l": l, "c": c})
    return out, r["meta"].get("regularMarketPrice")

def hl(coin, interval, days):
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": interval,
                       "startTime": now - days * 86400000, "endTime": now}}).encode()
    rows = get("https://api.hyperliquid.xyz/info", data=body, headers={"Content-Type": "application/json"})
    return [{"t": r["t"] // 1000, "o": float(r["o"]), "h": float(r["h"]), "l": float(r["l"]), "c": float(r["c"])} for r in rows]

def agg(h1, hours):
    b = {}
    for c in h1:
        k = c["t"] - c["t"] % (hours * 3600)
        if k not in b: b[k] = dict(c, t=k)
        else:
            x = b[k]; x["h"] = max(x["h"], c["h"]); x["l"] = min(x["l"], c["l"]); x["c"] = c["c"]
    return [b[k] for k in sorted(b)]

def closed(cs, sec):
    now = datetime.now(timezone.utc).timestamp()
    return [c for c in cs if c["t"] + sec <= now]

def fmt(x, sym):
    return f"{x:.5f}" if sym == "EURUSD" else (f"{x:,.0f}" if sym == "BTC" else f"{x:,.2f}")

def analyze(sym, h1, d1, last):
    h2, h4 = closed(agg(h1, 2), 7200), closed(agg(h1, 4), 14400)
    dc = closed(d1, 86400)
    if len(dc) < 21 or not h2 or not h4: return None
    prev = dc[-1]                      # dunku kapanmis gun
    pdh, pdl = prev["h"], prev["l"]
    hi20 = max(c["h"] for c in dc[-20:]); lo20 = min(c["l"] for c in dc[-20:])
    day_chg = (last / prev["c"] - 1) * 100
    if last > pdh: yon, sev, ad = "YUKARI", pdh, "dünün zirvesi"
    elif last < pdl: yon, sev, ad = "AŞAĞI", pdl, "dünün dibi"
    else: yon, sev, ad = None, None, None
    def teyit(c):
        if not yon: return "-"
        return "VAR" if (c["c"] > sev if yon == "YUKARI" else c["c"] < sev) else "YOK"
    # gunluk teyit: son kapanan gun, bir onceki gunun seviyesini kapanisla kirdi mi
    p2 = dc[-2]
    if prev["c"] > p2["h"]: gun = f"VAR (dün {fmt(p2['h'],sym)} üstünde kapandı, yukarı)"
    elif prev["c"] < p2["l"]: gun = f"VAR (dün {fmt(p2['l'],sym)} altında kapandı, aşağı)"
    else: gun = "YOK"
    return {"sym": sym, "fiyat": fmt(last, sym), "gunluk_degisim": f"{day_chg:+.2f}%",
            "dun_zirve": fmt(pdh, sym), "dun_dip": fmt(pdl, sym),
            "20g_zirve": fmt(hi20, sym), "20g_dip": fmt(lo20, sym),
            "kirilim": f"GELDİ ({yon}, {ad} {fmt(sev, sym)})" if yon else "GELMEDİ (dünkü aralık içinde)",
            "teyit_2h": teyit(h2[-1]), "teyit_4h": teyit(h4[-1]), "teyit_gunluk": gun,
            "20g_kirilim": "YUKARI" if last > hi20 else ("AŞAĞI" if last < lo20 else "yok"),
            "raw": {"last": last, "pdh": pdh, "pdl": pdl, "yon": yon, "seviye": sev, "hi20": hi20, "lo20": lo20, "prev_close": prev["c"],
                    "teyit_2h": teyit(h2[-1]), "teyit_4h": teyit(h4[-1])}}

def collect():
    res, errs = [], []
    for sym, ysym in (("XAUUSD", "GC=F"), ("US100", "NQ=F"), ("EURUSD", "EURUSD=X")):
        try:
            h1, last = yahoo(ysym, "60m", "60d"); d1, _ = yahoo(ysym, "1d", "6mo")
            a = analyze(sym, h1, d1, last or h1[-1]["c"]); a and res.append(a)
        except Exception as e: errs.append(f"{sym}: {e}")
    try:
        h1 = hl("BTC", "1h", 20); d1 = hl("BTC", "1d", 60)
        a = analyze("BTC", h1, d1, h1[-1]["c"]); a and res.append(a)
    except Exception as e: errs.append(f"BTC: {e}")
    return res, errs

def dxy_line():
    """One-line daily DXY context (masa helpers if present; otherwise Yahoo DX-Y.NYB / DX=F)."""
    masa = os.environ.get("MASA_HOME") or os.path.join(os.path.expanduser("~"), "kaya", "masa")
    if masa not in sys.path:
        sys.path.insert(0, masa)
    try:
        import masa_lib as ML, masa_ind as MI, masa_report as MR
        b, live, src = ML.dxy_bars()
        d = MI.dxy_from_bars(b, live) if b else None
        if d:
            d["src"] = src
        return d, MR.dxy_line(d)
    except Exception:
        try:
            bars, last = yahoo("DX-Y.NYB", "1d", "1y")
        except Exception:
            try:
                bars, last = yahoo("DX=F", "1d", "1y")
            except Exception:
                return None, "DXY: veri yok"
        if not bars or len(bars) < 25:
            return None, "DXY: veri yok"
        last = last or bars[-1]["c"]
        prev = bars[-2]["c"]
        chg = (last / prev - 1) * 100
        return {"px": last, "chg": chg, "state": None, "rsi": None}, f"DXY: {last:.2f} ({chg:+.2f}%)"

def yorum(res, dxy_txt=""):
    key = os.environ.get("LITELLM_MASTER_KEY") or os.environ.get("LITELLM_KEY")
    if not key: return None
    prompt = ("Aşağıdaki veriler kodla hesaplandı. Her enstrüman için en fazla 1 cümle Türkçe yorum yaz: "
              "kırılımın gücü ve teyit durumuna göre ne beklenmeli. Yeni sayı uydurma, sadece verilen seviyeleri kullan. "
              "Yatırım tavsiyesi verme, AL/SAT deme. DXY işlem yapılan bir enstrüman değildir, yalnızca bağlamdır; "
              "XAUUSD ve EURUSD DXY ile ters, US100 ve BTC çoğunlukla ters hareket eder. Yorumda DXY teyidini veya çelişkisini bir kez an.\n"
              + (dxy_txt + "\n" if dxy_txt else "") + json.dumps(res, ensure_ascii=False))
    body = json.dumps({"model": "ana-model", "messages": [{"role": "user", "content": prompt}], "max_tokens": 1500, "reasoning_effort": "low"}).encode()
    try:
        r = get("http://127.0.0.1:4000/v1/chat/completions", data=body, timeout=90,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        return r["choices"][0]["message"]["content"].strip()
    except Exception:
        return None

def mesaj(res, errs, yrm, dxy_txt=""):
    t = datetime.now(TSI).strftime("%d.%m.%Y %H:%M")
    L = [f"⏱ Saatlik Kırılım Raporu, {t} TSİ"]
    if dxy_txt:
        L.append(dxy_txt)
    for a in res:
        L += ["", f"▪ {a['sym']} {a['fiyat']} ({a['gunluk_degisim']})",
              f"Kırılım: {a['kirilim']}",
              f"Teyit 2s: {a['teyit_2h']} | 4s: {a['teyit_4h']}",
              f"Günlük teyit: {a['teyit_gunluk']}",
              f"Dün: {a['dun_dip']} – {a['dun_zirve']} | 20g: {a['20g_dip']} – {a['20g_zirve']}"]
    if yrm: L += ["", "Yorum (ücretsiz model):", yrm]
    if errs: L += ["", "Veri alınamadı: " + "; ".join(errs)]
    L += ["", "Kaynak: Yahoo Finance (XAU için altın vadeli GC=F), Hyperliquid (BTC). Kesin teyit günlük kapanıştır."]
    return "\n".join(L)

def journal(res, dxy=None):
    """Gün sonu tutarlılık analizi (masa_tutarlilik.py) için kayıt: masa\\state\\journal.jsonl. Hata verirse rapor etkilenmez."""
    try:
        home = os.environ.get("MASA_HOME") or os.path.join(os.path.expanduser("~"), "kaya", "masa")
        sd = os.path.join(home, "state"); os.makedirs(sd, exist_ok=True)
        calls = []
        for a in res:
            if not a.get("raw"):
                continue
            c = {"symbol": a["sym"], "act": "KIRILIM" if a["raw"]["yon"] else "YOK", "dir": {"YUKARI": "boğa", "AŞAĞI": "ayı"}.get(a["raw"]["yon"], "yatay"),
                 "last": a["raw"]["last"], "atr": None, "level": a["raw"]["seviye"], "pdh": a["raw"]["pdh"], "pdl": a["raw"]["pdl"],
                 "teyit_2h": a["raw"]["teyit_2h"], "teyit_4h": a["raw"]["teyit_4h"], "teyit_gunluk": a["teyit_gunluk"][:3]}
            if dxy and dxy.get("state"):
                yon = a["raw"]["yon"]
                # Kırılım yönü vs DXY (ters korelasyon): yukarı kırılım + güçlenen DXY = çelişki
                if yon == "YUKARI":
                    c["dxy_rel"] = "celisiyor" if dxy.get("strong_up") or dxy.get("state") == "güçleniyor" else ("teyit" if dxy.get("strong_down") or dxy.get("state") == "zayıflıyor" else "notr")
                elif yon == "AŞAĞI":
                    c["dxy_rel"] = "celisiyor" if dxy.get("strong_down") or dxy.get("state") == "zayıflıyor" else ("teyit" if dxy.get("strong_up") or dxy.get("state") == "güçleniyor" else "notr")
                else:
                    c["dxy_rel"] = "notr"
            calls.append(c)
        rec = {"v": 1, "ts": datetime.now(TSI).isoformat(timespec="seconds"), "bot": "saatlik", "kind": "hourly", "channel": "saatlik",
               "src": "live", "data_day": False, "kanaat": "", "calls": calls}
        if dxy:
            rec["dxy"] = {"px": dxy.get("px"), "chg": None if dxy.get("chg") is None else round(dxy["chg"], 3),
                          "state": dxy.get("state"), "ema_trend": dxy.get("ema_trend"),
                          "rsi": None if dxy.get("rsi") is None else round(dxy["rsi"], 1),
                          "strong_up": bool(dxy.get("strong_up")), "strong_down": bool(dxy.get("strong_down")),
                          "src": dxy.get("src")}
        with open(os.path.join(sd, "journal.dry.jsonl" if DRY else "journal.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
    except Exception as e:
        print("journal hatasi:", type(e).__name__)

def telegram(text):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat: print("Telegram bilgisi yok"); return
    text = _analiz_ekleri(text)
    for _hedef in _rutin_hedefler(chat):
        _p = {"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}
        _p.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
        body = json.dumps(_p).encode()
        get(f"https://api.telegram.org/bot{tok}/sendMessage", data=body, headers={"Content-Type": "application/json"})

if __name__ == "__main__":
    res, errs = collect()
    dxy, dxy_txt = dxy_line()
    m = mesaj(res, errs, None if DRY else yorum(res, dxy_txt), dxy_txt)
    print(m)
    if not DRY: telegram(m)
    journal(res, dxy)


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
