"""📈 İşlem Kontrol Botu - çekirdek (yalnızca standart kütüphane; ücretsiz modeller; borsaya emir yok).

Görüntüden (veya metinden) işlemi okur: enstrüman, yön, giriş, SL, TP. Rakamların hepsi GERÇEK veriden (Yahoo, günlük + haftalık mum)
koddan hesaplanır; görüntü yalnızca işlemi tanımlamak içindir. Çıktı Türkçe: öneri (AL/SAT, UYGUNDUR, BEKLE, UYGUN DEĞİLDİR), risk seviyesi,
günlük/haftalık destek-direnç, muhtemel iğne seviyeleri (likidite havuzu), DXY durumu, gösterge kontrol listesi.
Kullanım (PC):  uv run --python 3.11 --no-project --with tzdata islem_kontrol.py --foto resim.png --dry-run
                islem_kontrol.py --sembol XAUUSD --yon long --giris 3750 --sl 3730 --tp 3800,3850
Ortam: GEMINI_API_KEY (görüntü okuma, ücretsiz), LITELLM_MASTER_KEY (isteğe bağlı yedek), masa_lib ortamı (DXY, takvim).
"""
import base64, json, math, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

import masa_lib as M, masa_ind as I, masa_report as R


def env_yukle():
    """Windows kullanıcı ortam değişkenleri bu işlemde yoksa (Open WebUI/zamanlanmış görev) kayıt defterinden yükler. Değerler asla yazdırılmaz."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            for n in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "LITELLM_MASTER_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "MAIN_TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_TOKEN"):
                if not os.environ.get(n):
                    try:
                        os.environ[n] = str(winreg.QueryValueEx(k, n)[0])
                    except OSError:
                        pass
    except Exception:
        pass


env_yukle()
from masa_lib import num_tr, pct_s

AD = "📈 İşlem Kontrol Botu"
NOT = "Araştırma amaçlıdır, yatırım tavsiyesi değildir. Emir verilmez; kararı ve riski siz yönetirsiniz."

# ------------------------------------------------------------------ sembol çözümleme
CCY = {"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "TRY", "SEK", "NOK", "DKK", "PLN", "MXN", "ZAR", "SGD", "HKD", "CNH", "CNY", "HUF", "CZK"}
CRYPTO = {"BTC", "ETH", "SOL", "XRP", "BNB", "ADA", "DOGE", "AVAX", "DOT", "LINK", "LTC", "TRX", "MATIC", "POL", "SHIB", "TON", "ATOM", "UNI", "NEAR",
          "APT", "ARB", "OP", "SUI", "PEPE", "INJ", "FIL", "ETC", "XLM", "BCH", "HBAR", "AAVE", "ALGO", "XMR", "TAO", "WLD", "SEI", "RUNE", "FET", "RNDR"}
# ad -> (yahoo, görünen ad, tür, dxy ilişkisi)  dxy: ters | düz | yok
_AL = {}


def _a(names, yahoo, ad, tur, dxy):
    for n in names.split():
        _AL[n] = (yahoo, ad, tur, dxy)


_a("XAUUSD XAU GOLD ALTIN GC GOLDM", "GC=F", "Altın (XAUUSD)", "vadeli", "ters")
_a("XAGUSD XAG SILVER GUMUS GÜMÜŞ SI", "SI=F", "Gümüş (XAGUSD)", "vadeli", "ters")
_a("XPTUSD PLATIN PLATINUM PL", "PL=F", "Platin", "vadeli", "ters")
_a("XPDUSD PALLADIUM PA", "PA=F", "Paladyum", "vadeli", "ters")
_a("US100 NAS100 NASDAQ NDX USTEC NQ NAS100USD NASDAQ100", "NQ=F", "Nasdaq 100 (US100)", "vadeli", "ters")
_a("US500 SPX500 SPX SP500 ES US500USD", "ES=F", "S&P 500 (US500)", "vadeli", "ters")
_a("US30 DJ30 DOW DJI WS30 YM DOWJONES US30USD", "YM=F", "Dow Jones (US30)", "vadeli", "ters")
_a("US2000 RUSSELL RTY RUSSELL2000", "RTY=F", "Russell 2000", "vadeli", "ters")
_a("GER40 GER30 DE40 DE30 DAX GERMANY40 DAX40", "^GDAXI", "DAX 40", "endeks", "yok")
_a("UK100 FTSE FTSE100", "^FTSE", "FTSE 100", "endeks", "yok")
_a("FRA40 CAC CAC40 FR40", "^FCHI", "CAC 40", "endeks", "yok")
_a("JP225 JPN225 NIKKEI NIKKEI225 N225 NK225", "^N225", "Nikkei 225", "endeks", "yok")
_a("HK50 HSI HANGSENG", "^HSI", "Hang Seng", "endeks", "yok")
_a("EU50 STOXX50 STOXX50E", "^STOXX50E", "Euro Stoxx 50", "endeks", "yok")
_a("AUS200 ASX200", "^AXJO", "ASX 200", "endeks", "yok")
_a("BIST100 XU100 BIST", "XU100.IS", "BIST 100", "endeks", "yok")
_a("USOIL WTI CL XTIUSD OIL CRUDEOIL CRUDE WTIUSD", "CL=F", "WTI Petrol", "vadeli", "yok")
_a("UKOIL BRENT XBRUSD BRENTOIL BZ", "BZ=F", "Brent Petrol", "vadeli", "yok")
_a("NGAS NATGAS NG XNGUSD NATURALGAS", "NG=F", "Doğalgaz", "vadeli", "yok")
_a("COPPER HG XCUUSD BAKIR", "HG=F", "Bakır", "vadeli", "yok")
_a("DXY USDX DOLARENDEKSI", "DX-Y.NYB", "DXY (Dolar Endeksi)", "endeks", "yok")
_SUFIX = re.compile(r"(\.[A-Z]{1,5}|\+|_[A-Z]{1,5}|MICRO|PRO|ECN|CASH|M|R|C|I|X)$")


def _temiz(s):
    s = (s or "").upper().strip()
    s = s.replace("İ", "I").replace("Ş", "S").replace("Ğ", "G").replace("Ü", "U").replace("Ö", "O").replace("Ç", "C")
    s = re.sub(r"^(OANDA|FX|FXCM|FOREXCOM|CAPITALCOM|PEPPERSTONE|ICMARKETS|BINANCE|BYBIT|COINBASE|BITSTAMP|TVC|OKX|BLACKBULL|VANTAGE|XM)[:!]", "", s)
    s = re.sub(r"[\s/#\-_]", "", s) if not re.search(r"\.[A-Z]{1,3}$", s) else re.sub(r"[\s/#\-_]", "", s)
    return s


def _adaylar(ham):
    s = _temiz(ham)
    out = [s]
    t = s
    for _ in range(2):
        m = _SUFIX.search(t)
        if m and len(t) - len(m.group(0)) >= 3:
            t = t[:m.start()]; out.append(t)
    return [x for i, x in enumerate(out) if x and x not in out[:i]]


def sembol_coz(ham, log=None):
    """-> dict(yahoo, ad, tur, dxy, ham) veya None. Kısıtlama yok: forex, metal, endeks, emtia, kripto, hisse (BIST dahil)."""
    for s in _adaylar(ham):
        if s in _AL:
            y, ad, tur, dxy = _AL[s]
            return {"yahoo": y, "ad": ad, "tur": tur, "dxy": dxy, "ham": ham, "kod": s}
        for suf in ("USDT", "USDC", "USD", "PERP", ""):
            if suf and s.endswith(suf):
                b = s[:-len(suf)]
            elif suf == "":
                b = s
            else:
                continue
            if b in CRYPTO:
                return {"yahoo": f"{b}-USD", "ad": f"{b}/USD", "tur": "kripto", "dxy": "ters", "ham": ham, "kod": s}
        if len(s) == 6 and s[:3] in CCY and s[3:] in CCY:
            b, q = s[:3], s[3:]
            dxy = "ters" if q == "USD" else "düz" if b == "USD" else "yok"
            return {"yahoo": f"{s}=X", "ad": f"{b}/{q}", "tur": "forex", "dxy": dxy, "ham": ham, "kod": s}
    # genel: hisse / ETF / bilinmeyen -> Yahoo'da dene, olmazsa Yahoo aramasıyla bul
    for s in _adaylar(ham):
        for tk in (s, s + ".IS"):
            if _var_mi(tk):
                return {"yahoo": tk, "ad": tk, "tur": "hisse", "dxy": "yok", "ham": ham, "kod": s}
    try:
        u = "https://query2.finance.yahoo.com/v1/finance/search?quotesCount=5&newsCount=0&q=" + urllib.parse.quote(str(ham))
        q = M.http(u, timeout=15, retries=1).get("quotes") or []
        for x in q:
            if x.get("symbol") and _var_mi(x["symbol"]):
                return {"yahoo": x["symbol"], "ad": x.get("shortname") or x["symbol"], "tur": "hisse", "dxy": "yok", "ham": ham, "kod": x["symbol"]}
    except Exception as e:
        if log:
            log("sembol arama hatası " + type(e).__name__)
    return None


def _var_mi(tk):
    try:
        r = M.http(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(tk)}?interval=1d&range=5d", timeout=15, retries=0)["chart"]["result"]
        return bool(r and r[0]["meta"].get("regularMarketPrice"))
    except Exception:
        return False


# ------------------------------------------------------------------ biçim
def dec_of(x):
    ax = abs(x)
    return 0 if ax >= 20000 else 1 if ax >= 1000 else 2 if ax >= 100 else 3 if ax >= 10 else 4 if ax >= 1 else 5


def fp(x, ref=None):
    """Fiyat biçimi (Türkçe: 3.771,6)."""
    if x is None:
        return "veri yok"
    return num_tr(float(x), dec_of(ref if ref else x)).replace("−", "-")


def f2(x, d=1):
    return "veri yok" if x is None else num_tr(float(x), d)


# ------------------------------------------------------------------ ek göstergeler
def bollinger(c, n=20, k=2.0):
    if len(c) < n + 5:
        return None
    def one(w):
        m = sum(w) / n; sd = math.sqrt(sum((x - m) ** 2 for x in w) / n); return m, sd
    m, sd = one(c[-n:]); up, lo = m + k * sd, m - k * sd
    bws = []
    for i in range(n, len(c) + 1):
        mm, ss = one(c[i - n:i]); bws.append(2 * k * ss / mm if mm else 0)
    bw = bws[-1]; last = bws[-120:]
    return {"mid": m, "up": up, "lo": lo, "pb": (c[-1] - lo) / (up - lo) if up > lo else 0.5, "bw": bw, "rank": sum(1 for x in last if x <= bw) / len(last)}


def ichimoku(b):
    n = len(b)
    if n < 80:
        return None
    def mid(i, p):
        seg = b[i - p + 1:i + 1]
        return (max(x["h"] for x in seg) + min(x["l"] for x in seg)) / 2
    i = n - 1; t, k = mid(i, 9), mid(i, 26); j = i - 26
    sa, sb = (mid(j, 9) + mid(j, 26)) / 2, mid(j, 52)
    fa, fb = (t + k) / 2, mid(i, 52)
    c = b[-1]["c"]
    pos = "bulutun üstünde" if c > max(sa, sb) else "bulutun altında" if c < min(sa, sb) else "bulutun içinde"
    return {"tenkan": t, "kijun": k, "sa": sa, "sb": sb, "top": max(sa, sb), "bot": min(sa, sb), "pos": pos,
            "gelecek": "yükseliş bulutu" if fa > fb else "düşüş bulutu", "chikou": "fiyatın üstünde" if c > b[-27]["c"] else "fiyatın altında", "tk": "Tenkan>Kijun" if t > k else "Tenkan<Kijun"}


def adx(b, n=14):
    if len(b) < 2 * n + 3:
        return None
    tr, pd, md = [], [], []
    for i in range(1, len(b)):
        up = b[i]["h"] - b[i - 1]["h"]; dn = b[i - 1]["l"] - b[i]["l"]
        pd.append(up if up > dn and up > 0 else 0.0); md.append(dn if dn > up and dn > 0 else 0.0)
        tr.append(max(b[i]["h"] - b[i]["l"], abs(b[i]["h"] - b[i - 1]["c"]), abs(b[i]["l"] - b[i - 1]["c"])))
    st, sp, sm = sum(tr[:n]), sum(pd[:n]), sum(md[:n]); dx = []
    for i in range(n, len(tr) + 1):
        if i > n:
            st = st - st / n + tr[i - 1]; sp = sp - sp / n + pd[i - 1]; sm = sm - sm / n + md[i - 1]
        dip, dim = 100 * sp / st if st else 0, 100 * sm / st if st else 0
        dx.append((100 * abs(dip - dim) / (dip + dim) if dip + dim else 0, dip, dim))
    a = sum(x[0] for x in dx[:n]) / n
    for x in dx[n:]:
        a = (a * (n - 1) + x[0]) / n
    return {"adx": a, "dip": dx[-1][1], "dim": dx[-1][2]}


def fvg(b, last, look=40):
    """Dolmamış günlük FVG (adil değer boşluğu): fiyatın altında boğa, üstünde ayı. -> (alt_boga, ust_ayi)"""
    bull = bear = None
    n = len(b)
    for i in range(max(2, n - look), n - 1):
        lo_gap, hi_gap = b[i - 2]["h"], b[i]["l"]
        if hi_gap > lo_gap and min(x["l"] for x in b[i + 1:]) > lo_gap and hi_gap < last:
            bull = (lo_gap, hi_gap)
        lo2, hi2 = b[i]["h"], b[i - 2]["l"]
        if hi2 > lo2 and max(x["h"] for x in b[i + 1:]) < hi2 and lo2 > last:
            if bear is None:
                bear = (lo2, hi2)
    return bull, bear


def sweep(d):
    """Son kapanmış mum önceki 10 günün tepe/dibini süpürüp geri mi döndü (stop avı)?"""
    if len(d) < 14:
        return None
    x = d[-2]; prev = d[-12:-2]
    ph, pl = max(p["h"] for p in prev), min(p["l"] for p in prev)
    if x["h"] > ph and x["c"] < ph:
        return ("ayı", f"dünkü mum üstteki likiditeyi süpürüp geri döndü (stop avı, ayı işareti)")
    if x["l"] < pl and x["c"] > pl:
        return ("boğa", f"dünkü mum alttaki likiditeyi süpürüp geri döndü (stop avı, boğa işareti)")
    return None


def haftalik_analiz(w, live):
    if not w or len(w) < 30:
        return None
    cl = [x["c"] for x in w[:-1]] + [live]
    e20, e50 = I.ema(cl, 20)[-1], (I.ema(cl, 50)[-1] if len(cl) >= 50 else None)
    r, m = I.rsi(cl), I.macd(cl)
    st, ev, _ = I.structure(w)
    sc = 0
    sc += 1 if live > e20 else -1
    if e50 is not None:
        sc += 1 if e20 > e50 else -1
    if r is not None:
        sc += 1 if r > 52 else -1 if r < 48 else 0
    if m:
        sc += 1 if m[2] > 0 else -1
    sc += 1 if st.startswith("yüks") else -1 if st.startswith("düş") else 0
    bias = "boğa" if sc >= 2 else "ayı" if sc <= -2 else "yatay"
    hs, ls = I.swings(w[:-1], 2)
    return {"ema20": e20, "ema50": e50, "rsi": r, "macd": m, "struct": st, "event": ev, "score": sc, "bias": bias,
            "ichi": ichimoku(w), "bb": bollinger(cl), "atr": I.atr(w[:-1]), "hs": [p for _, p in hs[-4:]], "ls": [p for _, p in ls[-4:]],
            "h52": max(x["h"] for x in w[-52:]), "l52": min(x["l"] for x in w[-52:]), "pivot": I.pivots(w[-2]["h"], w[-2]["l"], w[-2]["c"])}


# ------------------------------------------------------------------ veri
_CACHE = {}


def veri_al(tk, log=None):
    """-> (günlük, haftalık, canlı). Yahoo; son mum canlı (bitmemiş) olabilir."""
    k = tk
    if k in _CACHE and time.time() - _CACHE[k][0] < 120:
        return _CACHE[k][1]
    d, live = M.yahoo(tk, "1d", "2y")
    try:
        w, _ = M.yahoo(tk, "1wk", "5y")
    except Exception as e:
        w = []
        if log:
            log("haftalık veri alınamadı " + type(e).__name__)
    out = (d, w, float(live) if live else d[-1]["c"])
    _CACHE[k] = (time.time(), out)
    return out


def kaydir(b, off):
    return [{"t": x["t"], "o": x["o"] + off, "h": x["h"] + off, "l": x["l"] + off, "c": x["c"] + off} for x in b]


# ------------------------------------------------------------------ görüntü okuma
GORSEL_ISTEM = """Bu bir trading grafiği / işlem ekran görüntüsü (TradingView, MetaTrader, cTrader, Binance, borsa uygulaması vb.). SADECE görüntüde AÇIKÇA görünen bilgiyi oku, tahmin etme ya da uydurma. Görünmeyen alan null olsun.
Yalnızca şu JSON'u döndür (başka metin yok):
{"enstruman": "görünen sembol/ad, ör. XAUUSD, EURUSD, BTCUSDT, NAS100, THYAO",
 "yon": "long" | "short" | "belirsiz",
 "giris": sayı|null, "sl": sayı|null, "tp": [sayılar],
 "gorunen_fiyat": grafikteki son/güncel fiyat (sayı)|null,
 "zaman_dilimi": "ör. 15m, 1H, 4H, 1D" | null,
 "emin": "yüksek" | "orta" | "düşük",
 "gorsel_gozlem": "grafikte gördüğün yapıyı 2-3 kısa Türkçe cümleyle anlat (trend, görünen destek/direnç rakamları); yoksa null",
 "not": "belirsizlik veya okuyamadığın bir şey varsa kısa Türkçe not"}
Kurallar: sayıları nokta ondalıklı düz sayı yaz (3750.5). TradingView 'Long/Short Position' aracında hedef (Target/TP), stop (Stop/SL) ve giriş (entry) kutularını oku. Açık pozisyon tablosunda Buy/Al = long, Sell/Sat = short; Open/Giriş fiyatı = giris, S/L = sl, T/P = tp. Kullanıcı notunda yön veya seviye yazıyorsa onu da kullan."""

GEMINI_MODELLER = ("gemini-flash-latest", "gemini-3.1-flash-lite", "gemini-3.5-flash")


def _json_ayikla(t):
    t = (t or "").strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < 0:
        raise ValueError("JSON yok")
    return json.loads(t[i:j + 1])


def _sayi(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return None


def _normalize(d):
    yon = str(d.get("yon") or "").lower()
    yon = "long" if yon in ("long", "buy", "al", "alış") else "short" if yon in ("short", "sell", "sat", "satış") else None
    tp = d.get("tp")
    tp = tp if isinstance(tp, list) else ([tp] if tp is not None else [])
    tp = [x for x in (_sayi(t) for t in tp) if x]
    return {"enstruman": (str(d.get("enstruman") or "").strip() or None), "yon": yon, "giris": _sayi(d.get("giris")), "sl": _sayi(d.get("sl")), "tp": tp,
            "gorunen_fiyat": _sayi(d.get("gorunen_fiyat")), "zaman_dilimi": d.get("zaman_dilimi"), "emin": d.get("emin") or "orta",
            "gorsel_gozlem": d.get("gorsel_gozlem"), "not": d.get("not")}


def gorsel_oku(img, mime="image/jpeg", not_metni="", log=None):
    """Görüntü (bytes, boş olabilir) + isteğe bağlı kullanıcı notu -> işlem alanları. Gemini (ücretsiz) -> LiteLLM yedek. Hata: RuntimeError."""
    log = log or (lambda m: None)
    prompt = GORSEL_ISTEM + (f"\n\nKullanıcı notu: {not_metni}" if not_metni else "")
    hatalar = []
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    parts = [{"text": prompt}]
    if img:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(img).decode()}})
    if key:
        for m in tuple(os.environ.get("ISLEM_KONTROL_GEMINI", "").split(",")) if os.environ.get("ISLEM_KONTROL_GEMINI") else GEMINI_MODELLER:
            for deneme in range(2):
                try:
                    body = {"contents": [{"role": "user", "parts": parts}],
                            "generationConfig": {"temperature": 0, "maxOutputTokens": 6000, "responseMimeType": "application/json"}}
                    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", data=json.dumps(body).encode(),
                                                 headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")
                    r = json.loads(urllib.request.urlopen(req, timeout=90).read().decode())
                    txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"] if not p.get("thought"))
                    out = _normalize(_json_ayikla(txt)); out["_model"] = "gemini:" + m
                    return out
                except Exception as e:
                    kod = getattr(e, "code", "")
                    hatalar.append(f"{m}:{type(e).__name__}{kod}")
                    if kod in (404, 400, 403):
                        break
                    time.sleep(2 * (deneme + 1))
    else:
        hatalar.append("GEMINI_API_KEY yok")
    lk = (os.environ.get("LITELLM_MASTER_KEY") or "").strip()
    if lk and img:
        for m in ("uzun-belge", "gemini-pro"):
            try:
                body = {"model": m, "temperature": 0, "max_tokens": 4000,
                        "messages": [{"role": "user", "content": [{"type": "text", "text": prompt},
                                                                  {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(img).decode()}"}}]}]}
                req = urllib.request.Request(os.environ.get("LITELLM_URL", "http://127.0.0.1:4000").rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + lk}, method="POST")
                r = json.loads(urllib.request.urlopen(req, timeout=120).read().decode())
                out = _normalize(_json_ayikla(r["choices"][0]["message"]["content"])); out["_model"] = "litellm:" + m
                return out
            except Exception as e:
                hatalar.append(f"litellm {m}:{type(e).__name__}")
    raise RuntimeError("görüntü okunamadı (" + M.redact("; ".join(hatalar[-5:])) + ")")


# ------------------------------------------------------------------ seviyeler
ACIKLAMA = {"PDH": "dünün tepesi", "PDL": "dünün dibi", "PWH": "geçen haftanın tepesi", "PWL": "geçen haftanın dibi", "CWH": "bu haftanın tepesi", "CWL": "bu haftanın dibi",
            "EQH": "eşit tepeler (üstte stop birikir)", "EQL": "eşit dipler (altta stop birikir)", "PMH": "geçen ayın tepesi", "PML": "geçen ayın dibi",
            "CMH": "bu ayın tepesi", "CML": "bu ayın dibi"}


def _liste(items, last, atr, ref, yon, n=3):
    """items: [(px, ad)] -> fiyatın üstü/altı, 0.15 ATR içinde olanlar birleştirilir, n adet."""
    tol = 0.15 * atr
    if yon > 0:
        c = sorted([(p, a) for p, a in items if p > last + 0.03 * atr])
    else:
        c = sorted([(p, a) for p, a in items if p < last - 0.03 * atr], reverse=True)
    out = []
    for p, a in c:
        if out and abs(p - out[-1][0]) <= tol:
            out[-1] = (out[-1][0], out[-1][1] + " + " + a)
        else:
            out.append((p, a))
    return out[:n]


def seviyeler(an, wk, sem_ref):
    """günlük ve haftalık [(fiyat, ad)] listeleri (hepsi kod hesabı)."""
    last, a = an["last"], an["atr"]; pv = an["pivot"]
    gun = [(an["pdh"], "PDH"), (an["pdl"], "PDL"), (pv["P"], "Pivot"), (pv["R1"], "R1"), (pv["R2"], "R2"), (pv["S1"], "S1"), (pv["S2"], "S2"),
           (an["ema20"], "EMA20"), (an["ema50"], "EMA50")]
    if an.get("ema200"):
        gun.append((an["ema200"], "EMA200"))
    for r_, v in an["fib"]["lv"].items():
        if r_ in (0.382, 0.5, 0.618):
            gun.append((v, f"Fib {str(r_).replace('.', ',')}"))
    gun += [(an["gann"]["+45"], "Gann +45°"), (an["gann"]["-45"], "Gann -45°"), (an["gann"]["+90"], "Gann +90°"), (an["gann"]["-90"], "Gann -90°")]
    gun += [(pv["R3"], "R3"), (pv["S3"], "S3"), (an["gann"]["+135"], "Gann +135°"), (an["gann"]["-135"], "Gann -135°"), (an["gann"]["+180"], "Gann +180°"), (an["gann"]["-180"], "Gann -180°")]
    fbk = an["fib"]; rngf = fbk["hi"] - fbk["lo"]
    for ex in (1.272, 1.618):   # fiyat 60g aralığın dışına çıktıysa fib uzantıları
        gun += [(fbk["hi"] + (ex - 1) * rngf, f"Fib uzantı {str(ex).replace('.', ',')}"), (fbk["lo"] - (ex - 1) * rngf, f"Fib uzantı {str(ex).replace('.', ',')}")]
    mag = 10 ** math.floor(math.log10(max(last, 1e-9))); st = mag / 20
    base = round(last / st) * st
    gun += [(base + i * st, "yuvarlak seviye") for i in range(-3, 4)]
    if an.get("swing_hl"):
        gun += [(an["swing_hl"][0], "son swing tepe"), (an["swing_hl"][1], "son swing dip")]
    if an.get("ichi"):
        gun += [(an["ichi"]["kijun"], "Kijun"), (an["ichi"]["top"], "bulut üstü"), (an["ichi"]["bot"], "bulut altı")]
    if an.get("bb"):
        gun += [(an["bb"]["up"], "Bollinger üst"), (an["bb"]["lo"], "Bollinger alt")]
    hf = [(px, nm) for px, nm in an["zones"]["all_pools"] if any(t in nm for t in ("PW", "CW", "PM", "CM"))]
    hft = []
    if wk:
        wp = wk["pivot"]
        hft += [(wp["P"], "Hf. pivot"), (wp["R1"], "Hf. R1"), (wp["S1"], "Hf. S1"), (wp["R2"], "Hf. R2"), (wp["S2"], "Hf. S2"),
                (wk["ema20"], "Hf. EMA20"), (wk["h52"], "52 hf. tepe"), (wk["l52"], "52 hf. dip")]
        if wk["ema50"]:
            hft.append((wk["ema50"], "Hf. EMA50"))
        hft += [(p, "Hf. swing tepe") for p in wk["hs"]] + [(p, "Hf. swing dip") for p in wk["ls"]]
        if wk.get("ichi"):
            hft += [(wk["ichi"]["kijun"], "Hf. Kijun"), (wk["ichi"]["top"], "Hf. bulut üstü"), (wk["ichi"]["bot"], "Hf. bulut altı")]
    for px, nm in hf:
        hft.append((px, nm))
    return gun, hft


# ------------------------------------------------------------------ DXY ilişkisi
def dxy_iliski(sem, yon, dxy):
    """-> (rel teyit|celisiyor|notr|yok, güçlü mü, açıklama). yon: long|short|None. Mevcut masa kuralıyla aynı mantık."""
    if not dxy or sem["dxy"] == "yok" or sem["tur"] == "hisse":
        return "yok", False, ""
    ters = sem["dxy"] == "ters"
    up, dn = dxy.get("state") == "güçleniyor", dxy.get("state") == "zayıflıyor"
    sup, sdn = dxy.get("strong_up"), dxy.get("strong_down")
    if yon is None:
        return "notr", False, ""
    uyum_up = (yon == "long") != ters   # DXY yükselince bu yön desteklenir mi
    if (sup and uyum_up) or (sdn and not uyum_up):
        return "teyit", True, "DXY güçlü şekilde işlem yönünü destekliyor"
    if (sup and not uyum_up) or (sdn and uyum_up):
        return "celisiyor", True, "DXY güçlü şekilde işlem yönüne ters"
    if (up and uyum_up) or (dn and not uyum_up):
        return "teyit", False, "DXY işlem yönünü destekliyor"
    if (up and not uyum_up) or (dn and uyum_up):
        return "celisiyor", False, "DXY işlem yönüne ters"
    return "notr", False, "DXY yatay, net destek ya da çelişki yok"


def haber_riski(sem, now, log=None):
    """Önümüzdeki 24 saatteki 3★ ABD/EUR verileri -> (en yakın saat farkı|None, metin)."""
    if sem["tur"] == "hisse":
        return None, ""
    try:
        c = _CACHE.get("__ff__")
        if c and time.time() - c[0] < 1800:
            allev = c[1]
        else:
            allev = M.ff_events(); _CACHE["__ff__"] = (time.time(), allev)
        evs = [e for e in allev if 0 <= (e["dt"] - now).total_seconds() <= 24 * 3600]
    except Exception as e:
        if log:
            log("takvim hatası " + type(e).__name__)
        return None, ""
    if not evs:
        return None, ""
    h = (evs[0]["dt"] - now).total_seconds() / 3600
    return h, "; ".join(f"{e['dt']:%d.%m %H:%M} {e['cur']} {e['title']}" for e in evs[:3])


# ------------------------------------------------------------------ analiz + karar
def analiz(sem, isl, gf=None, log=None, simdi=None):
    """sem: sembol_coz çıktısı; isl: işlem dict (yon, giris, sl, tp[]). -> sonuç dict (rakamlar koddan)."""
    log = log or (lambda m: None)
    simdi = simdi or M.now()
    d, w, live = veri_al(sem["yahoo"], log)
    res = {"sem": sem, "uyari": []}
    if len(d) < 60:
        raise RuntimeError("yetersiz veri (" + str(len(d)) + " günlük mum)")
    son = datetime.fromtimestamp(d[-1]["t"], timezone.utc)
    yas = (datetime.now(timezone.utc) - son).days
    if yas > 6:
        res["uyari"].append(f"veri eski görünüyor (son mum {yas} gün önce)")
    off = 0.0
    if gf and sem["tur"] == "vadeli" and 0.0003 < abs(gf / live - 1) <= 0.025:
        off = gf - live
        d, w, live = kaydir(d, off), kaydir(w, off), live + off
        res["uyari"].append(f"kaynak vadeli kontrat fiyatı; grafikteki fiyata ({fp(gf)}) göre tüm seviyeler {num_tr(off, 2)} puan kaydırıldı")
    elif gf and abs(gf / live - 1) > 0.025:
        res["uyari"].append(f"grafikteki fiyat ({fp(gf)}) ile veri kaynağı ({fp(live)}) %{abs(gf / live - 1) * 100:.1f} farklı; enstrüman/kontrat farklı olabilir")
    res["off"] = off
    pairs = []
    dxy, dsrc = None, None
    if sem["tur"] != "hisse":
        try:
            dd, dl, dsrc = M.dxy_bars(log=log)
            if dd:
                dxy = I.dxy_from_bars(dd, dl); dxy["src"] = dsrc
                if sem["dxy"] == "ters":
                    pairs.append(("DXY", dd, True))
        except Exception as e:
            log("DXY hatası " + type(e).__name__)
    key = re.sub(r"[^A-Z0-9]", "", sem["kod"].upper())[:12] or "X"
    an = I.analyze(key, d, False, live, pairs)
    if "error" in an:
        raise RuntimeError(an["error"])
    cl = [x["c"] for x in d[:-1]] + [live]
    an["bb"] = bollinger(cl); an["ichi"] = ichimoku(d[:-1] + [dict(d[-1], c=live)]); an["adx"] = adx(d[:-1])
    an["fvg"] = fvg(d[:-1], live); an["sweep"] = sweep(d)
    atrs = [I.atr(d[:i]) for i in range(max(30, len(d) - 100), len(d))]
    atrs = [x for x in atrs if x]
    an["atr_oran"] = (an["atr"] / live) / (sorted(a / live for a in atrs)[len(atrs) // 2]) if atrs else None
    hi60 = max(x["h"] for x in d[-61:-1]); lo60 = min(x["l"] for x in d[-61:-1])
    an["eq"] = (hi60 + lo60) / 2; an["rng60"] = (hi60, lo60)
    wk = haftalik_analiz(w, live)
    res.update(an=an, wk=wk, dxy=dxy, live=live, d=d)
    gun, hft = seviyeler(an, wk, sem)
    a = an["atr"]
    res["lv_gun"] = (_liste(gun, live, a, live, +1, 3), _liste(gun, live, a, live, -1, 3))
    wa = (wk["atr"] if wk and wk.get("atr") else a * 2.2)
    res["lv_hft"] = (_liste(hft, live, wa * 0.5, live, +1, 3), _liste(hft, live, wa * 0.5, live, -1, 3))
    ham, why = I.decision(an)
    act, wait = R._act(ham)
    over = False
    if act in ("AL", "SAT") and dxy and sem["dxy"] != "yok" and sem["tur"] != "hisse":
        rel_bot, g_bot, _t = dxy_iliski(sem, "long" if act == "AL" else "short", dxy)
        over = rel_bot == "celisiyor" and g_bot
    res["bot_gorus"] = {"karar_ham": act + (f" → {wait}" if wait else ""), "dxy_filtre": over, "bias": an["bias"], "skor": an["score"]}
    res["bot_gorus"]["act"] = "BEKLE" if over else act
    hs = haber_riski(sem, simdi, log)
    res["haber"] = hs
    res["isl"] = degerlendir(res, isl, simdi) if isl and isl.get("yon") else None
    return res


def _etrafinda(levels, px, tol):
    return [(p, a) for p, a in levels if abs(p - px) <= tol]


def degerlendir(res, isl, simdi):
    an, wk, dxy, sem, live = res["an"], res["wk"], res["dxy"], res["sem"], res["live"]
    a = an["atr"]; yon = isl["yon"]; dr = 1 if yon == "long" else -1
    giris = isl.get("giris"); sl = isl.get("sl"); tps = list(isl.get("tp") or [])
    out = {"yon": yon, "giris_verilmedi": giris is None, "sl_yok": sl is None, "ok": [], "uyari": [], "red": [], "puan": 0.0, "satir": []}
    if giris is None:
        giris = live
    out["giris"] = giris
    sat = out["satir"]

    def ekle(p, ikon, txt, kisa=None):
        out["puan"] += p
        sat.append((ikon, txt, p))
        if p:
            out.setdefault("nedenler", []).append((abs(p), kisa or txt.split(" (")[0].split(":")[0]))
    # --- geometri
    tutarsiz = False
    if sl is not None and ((dr > 0 and sl >= giris) or (dr < 0 and sl <= giris)):
        tutarsiz = True
    tps_ok = [t for t in tps if (dr > 0 and t > giris) or (dr < 0 and t < giris)]
    if tps and not tps_ok:
        tutarsiz = True
    out["tutarsiz"] = tutarsiz
    risk = abs(giris - sl) if (sl is not None and not tutarsiz) else None
    out["risk_mesafe"] = risk
    out["rr"] = [(t, abs(t - giris) / risk) for t in tps_ok] if risk else []
    # ölçek uyuşmazlığı
    ref = [x for x in [giris, sl] + tps if x]
    if any(abs(x / live - 1) > 0.15 for x in ref):
        out["olcek"] = True
        return out
    out["olcek"] = False
    # --- 1) günlük eğilim
    p = max(-3, min(3, round(an["score"] * dr / 2)))
    ekle(p, "✅" if p > 0 else "❌" if p < 0 else "⚠️", kisa=f"günlük eğilim {an['bias']}", txt=f"Günlük eğilim {an['bias']} (skor {an['score']:+d}/6; EMA20/50, RSI, MACD, yapı){' - işlem yönüne uygun' if p > 0 else ' - işlem yönüne ters' if p < 0 else ' - net değil'}")
    # --- 2) haftalık
    if wk:
        p = max(-2, min(2, round(wk["score"] * dr / 2)))
        ekle(p, "✅" if p > 0 else "❌" if p < 0 else "⚠️", kisa=f"haftalık eğilim {wk['bias']}", txt=f"Haftalık eğilim {wk['bias']} (skor {wk['score']:+d}; Hf. EMA20 {fp(wk['ema20'], live)}, RSI {f2(wk['rsi'])}, yapı {wk['struct']})")
    # --- 3) Ichimoku (günlük)
    ic = an.get("ichi")
    if ic:
        s = 0
        if ic["pos"] == "bulutun üstünde":
            s = 1 + (1 if ic["tk"] == "Tenkan>Kijun" else 0)
        elif ic["pos"] == "bulutun altında":
            s = -1 - (1 if ic["tk"] == "Tenkan<Kijun" else 0)
        p = s * dr
        ekle(p, "✅" if p > 0 else "❌" if p < 0 else "⚠️", kisa=f"Ichimoku {ic['pos']}", txt=f"Ichimoku: fiyat {ic['pos']}, {ic['tk']}, gelecek {ic['gelecek']}, Chikou {ic['chikou']}")
    # --- 4) momentum / aşırılık
    r_ = an["rsi"]; bb = an.get("bb")
    if r_ is not None:
        if (dr > 0 and r_ > 70) or (dr < 0 and r_ < 30):
            ekle(-1, "❌", f"RSI {f2(r_)}: {'aşırı alımda long' if dr > 0 else 'aşırı satımda short'} kovalama riski")
        elif (dr > 0 and r_ < 30) or (dr < 0 and r_ > 70):
            ekle(1, "✅", f"RSI {f2(r_)}: {'aşırı satımdan long' if dr > 0 else 'aşırı alımdan short'} (tepki alanı)")
    if bb:
        if (dr > 0 and bb["pb"] > 1.0) or (dr < 0 and bb["pb"] < 0.0):
            ekle(-1, "❌", f"Bollinger: fiyat bandın dışında (%B {f2(bb['pb'] * 100, 0)}), girişte geri çekilme riski")
        elif bb["rank"] < 0.15:
            sat.append(("⚠️", f"Bollinger bantları dar (sıkışma): patlama yönü belirsiz, iğne riski yüksek", 0))
    ax = an.get("adx")
    if ax and ax["adx"] < 18:
        sat.append(("⚠️", f"ADX {f2(ax['adx'])}: trend zayıf/yatay piyasa; trend takibi işlemleri zayıf, seviyeden dönüş işlemleri daha güvenli", 0))
    # --- 5) SMC
    sw = an.get("sweep")
    if sw:
        p = 1 if (sw[0] == "boğa") == (dr > 0) else -1
        ekle(p, "✅" if p > 0 else "⚠️", "SMC: " + sw[1])
    ev = an.get("struct_event")
    if ev:
        yukari = "↑" in ev
        p = 1 if yukari == (dr > 0) else -1
        ev_t = re.sub(r"[\d.]+$", lambda m: fp(float(m.group(0)), live), ev)
        ekle(p, "✅" if p > 0 else "⚠️", f"Yapı olayı: {ev_t}")
    eq = an["eq"]
    bolge = "indirim (discount)" if giris < eq else "pahalı (premium)"
    p = 1 if (dr > 0 and giris < eq) or (dr < 0 and giris > eq) else -1
    ekle(p, "✅" if p > 0 else "⚠️", f"Giriş 60 günlük aralığın {bolge} bölgesinde (denge {fp(eq, live)}; {'yöne uygun konum' if p > 0 else 'konum yöne göre pahalı/ucuz'})", kisa=f"giriş {bolge} bölgesinde")
    # --- 6) DXY
    rel, guclu, txt = dxy_iliski(sem, yon, dxy)
    out["dxy_rel"], out["dxy_guclu"] = rel, guclu
    if rel == "teyit":
        ekle(2 if guclu else 1, "✅", txt, kisa="DXY teyit ediyor")
    elif rel == "celisiyor":
        ekle(-2 if guclu else -1, "❌", txt, kisa="DXY çelişiyor" + (" (güçlü)" if guclu else ""))
    elif rel == "notr":
        sat.append(("⚠️", txt, 0))
    # --- 7) risk geometrisi
    rp = 0
    if sl is None:
        rp += 3; sat.append(("❌", "Stop-loss (SL) görünmüyor/verilmemiş: stop'suz işlem uygun değildir", 0)); out["red"].append("SL yok")
    elif tutarsiz:
        rp += 2; sat.append(("❌", "SL/TP, işlem yönüyle tutarsız (yanlış okunmuş olabilir); seviyeleri kontrol edin", 0)); out["red"].append("seviyeler tutarsız")
    else:
        sa = risk / a
        out["sl_atr"] = sa
        if sa < 0.4:
            rp += 2; sat.append(("⚠️", f"SL çok dar: {f2(sa, 2)} ATR ({fp(risk, live)} puan); günlük gürültüde stop olma ihtimali yüksek", 0))
        elif sa > 3:
            rp += 2; sat.append(("⚠️", f"SL çok geniş: {f2(sa, 1)} ATR; lot küçültülmeli", 0))
        else:
            sat.append(("✅", f"SL mesafesi makul: {f2(sa, 2)} ATR ({fp(risk, live)} puan; günlük ATR {fp(a, live)})", 0))
        # SL iğne bölgesinde mi
        yakin = [(px, nm) for px, nm in an["zones"]["all_pools"] if abs(px - sl) <= 0.3 * a and (giris - px) * dr > 0]
        if yakin:
            px, nm = min(yakin, key=lambda t: abs(t[0] - sl))
            rp += 1
            z = an["zones"].get("long" if dr > 0 else "short")
            oner = f"; kod önerisi SL {fp(z['sl'], live)}" if z else ""
            sat.append(("⚠️", f"SL, {nm} likidite havuzunun ({fp(px, live)}) hemen yanında: iğneyle avlanabilir{oner}", 0))
        # RR
        rrs = out["rr"]
        if rrs:
            best = rrs[0][1]
            rtxt = " · ".join(f"TP{i + 1} {fp(t, live)} → R/R {f2(x, 2)}" for i, (t, x) in enumerate(rrs[:3]))
            if best < 1.0:
                rp += 3; sat.append(("❌", f"Risk/getiri zayıf: {rtxt}", 0)); out["red"].append("risk/getiri 1'in altında")
            elif best < 1.5:
                rp += 2; sat.append(("⚠️", f"Risk/getiri düşük: {rtxt}", 0))
            elif best < 2:
                rp += 1; sat.append(("✅", f"Risk/getiri kabul edilebilir: {rtxt}", 0))
            else:
                sat.append(("✅", f"Risk/getiri iyi: {rtxt}", 0))
        elif not tps:
            sat.append(("⚠️", "TP görünmüyor/verilmemiş: risk/getiri hesaplanamadı", 0))
        # TP yolu: giriş ile TP1 arasında güçlü haftalık seviye
        if tps_ok and wk:
            t1 = tps_ok[0]
            _g, hf = seviyeler(an, wk, sem)
            ara = [(p_, n_) for p_, n_ in hf if (p_ - giris) * dr > 0.25 * a and (t1 - p_) * dr > 0.25 * a]
            if ara:
                p_, n_ = min(ara, key=lambda t: abs(t[0] - giris))
                sat.append(("⚠️", f"TP1 yolunda haftalık seviye var: {n_} {fp(p_, live)}; fiyat orada duraksayabilir", 0))
            ta = abs(t1 - giris) / a
            if ta > 4:
                rp += 1; sat.append(("⚠️", f"TP1 günlük ATR'ye göre uzak ({f2(ta, 1)} ATR); gün içinde ulaşması zor", 0))
    # --- 8) giriş zamanlaması
    uz = abs(giris - live) / a
    out["uzak"] = uz
    piyasa = uz <= 0.3
    out["piyasa"] = piyasa
    z = an["zones"].get("long" if dr > 0 else "short")
    if z:
        lo, hi = z["zone"]; tol = 0.3 * a
        if lo - tol <= giris <= hi + tol:
            sat.append(("✅", f"Giriş, {'aşağı' if dr > 0 else 'yukarı'} iğne/likidite bölgesinde ({fp(lo, live)}–{fp(hi, live)}; {z['pools']})", 0))
        else:
            sat.append(("⚠️", f"Giriş iğne bölgesinin dışında; bölge {fp(lo, live)}–{fp(hi, live)} ({z['pools']})", 0))
    if not piyasa:
        if uz > 1.5:
            rp += 1
        sat.append(("⚠️", f"Giriş güncel fiyattan {f2(uz, 2)} ATR uzak ({'bekleyen emir' if (giris < live) == (dr > 0) else 'fiyat girişin ters tarafında'}); fiyat oraya gelmeden koşullar değişebilir", 0))
    # --- risk puanı
    if out["puan"] < 0:
        rp += min(3, int(-out["puan"] // 1))
    if (rel == "celisiyor"):
        rp += 2 if guclu else 1
    asiri = bool((r_ is not None and ((dr > 0 and r_ > 70) or (dr < 0 and r_ < 30))) or (bb and ((dr > 0 and bb["pb"] > 1.0) or (dr < 0 and bb["pb"] < 0.0))))
    out["asiri"] = asiri
    if asiri:
        rp += 1
    h, htxt = res["haber"]
    out["haber_saat"] = h
    if h is not None:
        rp += 2 if h <= 3 else 1
        sat.append(("⚠️", f"3★ veri yaklaşıyor ({f2(h, 1)} saat içinde): {htxt}; veri anında iğne/spread riski", 0))
    if an.get("atr_oran") and an["atr_oran"] > 1.5:
        rp += 1; sat.append(("⚠️", f"Volatilite yüksek: ATR, son 100 günün tipik değerinin {f2(an['atr_oran'], 1)} katı", 0))
    n = simdi
    if sem["tur"] not in ("kripto",) and ((n.weekday() == 4 and n.hour >= 21) or n.weekday() >= 5):
        rp += 1; sat.append(("⚠️", "Hafta sonu boşluğu (gap) riski: piyasa kapanışına yakın/kapalı", 0))
    out["risk_puan"] = rp
    out["risk"] = "DÜŞÜK" if rp <= 2 else "ORTA" if rp <= 4 else "YÜKSEK" if rp <= 6 else "ÇOK YÜKSEK"
    # --- öneri
    best = out["rr"][0][1] if out["rr"] else None
    P = out["puan"]
    sert = bool(out["red"])
    if sert or P <= -2:
        o = "UYGUN DEĞİLDİR"
    elif out["dxy_guclu"] and rel == "celisiyor":
        o = "BEKLE"
    elif P >= 4 and (best is None or best >= 1.5) and out["risk"] in ("DÜŞÜK", "ORTA"):
        o = ("AL" if dr > 0 else "SAT") if piyasa else "UYGUNDUR"
    elif P >= 2 and (best is None or best >= 1.2) and out["risk"] != "ÇOK YÜKSEK":
        o = "UYGUNDUR" if out["risk"] != "YÜKSEK" else "BEKLE"
    else:
        o = "BEKLE"
    if asiri and o in ("AL", "SAT"):
        o = "BEKLE"; out["kovalama"] = True
        sat.append(("⚠️", "Fiyat bu yönde aşırı uzamış (RSI/Bollinger): kovalama yok; geri çekilmede bekleyen emir veya teyitli yeni mum beklenir", 0))
    out["oneri"] = o
    return out


# ------------------------------------------------------------------ rapor
def _lv_text(lv, live, hf=False):
    ust, alt = lv
    f = lambda l: " · ".join(f"{fp(p, live)} ({n})" for p, n in l) or "veri yok"
    return f"Direnç: {f(ust)}\n   Destek: {f(alt)}"


def _kisaltma(texts):
    s = " ".join(texts); parts = []
    for k, v in ACIKLAMA.items():
        if re.search(r"\b" + k + r"\b", s):
            parts.append(f"{k}={v}")
    return ("Kısaltmalar: " + "; ".join(parts)) if parts else ""


def rapor(res, isl_ham, goruntu=None, simdi=None, kanaat=None):
    simdi = simdi or M.now()
    sem, an, wk, live = res["sem"], res["an"], res["wk"], res["live"]
    f = lambda x: fp(x, live)
    L = [f"{AD} — {sem['ad']} · {simdi:%d.%m.%Y %H:%M} TSİ"]
    kaynak = f"Yahoo {sem['yahoo']}" + (" (vadeli kontrat)" if sem["tur"] == "vadeli" else "")
    L.append(f"Veri: {kaynak}; güncel {f(live)} ({pct_s(an['chg_pct'])}); ana çerçeve 1G, bağlam haftalık. Günlük ATR {f(an['atr'])}.")
    isl = res.get("isl")
    if isl_ham and isl_ham.get("yon"):
        yon = "AL (long)" if isl_ham["yon"] == "long" else "SAT (short)"
        tp = ", ".join(f"TP{i + 1} {f(t)}" for i, t in enumerate(isl_ham.get("tp") or [])) or "TP yok"
        L.append(f"İşleminiz: {yon} · giriş {f(isl_ham['giris']) if isl_ham.get('giris') else 'görünmüyor (güncel fiyat varsayıldı)'} · SL {f(isl_ham['sl']) if isl_ham.get('sl') else 'görünmüyor'} · {tp}"
                 + (f" · grafik {isl_ham['zaman_dilimi']}" if isl_ham.get("zaman_dilimi") else ""))
    else:
        L.append("İşleminiz: yön/seviye okunamadı; aşağıda enstrüman görünümü var.")
    L.append("")
    if isl and not isl.get("olcek"):
        ikon = {"AL": "🟢", "SAT": "🔴", "UYGUNDUR": "🟢", "BEKLE": "🟡", "UYGUN DEĞİLDİR": "🔴"}[isl["oneri"]]
        L.append(f"{ikon} ÖNERİ: {isl['oneri']}   ·   ⚠️ RİSK SEVİYESİ: {isl['risk']} ({isl['risk_puan']} puan)")
        ac = {"AL": "yön ve koşullar uyumlu, fiyat girişe yakın; şimdi girilebilir (kararı siz verirsiniz)",
              "SAT": "yön ve koşullar uyumlu, fiyat girişe yakın; şimdi girilebilir (kararı siz verirsiniz)",
              "UYGUNDUR": "plan genel olarak uygun; giriş fiyatı/teyit bekleyen emir olarak değerlendirilebilir",
              "BEKLE": "koşullar karışık, bir filtre çelişiyor ya da fiyat aşırı uzamış; teyit veya daha iyi giriş bekleyin",
              "UYGUN DEĞİLDİR": "işlem planı, veriye göre risk/getiri veya yön açısından uygun değil"}[isl["oneri"]]
        ned = [k for _, k in sorted(isl.get("nedenler", []), key=lambda t: -t[0])[:3]]
        ned = list(isl["red"]) + ned
        L.append(f"Gerekçe: {ac}. Uyum puanı {isl['puan']:+.0f}" + (f"; ana etkenler: {', '.join(ned[:4])}" if ned else "") + ".")
    elif isl and isl.get("olcek"):
        L.append("🟡 ÖNERİ: DEĞERLENDİRİLEMEDİ — görüntüdeki fiyatlar ile veri kaynağı fiyatı uyuşmuyor (>%15). Enstrüman yanlış okunmuş olabilir; sembolü yazarak tekrar deneyin.")
    else:
        bg = res["bot_gorus"]
        L.append(f"Enstrüman görünümü (işlem yönü yok): botun 1G görüşü {bg['act']}" + (" (DXY filtresi BEKLE'ye çekti)" if bg["dxy_filtre"] else "") + f"; eğilim {bg['bias']}, skor {bg['skor']:+d}/6.")
    L.append("")
    if sem["tur"] != "hisse":
        L.append(R.dxy_line(res["dxy"]))
        if isl and isl.get("dxy_rel") in ("teyit", "celisiyor"):
            L.append("→ " + ("DXY teyit ediyor" if isl["dxy_rel"] == "teyit" else "DXY çelişiyor") + (" (güçlü)" if isl.get("dxy_guclu") else ""))
        elif sem["dxy"] == "yok":
            L.append("→ Bu enstrümanın DXY ile doğrudan ters/düz ilişkisi yok; yalnızca bağlam.")
        L.append("")
    if isl and not isl.get("olcek") and isl["satir"]:
        L.append("Kontrol listesi:")
        for ikon, txt, p in isl["satir"]:
            L.append(f"{ikon} {txt}")
        L.append("")
    L.append("📊 Günlük (1G) destek/direnç")
    L.append("   " + _lv_text(res["lv_gun"], live))
    L.append("📊 Haftalık destek/direnç")
    L.append("   " + _lv_text(res["lv_hft"], live))
    z = an["zones"]
    def zz(side):
        x = z.get(side)
        return f"{f(x['zone'][0])}–{f(x['zone'][1])} (havuz: {x['pools']}; SL önerisi {f(x['sl'])})" if x else "veri yok"
    L.append("📍 Muhtemel iğne seviyeleri (likidite havuzu)")
    L.append(f"   Yukarı iğne: {zz('short')}")
    L.append(f"   Aşağı iğne: {zz('long')}")
    fb, fa = an["fvg"]
    if fb or fa:
        L.append("   FVG (dolmamış boşluk): " + " | ".join(x for x in (f"aşağıda {f(fb[0])}–{f(fb[1])}" if fb else "", f"yukarıda {f(fa[0])}–{f(fa[1])}" if fa else "") if x))
    L.append("")
    g = []
    g.append(f"EMA20/50/200 {f(an['ema20'])}/{f(an['ema50'])}/{f(an['ema200']) if an.get('ema200') else 'veri yok'} · SMA50 {f(an['sma50']) if an.get('sma50') else 'veri yok'}")
    m = an["macd"]
    g.append(f"RSI {f2(an['rsi'])} · MACD {num_tr(m[0], dec_of(live) + 1) if m else 'veri yok'}/{num_tr(m[1], dec_of(live) + 1) if m else 'veri yok'} (hist {'+' if m and m[2] > 0 else '−'})")
    if an.get("bb"):
        g.append(f"Bollinger %B {f2(an['bb']['pb'] * 100, 0)} (üst {f(an['bb']['up'])}, alt {f(an['bb']['lo'])})")
    if an.get("ichi"):
        ic = an["ichi"]
        g.append(f"Ichimoku {ic['pos']}, Kijun {f(ic['kijun'])}, bulut {f(ic['bot'])}–{f(ic['top'])}, {ic['tk']}")
    if an.get("adx"):
        g.append(f"ADX {f2(an['adx']['adx'])}")
    pa = f"PA: dün {an['candle']}; yapı {an['structure']}"
    if an.get("struct_event"):
        pa += "; " + re.sub(r"[\d.]+$", lambda mm: f(float(mm.group(0))), an["struct_event"])
    g.append(pa)
    sm = " | ".join(f"{k}: {v[1]}" for k, v in an["smt"].items())
    if sm:
        g.append("SMT " + sm)
    fi = an["fib"]
    g.append(f"Fib (60g {f(fi['lo'])}–{f(fi['hi'])}): 0,5 {f(fi['lv'][0.5])} · 0,618 {f(fi['lv'][0.618])} · Gann (Sq9): ↑{f(an['gann']['+45'])}/{f(an['gann']['+90'])} ↓{f(an['gann']['-45'])}/{f(an['gann']['-90'])}")
    if wk:
        g.append(f"Haftalık: EMA20 {f(wk['ema20'])}, RSI {f2(wk['rsi'])}, yapı {wk['struct']}" + (f", Ichimoku {wk['ichi']['pos']}" if wk.get("ichi") else ""))
    L.append("🔧 Göstergeler (1G / haftalık)")
    L += ["   " + x for x in g]
    for u in res["uyari"]:
        L.append(f"ℹ️ {u}")
    if isl_ham and isl_ham.get("not"):
        L.append(f"ℹ️ Görüntü notu: {isl_ham['not']}")
    L.append("")
    L.append(kanaat or kanaat_kod(res, isl))
    ks = _kisaltma(L)
    if ks:
        L.append(ks)
    L.append(NOT)
    return "\n".join(L)


def kanaat_kod(res, isl):
    """Yapay zekâ yorumu yoksa koddan deterministik kanaat."""
    an = res["an"]
    if isl and not isl.get("olcek"):
        yon = "long" if isl["yon"] == "long" else "short"
        return (f"Kanaatimce: {yon} işlemi için 1G uyum puanı {isl['puan']:+.0f}, risk {isl['risk'].lower()}; öneri {isl['oneri']}. "
                f"Kesin teyit günlük kapanıştır, kısa vadeli girişleri 30 dk gövde kapanışıyla teyit edin.")
    return f"Kanaatimce: 1G eğilim {an['bias']}; işlem yönü verilirse plan ayrıca değerlendirilir."


SISTEM = """Sen bir trading masasının Türkçe yorum yazarısın (İşlem Kontrol Botu). Kurallar:
- Yalnızca VERİ bölümündeki rakamları kullan; olduğu gibi kopyala. Yeni rakam üretme, hesaplama yapma.
- Emir verme; kesin getiri vaadi yok. Resmi, sade Türkçe. Emoji ve madde işareti yok.
- Cevap tek paragraf, "Kanaatimce:" ile başlasın, en fazla 3 cümle: öneri ve en önemli 1-2 neden, DXY teyidi/çelişkisi (varsa), izlenecek seviye."""


def kanaat_llm(res, metin, log):
    try:
        facts = metin
        user = "Aşağıdaki hesaplanmış işlem kontrol raporuna dayanarak yalnızca 'Kanaatimce:' paragrafını yaz.\n\nVERİ:\n" + facts
        import free_llm as FL
        r = FL.chat(SISTEM, user, max_tokens=350, facts=facts, deadline=float(os.environ.get("ISLEM_KONTROL_LLM_SURE", "40")), log=lambda m: log(m), must_contain="Kanaatimce:")
        if r and r[0].strip().startswith("Kanaatimce:"):
            return r[0].strip().split("\n\n")[0]
    except Exception as e:
        log("LLM kanaat hatası " + type(e).__name__)
    return None


# ------------------------------------------------------------------ ana işlev
def kontrol_et(foto=None, mime="image/jpeg", not_metni="", elle=None, log=print, llm=True, simdi=None):
    """foto: bytes|None; elle: dict(sembol, yon, giris, sl, tp[], gorunen_fiyat) (görüntü yerine/üzerine). -> (rapor_metni, özet_dict)."""
    simdi = simdi or M.now()
    elle = {k: v for k, v in (elle or {}).items() if v not in (None, "", [])}
    isl = {"enstruman": None, "yon": None, "giris": None, "sl": None, "tp": [], "gorunen_fiyat": None, "zaman_dilimi": None}
    okuma_hata = None
    if foto or not_metni or not elle.get("sembol"):
        try:
            if foto or not_metni:
                isl.update({k: v for k, v in gorsel_oku(foto, mime, not_metni, log).items() if v not in (None, [])})
        except Exception as e:
            okuma_hata = str(e); log("görüntü okuma hatası: " + okuma_hata)
    if elle.get("sembol"):
        isl["enstruman"] = elle["sembol"]
    for k in ("yon", "giris", "sl", "gorunen_fiyat"):
        if elle.get(k) is not None:
            isl[k] = elle[k]
    if elle.get("tp"):
        isl["tp"] = list(elle["tp"])
    isl["tp"] = sorted(set(isl["tp"]), key=lambda t: abs(t - (isl["giris"] or t)))
    ozet = {"isl": {k: v for k, v in isl.items() if k != "gorsel_gozlem"}, "ts": simdi.isoformat(timespec="seconds")}
    if not isl.get("enstruman"):
        msg = (f"{AD}\nEnstrümanı okuyamadım" + (f" ({okuma_hata})" if okuma_hata else "") + ".\n"
               "Lütfen grafiğin görünür olduğu bir ekran görüntüsü gönderin ya da şöyle yazın: /islem XAUUSD long giriş 3750 sl 3730 tp 3800")
        return msg, ozet
    sem = sembol_coz(isl["enstruman"], log)
    if not sem:
        return f"{AD}\n'{isl['enstruman']}' için fiyat verisi bulunamadı (ücretsiz kaynak). " + _gorsel_only(isl, None), ozet
    ozet["sembol"] = sem["yahoo"]
    try:
        res = analiz(sem, isl if isl.get("yon") else None, isl.get("gorunen_fiyat"), log, simdi)
    except Exception as e:
        log("analiz hatası: " + M.redact(type(e).__name__ + " " + str(e))[:200])
        return (f"{AD} — {sem['ad']}\nVeri alınamadı ({M.redact(str(e))[:120]}); bu yüzden hesaplı analiz yapılamadı.\n" + _gorsel_only(isl, sem)), ozet
    metin = rapor(res, isl, simdi=simdi)
    if llm:
        k = kanaat_llm(res, metin, log)
        if k:
            metin = rapor(res, isl, simdi=simdi, kanaat=k)
    x = res.get("isl")
    if x:
        ozet.update(oneri=x.get("oneri"), risk=x.get("risk"), puan=x.get("puan"))
    return metin, ozet


def _gorsel_only(isl, sem):
    L = ["⚠️ YALNIZCA GÖRÜNTÜYE DAYALI YORUM — fiyat verisi doğrulanamadı, gösterge/seviye hesabı yapılmadı."]
    if isl.get("yon"):
        g, s = isl.get("giris"), isl.get("sl"); tps = isl.get("tp") or []
        L.append(f"Görüntüden okunan: {isl['yon'].upper()} · giriş {g if g else 'yok'} · SL {s if s else 'yok'} · TP {', '.join(str(t) for t in tps) or 'yok'}")
        if g and s and tps:
            risk = abs(g - s)
            if risk > 0:
                L.append("Risk/getiri (görüntüdeki rakamlardan): " + " · ".join(f"TP{i + 1} {abs(t - g) / risk:.2f}".replace(".", ",") for i, t in enumerate(tps[:3])))
        if not s:
            L.append("SL görünmüyor: stop'suz işlem önerilmez.")
    if isl.get("gorsel_gozlem"):
        L.append("Grafikte görünen: " + str(isl["gorsel_gozlem"]))
    L.append("Öneri: BEKLE (veri doğrulanmadan karar verilmez).")
    L.append(NOT)
    return "\n".join(L)


# ------------------------------------------------------------------ CLI
def _parse_tp(s):
    return [x for x in (_sayi(t) for t in re.split(r"[;,\s]+", s or "")) if x]


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description=AD)
    ap.add_argument("--foto"); ap.add_argument("--not", dest="not_", default="")
    ap.add_argument("--sembol"); ap.add_argument("--yon"); ap.add_argument("--giris", type=float); ap.add_argument("--sl", type=float)
    ap.add_argument("--tp", default=""); ap.add_argument("--gorunen-fiyat", type=float)
    ap.add_argument("--llm-yok", action="store_true"); ap.add_argument("--json", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    img, mime = None, "image/jpeg"
    if a.foto:
        img = open(a.foto, "rb").read()
        mime = "image/png" if a.foto.lower().endswith(".png") else "image/webp" if a.foto.lower().endswith(".webp") else "image/jpeg"
    yon = {"long": "long", "al": "long", "buy": "long", "short": "short", "sat": "short", "sell": "short"}.get((a.yon or "").lower())
    elle = {"sembol": a.sembol, "yon": yon, "giris": a.giris, "sl": a.sl, "tp": _parse_tp(a.tp), "gorunen_fiyat": a.gorunen_fiyat}
    metin, ozet = kontrol_et(img, mime, a.not_, elle, log=lambda m: print("[log] " + m, file=sys.stderr), llm=not a.llm_yok)
    if a.json:
        print(json.dumps(ozet, ensure_ascii=False, indent=1))
    print(metin)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
