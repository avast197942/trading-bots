"""Masa (trading desk) PC library: stdlib only, runs on Windows with `uv run --python 3.11 --no-project --with tzdata`.
Data (Yahoo / Hyperliquid / ForexFactory), Telegram, state files, LLM (free_llm). No Grok Bot quota, no exchange orders.

Env (User env vars on the PC; values are never printed):
  TELEGRAM_BOT_TOKEN       forexbot (levels) channel bot  -> chat -1004294339593 only
  MAIN_TELEGRAM_BOT_TOKEN  main group bot (@avast1979bot) -> chat -1002497758371 only
  LITELLM_MASTER_KEY, GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY   (free models)
  MASA_HOME (default: folder of this file), MASA_DRYRUN=1 (print, never send)
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

HOME = os.environ.get("MASA_HOME") or os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HOME)
STATE_DIR = os.path.join(HOME, "state"); os.makedirs(STATE_DIR, exist_ok=True)
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Europe/Istanbul")
except Exception:  # tzdata missing on Windows -> Istanbul is fixed UTC+3
    TZ = timezone(timedelta(hours=3))
UA = {"User-Agent": "Mozilla/5.0"}
CHATS = {"main": ("MAIN_TELEGRAM_BOT_TOKEN", "-1002497758371"), "levels": ("TELEGRAM_BOT_TOKEN", "-1004294339593")}
NOTE = "Araştırma amaçlıdır, yatırım tavsiyesi değildir."
SYMS = ("XAUUSD", "US100", "EURUSD", "BTC")
SRC = {"XAUUSD": ("yahoo", "GC=F"), "US100": ("yahoo", "NQ=F"), "EURUSD": ("yahoo", "EURUSD=X"), "BTC": ("hl", "BTC"),
       "DXY": ("yahoo", "DX-Y.NYB"), "ES": ("yahoo", "ES=F"), "YM": ("yahoo", "YM=F"), "ETH": ("hl", "ETH")}


def now():
    return datetime.now(TZ)


def log(msg, name="masa"):
    line = f"[{now():%Y-%m-%d %H:%M:%S} TSİ] {msg}"
    print(line, flush=True)
    try:
        with open(os.path.join(HOME, f"{name}.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def redact(s):
    s = str(s)
    for k in ("TELEGRAM_BOT_TOKEN", "MAIN_TELEGRAM_BOT_TOKEN", "LITELLM_MASTER_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "COINGLASS_API_KEY"):
        v = os.environ.get(k, "")
        if len(v) > 8:
            s = s.replace(v, "<redacted>")
    return re.sub(r"bot\d{6,12}:[A-Za-z0-9_-]{20,}", "bot<redacted>", s)


JOURNAL = os.path.join(STATE_DIR, "journal.jsonl")


def journal_append(rec, dry=False):
    """Append one run record (JSONL) for the end-of-day consistency analysis. Never raises (must not break a bot).
    dry-run -> journal.dry.jsonl (ignored by masa_tutarlilik unless --include-dry)."""
    try:
        path = JOURNAL.replace(".jsonl", ".dry.jsonl") if dry else JOURNAL
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
        return True
    except Exception as e:
        log("journal error " + type(e).__name__, "journal")
        return False


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ------------------------------------------------------------------ http / data
def http(url, data=None, headers=None, timeout=25, retries=2):
    h = dict(UA); h.update(headers or {})
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            last = e; time.sleep(0.7 * (i + 1))
    raise last


def yahoo(sym, interval="1d", rng="2y"):
    """-> (bars [{t,o,h,l,c}], meta_price). t = epoch seconds (bar open)."""
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval={interval}&range={rng}"
    r = http(u)["chart"]["result"][0]
    q = r["indicators"]["quote"][0]; out = []
    for i, t in enumerate(r["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        out.append({"t": t, "o": float(o), "h": float(h), "l": float(l), "c": float(c)})
    return out, r["meta"].get("regularMarketPrice")


def hl(coin, interval="1d", days=400):
    n = int(time.time() * 1000)
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": coin, "interval": interval, "startTime": n - days * 86400000, "endTime": n}}).encode()
    rows = http("https://api.hyperliquid.xyz/info", data=body, headers={"Content-Type": "application/json"})
    return [{"t": r["t"] // 1000, "o": float(r["o"]), "h": float(r["h"]), "l": float(r["l"]), "c": float(r["c"])} for r in rows]


def bars(sym, interval="1d"):
    """Daily/intraday bars for a desk symbol or helper (DXY/ES/YM/ETH). -> (bars, live_price|None)"""
    src, s = SRC[sym]
    if src == "hl":
        b = hl(s, {"1d": "1d", "1h": "1h", "30m": "30m", "5m": "5m"}[interval], {"1d": 400, "1h": 20, "30m": 20, "5m": 2}[interval])
        return b, (b[-1]["c"] if b else None)
    rng = {"1d": "2y", "1h": "30d", "30m": "30d", "5m": "2d"}[interval]
    return yahoo(s, interval, rng)


# DXY is context only (never a traded desk instrument). Daily bars, free sources.
# Yahoo DX=F is 404; use ICE index ^NYICDX, then front-month DX futures, then the major-FX basket.
_DXY_TICKERS = (("DX-Y.NYB", "Yahoo DX-Y.NYB"), ("^NYICDX", "ICE NYICDX"))
_DXY_MONTHS = ((3, "H"), (6, "M"), (9, "U"), (12, "Z"))
_DXY_BASKET = (("EURUSD=X", -0.576), ("JPY=X", 0.136), ("GBPUSD=X", -0.119),
               ("CAD=X", 0.091), ("SEK=X", 0.042), ("CHF=X", 0.036))
_DXY_SCALE = 50.14348112


def _dxy_future_tickers():
    """Nearest unexpired ICE Dollar Index quarterly contracts (DXZ26.NYB, ...)."""
    today = datetime.now(timezone.utc)
    out = []
    for year in (today.year, today.year + 1):
        for m, code in _DXY_MONTHS:
            if year > today.year or m >= today.month:
                out.append((f"DX{code}{str(year)[2:]}.NYB", f"ICE vadeli DX{code}{str(year)[2:]}"))
    return out[:3]


def _dxy_computed():
    """ICE-style geometric USD index from Yahoo FX majors (last-resort fallback)."""
    maps = {}
    for ticker, _w in _DXY_BASKET:
        b, _live = yahoo(ticker, "1d", "2y")
        m = {}
        for x in b:
            m[datetime.fromtimestamp(x["t"], timezone.utc).date()] = x
        maps[ticker] = m
    common = None
    for m in maps.values():
        common = set(m) if common is None else common & set(m)
    if not common:
        return [], None
    out = []
    for day in sorted(common):
        def geo(field, day=day):
            v = _DXY_SCALE
            for t, w in _DXY_BASKET:
                v *= maps[t][day][field] ** w
            return v
        def geo_ext(hi, day=day):
            v = _DXY_SCALE
            for t, w in _DXY_BASKET:
                bar = maps[t][day]
                px = (bar["h"] if hi else bar["l"]) if w >= 0 else (bar["l"] if hi else bar["h"])
                v *= px ** w
            return v
        o, c = geo("o"), geo("c")
        hi, lo = geo_ext(True), geo_ext(False)
        if hi < lo:
            hi, lo = lo, hi
        hi, lo = max(hi, o, c), min(lo, o, c)
        out.append({"t": maps["EURUSD=X"][day]["t"], "o": o, "h": hi, "l": lo, "c": c})
    return out, (out[-1]["c"] if out else None)


def dxy_bars(log=None):
    """Daily DXY: Yahoo DX-Y.NYB, then ICE ^NYICDX, then front-month DX futures, then computed basket.
    -> (bars, live, source) or (None, None, None)."""
    for ticker, label in list(_DXY_TICKERS) + _dxy_future_tickers():
        try:
            b, live = yahoo(ticker, "1d", "2y")
            if b and len(b) >= 25:
                return b, live, label
        except Exception as e:
            if log:
                log(f"DXY {ticker} error: {redact(type(e).__name__)}")
    try:
        b, live = _dxy_computed()
        if b and len(b) >= 25:
            return b, live, "hesaplanan sepet"
    except Exception as e:
        if log:
            log(f"DXY sepet error: {redact(type(e).__name__)}")
    return None, None, None


FF_ORTAK = os.path.join(STATE_DIR, "ff_takvim_ortak.json")   # tum botlarin ortak FF onbellegi (KA-20)


def _ff_xml(b):
    import xml.etree.ElementTree as ET
    out = []
    root = ET.fromstring(b.decode("windows-1252", "replace").replace('encoding="windows-1252"', ""))
    for e in root.findall("event"):
        g = lambda k: (e.findtext(k) or "").strip()
        try:
            dt = datetime.strptime(g("date") + " " + g("time"), "%m-%d-%Y %I:%M%p").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        out.append({"title": g("title"), "country": g("country"), "date": dt.isoformat(), "impact": g("impact"),
                    "forecast": g("forecast"), "previous": g("previous")})
    return out


def ff_raw():
    """ForexFactory haftalik takvim (ham liste). Ortak onbellek: en fazla saatte 1 indirme denemesi (429 korumasi).
    Once JSON (tek deneme), olmazsa XML. Indirme olmazsa eski onbellek (<=8 gun); hic yoksa hata firlatir (eski davranis)."""
    try:
        st = json.load(open(FF_ORTAK, encoding="utf-8"))
    except Exception:
        st = {}
    if st.get("ev") and time.time() - st.get("ts_deneme", 0) < 3600:
        return st["ev"]
    st["ts_deneme"] = time.time()
    try:
        tmp = FF_ORTAK + ".tmp"; json.dump(st, open(tmp, "w", encoding="utf-8")); os.replace(tmp, FF_ORTAK)
    except Exception:
        pass
    ev, kaynak, hata = None, None, None
    try:
        ev, kaynak = http("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=20, retries=0), "FF JSON"
    except Exception as e:
        hata = e
        try:
            req = urllib.request.Request("https://nfs.faireconomy.media/ff_calendar_thisweek.xml", headers=dict(UA))
            with urllib.request.urlopen(req, timeout=20) as r:
                ev, kaynak = _ff_xml(r.read()), "FF XML"
        except Exception as e2:
            hata = e2
    if ev:
        st.update({"ev": ev, "ts_ok": time.time(), "kaynak": kaynak})
        try:
            tmp = FF_ORTAK + ".tmp"; json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False); os.replace(tmp, FF_ORTAK)
        except Exception:
            pass
        return ev
    if st.get("ev") and time.time() - st.get("ts_ok", 0) < 8 * 86400:
        return st["ev"]
    raise hata


def ff_events(days_ahead=0):
    """ForexFactory weekly JSON -> list of High-impact USD/EUR events as dicts (TSİ time). Ortak saatlik onbellekten."""
    data = ff_raw()
    out = []
    for ev in data:
        if ev.get("impact") != "High" or ev.get("country") not in ("USD", "EUR"):
            continue
        try:
            dt = datetime.fromisoformat(ev["date"]).astimezone(TZ)
        except Exception:
            continue
        out.append({"dt": dt, "cur": ev["country"], "title": ev["title"].strip(),
                    "forecast": (ev.get("forecast") or "").strip() or "kaynakta yok",
                    "previous": (ev.get("previous") or "").strip() or "kaynakta yok"})
    out.sort(key=lambda e: e["dt"])
    return out


# ------------------------------------------------------------------ telegram
def tg_send(text, which, dry=None, photo=None, reply_to=None, note=True, konu=None):
    """which: 'main' | 'levels'. Chat id is fixed per bot (cannot be redirected).
    Returns Telegram message_id (str) on success, True on dry-run, False on failure.
    reply_to: optional existing message_id to quote. Truthy return keeps older callers working."""
    env, chat = CHATS[which]
    dry = (os.environ.get("MASA_DRYRUN") == "1") if dry is None else dry
    try:   # ekonomik takvim veri günü etiketi (ekonomik_takvim.py); haber konusuna eklenmez
        if konu != "haberler":
            import ekonomik_takvim as _EK
            text = _EK.ekle(text)
    except Exception:
        pass
    try:   # ABD 10Y tahvil satiri (us10y.py) - her analizde; haber konusuna eklenmez
        import os as _os10, sys as _sys10
        _b10 = _os10.path.basename(_sys10.argv[0] if _sys10.argv else "").lower()
        if konu != "haberler" and not (not konu and any(x in _b10 for x in ("haber", "news"))):
            import us10y as _U10
            text = _U10.ekle(text)
    except Exception:
        pass
    if note and NOTE.split(",")[0].lower() not in text.lower():
        text = text.rstrip() + "\n\n" + NOTE
    if dry:
        extra = f", reply_to={reply_to}" if reply_to else ""
        print(f"----- DRY-RUN ({which} chat {chat}{extra}, {len(text)} karakter) -----\n{text}\n-----", flush=True)
        return True
    tok = os.environ.get(env, "").strip()
    if not tok:
        log(f"NO_TOKEN: {env} is not set; nothing sent")
        return False
    ok, mid = True, None
    for i in range(0, len(text), 4000):
        _hedefler = [{}]
        import os as _os, sys as _sys
        _betik = _os.path.basename(_sys.argv[0] if _sys.argv else "").lower()
        _haber_mi = konu == "haberler" or (not konu and any(x in _betik for x in ("haber", "news")))
        try:   # konu (forum topic) hedefleri: haber -> yalniz Haberler; rutin analiz -> Islem Analizi + General - telegram_konular.py
            import telegram_konular as _TK
            _h = _TK.gonderim_hedefleri(chat, which, konu)
            if _h is not None:
                _hedefler = _h
            _haber_mi = _haber_mi or (not konu and _TK._haber_betigi())
        except Exception:
            pass
        if _haber_mi and not any(h.get("message_thread_id") for h in _hedefler):
            _hedefler = []          # haber, Haberler konusuna yonlendirilemiyor -> General'e dusmesin, gonderme
        for _hedef in _hedefler:
            payload = {"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"}
            payload.update(_hedef)
            if i == 0 and reply_to and str(reply_to).isdigit():
                payload["reply_to_message_id"] = str(int(reply_to))
            body = urllib.parse.urlencode(payload).encode()
            try:
                req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body)
                r = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
                ok = ok and bool(r.get("ok"))
                try:   # giden mesaj kaydı (Haberler konusu 47 saat sonra silinir) - telegram_konular.kaydet
                    import telegram_konular as _TK2
                    _TK2.kaydet(chat, r, payload)
                except Exception:
                    pass
                if mid is None and r.get("ok"):
                    mid = r.get("result", {}).get("message_id")
            except Exception as e:
                log("telegram error: " + redact(type(e).__name__ + " " + str(e))[:150]); ok = False
    if ok and mid is not None:
        return str(mid)
    return ok


# ------------------------------------------------------------------ formatting
def fmt(x, sym):
    if x is None:
        return "veri yok"
    dec = 4 if sym == "EURUSD" else (0 if sym in ("BTC", "US100") or float(x).is_integer() else 1)
    if sym in ("XAUUSD",) and abs(x) >= 1000:
        dec = 1 if not float(x).is_integer() else 0
    s = f"{abs(float(x)):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if x < 0 else "") + s


def num_tr(x, dec=1):
    s = f"{abs(x):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if x < 0 else "") + s


def pct_s(p):
    return ("+" if p >= 0 else "−") + "%" + f"{abs(p):.2f}".replace(".", ",")


def llm(system, user, facts, max_tokens=700, must="Kanaatimce:" ):
    import free_llm as FL
    r = FL.chat(system, user, max_tokens=max_tokens, facts=facts, log=lambda m: log(m), must_contain=must)
    return r


SYSTEM = """Sen bir trading masasının Türkçe yorum yazarısın. Kurallar:
- Yalnızca VERİ bölümündeki rakamları kullan; rakamları olduğu gibi kopyala. Yeni rakam üretme, yuvarlama, hesaplama yapma. Olmayan rakam için "veri yok" yaz.
- Yalnızca VERİ'de [başlığı] olan enstrümanlar hakkında yaz (kapsam: XAUUSD, US100, EURUSD, BTC). DXY işlem yapılan bir enstrüman değildir; yalnızca bağlamdır, DXY için AL/SAT önerme.
- Emir verme; "şu seviyeden al/sat" deme; seviyeleri "izlenen bölge" olarak an. Emoji yok, madde işareti yok, kısa sade Türkçe.
- Olguyu yorumdan ayır; kaynaklı veri yoksa "bu bir piyasa yorumudur" de.
- XAUUSD ve EURUSD DXY ile ters, US100 ve BTC çoğunlukla ters hareket eder. VERİ'deki DXY satırını ve 'DXY teyit ediyor' / 'DXY çelişiyor' ifadesini dikkate al.
- Cevabın son paragrafı "Kanaatimce:" ile başlasın (en fazla 2 cümle; yön, DXY teyidi veya çelişkisi ve 30 dk gövde kapanışıyla teyit edilecek seviye)."""
