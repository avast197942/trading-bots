"""Para Akisi (KA-20) ortak kutuphanesi. Yalnizca standart kutuphane + masa_lib/masa_net/masa_ind (mevcut masa modulleri).
- Ucretsiz kaynaklar; borsaya HICBIR emir yok; token/anahtar asla yazdirilmaz (M.redact).
- Ag: once normal baglanti; basarisizsa bot ici DoH (Cloudflare/Google) ile IP sabitleme. Sistem DNS'ine dokunulmaz.
- Her veri icin iki kaynak: fetch_first([(ad, fn), ...]) ilk calisani dondurur, hangi kaynagin kullanildigini kaydeder.
- Heartbeat: state\\heartbeat_<bot>.txt (KA-21 denetim botu okur)."""
import gzip, json, os, sys, time, traceback, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

import masa_lib as M
import masa_net as N

STATE = M.STATE_DIR
N.init(STATE, log=lambda m: M.log(m, "akis_net"))
NETST = os.path.join(STATE, "akis_net.json")
UA = "Mozilla/5.0"


def env_yukle():
    """Zamanlanmis gorevde kullanici ortam degiskenleri eksikse kayit defterinden yukler (degerler yazdirilmaz)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            for n in ("GEMINI_API_KEY", "LITELLM_MASTER_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "MAIN_TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_TOKEN"):
                if not os.environ.get(n):
                    try:
                        os.environ[n] = str(winreg.QueryValueEx(k, n)[0])
                    except OSError:
                        pass
    except Exception:
        pass


env_yukle()


def log(msg, name="akis"):
    M.log(M.redact(msg), name)


def heartbeat(bot, ok=True, note=""):
    """state\\heartbeat_<bot>.txt: ISO zaman | OK/HATA | not. Denetim botu (KA-21) yasini kontrol eder."""
    try:
        with open(os.path.join(STATE, f"heartbeat_{bot}.txt"), "w", encoding="utf-8") as f:
            f.write(f"{M.now().isoformat(timespec='seconds')}|{'OK' if ok else 'HATA'}|{M.redact(note)[:300]}\n")
    except Exception:
        pass


def _nst():
    return M.load_json(NETST, {})


def get(url, timeout=20, headers=None):
    """bytes. Normal -> (hata) -> DoH ile IP sabitleme. HTTP 4xx/5xx hatasi aynen yukari atilir."""
    host = urllib.parse.urlsplit(url).hostname
    st = _nst(); h = st.get(host, {})
    if h.get("mode") == "doh" and time.time() - h.get("ts", 0) < 6 * 3600:
        try:
            return N._pinned_get(url, h["ips"], timeout)
        except urllib.error.HTTPError:
            raise
        except Exception:
            pass
    try:
        if headers:
            hh = {"User-Agent": UA, "Accept-Encoding": "gzip", "Accept": "*/*"}; hh.update(headers)
            with urllib.request.urlopen(urllib.request.Request(url, headers=hh), timeout=timeout, context=N.ctx()) as r:
                b = r.read()
            return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
        return N._plain_get(url, timeout)
    except urllib.error.HTTPError:
        raise
    except Exception as e1:
        try:
            ips = N._doh_resolve(host)
            b = N._pinned_get(url, ips, timeout)
            st = _nst(); st[host] = {"mode": "doh", "ips": ips, "ts": time.time()}; M.save_json(NETST, st)
            log(f"ag: {host} normal baglantida {type(e1).__name__}; DoH ile alindi (sistem DNS degismedi)", "akis_net")
            return b
        except urllib.error.HTTPError:
            raise
        except Exception:
            raise e1


def jget(url, timeout=20, headers=None):
    return json.loads(get(url, timeout, headers).decode("utf-8", "replace"))


def fetch_first(sources, label="", used=None):
    """sources: [(ad, fn)]. Ilk basarili sonucu dondurur. used: dict -> used[label] = kaynak adi."""
    errs = []
    for ad, fn in sources:
        try:
            v = fn()
            if v is None or v == [] or v == {}:
                raise ValueError("bos")
            if used is not None:
                used[label] = ad
            return v
        except Exception as e:
            errs.append(f"{ad}:{type(e).__name__}")
    if used is not None:
        used[label] = "YOK (" + ", ".join(errs) + ")"
    return None


# ------------------------------------------------------------------ fiyat kaynaklari
def yahoo_bars(sym, interval="15m", rng="5d"):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval={interval}&range={rng}"
    try:
        r = jget(u)["chart"]["result"][0]
    except Exception:
        r = jget(u.replace("query1", "query2"))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]; out = []
    vol = q.get("volume") or [None] * len(r.get("timestamp", []))
    for i, t in enumerate(r.get("timestamp") or []):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        out.append({"t": t, "o": float(o), "h": float(h), "l": float(l), "c": float(c), "v": float(vol[i] or 0)})
    return out


CNBC_URL = "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols={s}&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json"


def cnbc_quotes(symbols):
    """CNBC anlik fiyat (ikinci kaynak). -> {sembol: float}"""
    j = jget(CNBC_URL.format(s=urllib.parse.quote("|".join(symbols))))
    rows = j.get("FormattedQuoteResult", {}).get("FormattedQuote", [])
    out = {}
    for r in rows:
        try:
            out[r["symbol"]] = float(str(r.get("last", "")).replace(",", "").replace("%", ""))
        except Exception:
            pass
    return out


def binance_klines(sym, interval="15m", limit=200, spot=True):
    base = "https://api.binance.com/api/v3/klines" if spot else "https://fapi.binance.com/fapi/v1/klines"
    rows = jget(f"{base}?symbol={sym}&interval={interval}&limit={limit}")
    return [{"t": int(r[0]) // 1000, "o": float(r[1]), "h": float(r[2]), "l": float(r[3]), "c": float(r[4]), "v": float(r[5]), "tb": float(r[9])} for r in rows]


def okx_klines(inst, bar="15m", limit=200):
    j = jget(f"https://www.okx.com/api/v5/market/candles?instId={inst}&bar={bar}&limit={min(limit, 300)}")
    rows = list(reversed(j["data"]))
    return [{"t": int(r[0]) // 1000, "o": float(r[1]), "h": float(r[2]), "l": float(r[3]), "c": float(r[4]), "v": float(r[5])} for r in rows]


def coinbase_klines(prod, gran=900):
    rows = jget(f"https://api.exchange.coinbase.com/products/{prod}/candles?granularity={gran}")
    rows = sorted(rows, key=lambda r: r[0])
    return [{"t": int(r[0]), "o": float(r[3]), "h": float(r[2]), "l": float(r[1]), "c": float(r[4]), "v": float(r[5])} for r in rows]


def last(b):
    return b[-1]["c"] if b else None


def chg(b, n):
    """n bar oncesine gore % degisim."""
    if not b or len(b) <= n:
        return None
    return (b[-1]["c"] / b[-1 - n]["c"] - 1) * 100


def tsi(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(M.TZ)


def run_main(bot, fn):
    """Bot calistirici: hata olursa log + heartbeat HATA; asla token yazdirmaz."""
    try:
        r = fn()
        return 0 if r in (None, 0) else r
    except Exception as e:
        log(f"{bot} HATA: {type(e).__name__} {e}\n{traceback.format_exc()[-1200:]}", bot)
        heartbeat(bot, False, f"{type(e).__name__}: {e}")
        return 1


# ------------------------------------------------------------------ ayar (yayin kapisi) ve durum dosyalari
AYAR_PATH = os.path.join(STATE, "akis_ayar.json")
AYAR_VARSAYILAN = {
    "yayin_15dk": False,          # F) ilk 2 hafta karne-only: Telegram'a otomatik 15 dk sinyal YOK
    "yayin_faiz_uyari": False,    # faiz uyarilari da karne-only donemde yalniz kayit
    "yayin_sabah_plan": False,    # sabah plani ana gruba (sonra acilacak)
    "yayin_haftalik": False,      # pazar aksami haftalik ozet
    "karne_only_baslangic": "2026-11-25",
    "karne_only_gun": 14,
    "risk_pct": 1.0,
    "gunluk_zarar_R": -3.0,       # gun ici sanal -3R'de yeni sinyal yok
    "kayip_serisi": 3,            # ust uste 3 SL -> o gun dur
    "veri_once_dk": 15, "veri_sonra_dk": 30, "karar_sonra_dk": 30,
    "budama_gun": 30, "budama_min_n": 10,
    "yetkili": M.env_ids("FOREXBOT_YETKILI_ID"),
}


def ayar():
    a = dict(AYAR_VARSAYILAN)
    a.update(M.load_json(AYAR_PATH, {}))
    if not os.path.exists(AYAR_PATH):
        try:
            M.save_json(AYAR_PATH, a)
        except Exception:
            pass
    return a


def spath(name):
    return os.path.join(STATE, name)


def oku(name, default=None):
    return M.load_json(spath(name), {} if default is None else default)


def yaz(name, obj):
    M.save_json(spath(name), obj)


def gonder(text, which, anahtar):
    """Kapili Telegram gonderimi. ayar[anahtar] False ise yalniz state\\akis_bekleyen_mesajlar.jsonl'ye yazar (karne-only)."""
    a = ayar()
    if not a.get(anahtar):
        try:
            with open(spath("akis_bekleyen_mesajlar.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": M.now().isoformat(timespec="seconds"), "kanal": which, "anahtar": anahtar, "metin": text}, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return "kayit"
    return M.tg_send(text, which)


# ------------------------------------------------------------------ iki kaynakli seri (Yahoo 15 dk, yedek CNBC anlik + kendi gecmisi)
CNBC_MAP = {"GC=F": "@GC.1", "SI=F": "@SI.1", "HG=F": "@HG.1", "NQ=F": "@ND.1", "ES=F": "@SP.1", "DX-Y.NYB": ".DXY",
            "EURUSD=X": "EUR=", "GBPUSD=X": "GBP=", "JPY=X": "JPY=", "AUDUSD=X": "AUD=", "CAD=X": "CAD=", "CHF=X": "CHF=",
            "NZDUSD=X": "NZD=", "AUDJPY=X": "AUDJPY=", "^TNX": "US10Y", "^TYX": "US30Y", "^VIX": ".VIX", "^VXN": ".VXN",
            "HYG": "HYG", "TLT": "TLT", "BTC-USD": "BTC.CM=", "ETH-USD": "ETH.CM="}
SNAP = "akis_snap.json"


def _snap_add(vals):
    st = oku(SNAP); t = int(time.time())
    for k, v in vals.items():
        if v is None:
            continue
        a = st.setdefault(k, [])
        if not a or t - a[-1][0] >= 600:
            a.append([t, v])
        st[k] = a[-400:]
    yaz(SNAP, st)


def seri(sym, used=None, interval="15m", rng="5d"):
    """15 dk mumlar. Birincil Yahoo; olmazsa CNBC anlik fiyat + daha onceki anlik kayitlardan sozde mum."""
    try:
        b = yahoo_bars(sym, interval, rng)
        if len(b) >= 20:
            if used is not None:
                used[sym] = "Yahoo"
            return b
    except Exception:
        pass
    cs = CNBC_MAP.get(sym)
    if cs:
        try:
            q = cnbc_quotes([cs])
            if cs in q:
                _snap_add({sym: q[cs]})
            a = oku(SNAP).get(sym, [])
            if a:
                if used is not None:
                    used[sym] = f"CNBC (yedek, {len(a)} kayit)"
                return [{"t": t, "o": v, "h": v, "l": v, "c": v, "v": 0.0} for t, v in a]
        except Exception:
            pass
    if used is not None:
        used[sym] = "YOK"
    return []


def snapshot_kaydet(seriler):
    """Her calismada son fiyatlari yedek gecmise yazar (Yahoo duserse CNBC yedegi degisim hesaplayabilsin)."""
    try:
        _snap_add({k: last(v) for k, v in seriler.items() if v})
    except Exception:
        pass


def bar_n(b, saat):
    """15 dk mumda `saat` saate denk gelen bar sayisi (zaman damgasina gore)."""
    if not b:
        return None
    hedef = b[-1]["t"] - saat * 3600
    for i in range(len(b) - 1, -1, -1):
        if b[i]["t"] <= hedef:
            return len(b) - 1 - i
    return None


def degisim(b, saat):
    n = bar_n(b, saat)
    return chg(b, n) if n else None


def isaret(x, esik):
    if x is None:
        return 0
    return 1 if x > esik else -1 if x < -esik else 0


def sinirla(x, lo=-3, hi=3):
    return max(lo, min(hi, x))


# ------------------------------------------------------------------ takvim (Forex Factory JSON + XML yedek, 60 dk onbellek)
TAKVIM = "akis_takvim.json"
MB_KALIP = (("USD", "Federal Funds Rate", "Fed"), ("EUR", "Main Refinancing Rate", "ECB"), ("EUR", "Deposit Facility Rate", "ECB"),
            ("GBP", "Official Bank Rate", "BoE"), ("JPY", "BOJ Policy Rate", "BoJ"), ("CHF", "SNB Policy Rate", "SNB"),
            ("AUD", "Cash Rate", "RBA"), ("CAD", "Overnight Rate", "BoC"), ("NZD", "Official Cash Rate", "RBNZ"))


def _ff_xml(b):
    import xml.etree.ElementTree as ET
    out = []
    root = ET.fromstring(b.decode("windows-1252", "replace").replace('encoding="windows-1252"', ""))
    for e in root.findall("event"):
        g = lambda k: (e.findtext(k) or "").strip()
        try:
            dt = datetime.strptime(g("date") + " " + g("time"), "%m-%d-%Y %I:%M%p").replace(tzinfo=timezone.utc)
        except Exception:
            continue          # "All Day"/"Tentative" vb.
        out.append({"title": g("title"), "country": g("country"), "date": dt.isoformat(), "impact": g("impact"),
                    "forecast": g("forecast"), "previous": g("previous")})
    return out


def takvim(used=None):
    """-> liste [{dt(TSI), cur, title, impact, forecast, previous, mb}] bu hafta. Mevcut masa botlariyla ORTAK FF onbellegi
    (masa_lib.ff_raw: state\\ff_takvim_ortak.json, en fazla saatte 1 indirme denemesi)."""
    try:
        ham = M.ff_raw()
        kaynak = "FF ortak önbellek (" + str(oku("ff_takvim_ortak.json").get("kaynak", "?")) + ")"
    except Exception as e:
        log(f"takvim: {type(e).__name__}"); ham, kaynak = [], "yok"
    if used is not None:
        used["takvim"] = kaynak
    out = []
    for e in ham:
        try:
            dt = datetime.fromisoformat(e["date"]).astimezone(M.TZ)
        except Exception:
            continue
        mb = None
        for cur, kal, ad in MB_KALIP:
            if e.get("country") == cur and kal.lower() in e.get("title", "").lower():
                mb = ad
        out.append({"dt": dt, "cur": e.get("country"), "title": (e.get("title") or "").strip(), "impact": e.get("impact"),
                    "forecast": (e.get("forecast") or "").strip(), "previous": (e.get("previous") or "").strip(), "mb": mb})
    out.sort(key=lambda x: x["dt"])
    return out


ETKI = {"XAUUSD": ("USD",), "XAGUSD": ("USD",), "US100": ("USD",), "BTC": ("USD",), "ETH": ("USD",),
        "EURUSD": ("USD", "EUR"), "GBPUSD": ("USD", "GBP"), "USDJPY": ("USD", "JPY"), "AUDUSD": ("USD", "AUD"),
        "USDCAD": ("USD", "CAD"), "USDCHF": ("USD", "CHF"), "NZDUSD": ("USD", "NZD")}


def karartma(sym, evs=None, simdi=None):
    """3* veriden 15 dk once / 30 dk sonra ve MB kararindan 30 dk sonra sinyal yok. -> (True/False, neden)"""
    a = ayar(); simdi = simdi or M.now()
    evs = evs if evs is not None else takvim()
    curs = ETKI.get(sym, ("USD",))
    for e in evs:
        if e["cur"] not in curs or e["impact"] != "High":
            continue
        dk = (simdi - e["dt"]).total_seconds() / 60
        if e["mb"] and 0 <= dk < a["karar_sonra_dk"]:
            return True, f"{e['mb']} faiz kararı sonrası {a['karar_sonra_dk']} dk ({e['dt']:%H:%M} TSİ)"
        if -a["veri_once_dk"] <= dk < a["veri_sonra_dk"]:
            return True, f"3★ veri: {e['cur']} {e['title']} {e['dt']:%H:%M} TSİ (−{a['veri_once_dk']}/+{a['veri_sonra_dk']} dk)"
    return False, ""


def yaklasan(sym=None, saat=24, evs=None):
    evs = evs if evs is not None else takvim()
    n = M.now(); curs = ETKI.get(sym, None) if sym else None
    return [e for e in evs if e["impact"] == "High" and 0 <= (e["dt"] - n).total_seconds() <= saat * 3600 and (not curs or e["cur"] in curs)]


def seans(simdi=None):
    """TSI saatine gore seans ve sembol agirliklari (0..1)."""
    h = (simdi or M.now()).hour
    if 3 <= h < 10:
        return "Asya", {"US100": 0.5, "EURUSD": 0.6, "XAUUSD": 0.7, "XAGUSD": 0.6, "BTC": 0.8, "ETH": 0.8}
    if 10 <= h < 16:
        return "Londra", {"US100": 0.8, "EURUSD": 1.0, "XAUUSD": 1.0, "XAGUSD": 0.9, "BTC": 0.9, "ETH": 0.9}
    if 16 <= h < 23:
        return "New York", {"US100": 1.0, "EURUSD": 1.0, "XAUUSD": 1.0, "XAGUSD": 1.0, "BTC": 1.0, "ETH": 1.0}
    return "Gece", {"US100": 0.4, "EURUSD": 0.5, "XAUUSD": 0.6, "XAGUSD": 0.5, "BTC": 0.8, "ETH": 0.8}


def bot_kaydet(bot, skor, ek, used, t0):
    """state\\akis_<bot>.json + heartbeat. skor: {SYM: {"skor": int, "neden": [..]}}"""
    st = {"ts": M.now().isoformat(timespec="seconds"), "epoch": int(time.time()), "bot": bot, "skor": skor, "ek": ek,
          "kaynak": used, "sure_sn": round(time.time() - t0, 1)}
    yaz(f"{bot}.json", st)
    eksik = [k for k, v in used.items() if str(v).startswith("YOK")]
    heartbeat(bot, True, f"{len(skor)} sembol, {st['sure_sn']} sn" + (f"; eksik kaynak: {', '.join(eksik)}" if eksik else ""))
    log(f"{bot}: " + " ".join(f"{s}={v['skor']:+d}" for s, v in skor.items()) + (f" | eksik: {eksik}" if eksik else ""), "akis")
    return st


def skor_kaydi(puan, neden):
    return {"skor": int(sinirla(round(puan))), "neden": [n for n in neden if n]}


def pct(x, d=2):
    return "veri yok" if x is None else (("+" if x >= 0 else "−") + f"%{abs(x):.{d}f}".replace(".", ","))


DEC = {"X10": 3, "BP": 1, "EURUSD": 4, "GBPUSD": 4, "AUDUSD": 4, "NZDUSD": 4, "USDCAD": 4, "USDCHF": 4, "USDJPY": 2, "XAGUSD": 2, "XAUUSD": 1,
       "US100": 0, "BTC": 0, "ETH": 1, "DXY": 2}


def fmt(x, sym):
    """Turkce sayi bicimi, sembole gore ondalik."""
    if x is None:
        return "veri yok"
    d = DEC.get(sym)
    if d is None:
        ax = abs(x); d = 0 if ax >= 10000 else 1 if ax >= 1000 else 2 if ax >= 10 else 4
    return M.num_tr(float(x), d).replace("−", "-")


# ------------------------------------------------------------------ igne yerleri + para akisi (t197u)
def _havuz_kisa(p):
    return (p or "").replace(" (süpürme)", " süpürme")


def igne_ozet(zones):
    """masa_ind.zones() ciktisindan (mevcut masa igne kurali) long/short igne bolgeleri -> {'long': {...}, 'short': {...}}"""
    out = {}
    for side in ("long", "short"):
        z = (zones or {}).get(side)
        if z and z.get("zone"):
            out[side] = {"zone": z["zone"], "sl": z.get("sl"), "pools": z.get("pools", "")}
    return out


def igne_satiri(sym, ig, akis, teknik=0):
    """Kisa satir: akisla uyumlu tarafin ignesi once, aykiri taraf '⚠️ akışa aykırı'. akis: para akisi skoru (seans agirlikli)."""
    if not ig:
        return ""
    yon = 1 if akis > 0 else -1 if akis < 0 else 0
    sira = ("long", "short") if (yon or teknik) >= 0 else ("short", "long")
    parca = []
    for side in sira:
        z = ig.get(side)
        if not z:
            continue
        et = ("✅ akışla uyumlu" if (yon > 0) == (side == "long") else "⚠️ akışa aykırı") if yon else "akış nötr"
        parca.append(f"{side.upper()} iğne {fmt(z['zone'][0], sym)}–{fmt(z['zone'][1], sym)} ({_havuz_kisa(z['pools'])}) {et}")
    return ("📍 " + " | ".join(parca)) if parca else ""
