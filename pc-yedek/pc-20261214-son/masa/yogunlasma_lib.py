# -*- coding: utf-8 -*-
"""Long/Short yogunlasma bolgeleri (fiyat araligi bazli) + sade grafik.
COT fiyat seviyesi VERMEZ; bu modul fiyat araligini su kaynaklardan alir:
  FX/XAU/XAG : FXSSI uzerinden yayinlanan OANDA order/position book (anahtarsiz 'trial' ucu, ~24 saat GECIKMELI).
  BTC/ETH    : Binance (olmazsa Bybit) acik pozisyon (OI) gecmisinden TAHMINI likidasyon haritasi (MODEL, kesin degil).
  Hepsi icin : masa_ind.zones() likidite havuzu iğne bolgeleri (varsa) ayrica cizilir.
Kaynagi olmayan enstrumanlarda yalnizca masa havuzu kullanilir; uydurma veri yok.
Bagimlilik: standart kutuphane + (grafik icin) matplotlib."""
import json, os, time, urllib.request
from datetime import datetime, timedelta, timezone

TSI = timezone(timedelta(hours=3))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
FXSSI_OB = "https://c.fxssi.com/api/order-book?pair=%s"
ONBELLEK_SN = 3 * 3600
FXSSI_PARITE = {"AUDJPY", "AUDUSD", "EURAUD", "EURCHF", "EURGBP", "EURJPY", "EURUSD", "GBPCHF",
                "GBPJPY", "GBPUSD", "NZDUSD", "USDCAD", "USDCHF", "USDJPY", "XAGUSD", "XAUUSD"}
KRIPTO = {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}
# masa SRC anahtarlari -> bu modulun sembolu
ESLE = {"XAUUSD": "XAUUSD", "GOLD": "XAUUSD", "ALTIN": "XAUUSD", "XAGUSD": "XAGUSD", "BTC": "BTC", "BTCUSD": "BTC",
        "BTCUSDT": "BTC", "ETH": "ETH", "ETHUSD": "ETH", "ETHUSDT": "ETH"}


def sembol_kaynagi(sym):
    s = "".join(c for c in (sym or "").upper() if c.isalnum())
    s = ESLE.get(s, s)
    if s in FXSSI_PARITE:
        return s, "fxssi_oanda"
    if s in KRIPTO:
        return s, "kripto_oi_tahmin"
    return s, "yok"


# ----------------------------------------------------------------- Ag: normal istek, DNS cozulemezse bot ICI DoH (sistem DNS'i degismez)
DOH = ("https://cloudflare-dns.com/dns-query?name=%s&type=A", "https://dns.google/resolve?name=%s&type=A")
_DOH_ONBELLEK = {}


def _doh_ip(host, timeout=10):
    c = _DOH_ONBELLEK.get(host)
    if c and time.time() - c[1] < 1800:
        return c[0]
    for u in DOH:
        try:
            req = urllib.request.Request(u % host, headers={"accept": "application/dns-json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.loads(r.read().decode("utf-8"))
            ips = [a["data"] for a in d.get("Answer", []) if a.get("type") == 1]
            if ips:
                _DOH_ONBELLEK[host] = (ips[0], time.time())
                return ips[0]
        except Exception:
            continue
    raise OSError("DoH: %s cozulemedi" % host)


def _doh_get(url, headers, timeout=25):
    """IP'ye baglanir, TLS SNI/Host = gercek alan adi (sertifika dogrulamasi acik)."""
    import http.client, socket, ssl
    from urllib.parse import urlsplit
    u = urlsplit(url); host = u.hostname; ip = _doh_ip(host)
    ctx = ssl.create_default_context()
    try:
        import truststore
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        pass
    sock = socket.create_connection((ip, u.port or 443), timeout=timeout)
    ss = ctx.wrap_socket(sock, server_hostname=host)
    con = http.client.HTTPSConnection(host, u.port or 443, timeout=timeout)
    con.sock = ss
    con.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""), headers=dict(headers, Host=host))
    r = con.getresponse(); b = r.read(); con.close()
    if r.status >= 400:
        raise OSError("HTTP %d" % r.status)
    return b


def _dns_hatasi(ex):
    import socket
    e = getattr(ex, "reason", ex)
    return isinstance(e, socket.gaierror) or "getaddrinfo" in str(e) or "Name or service" in str(e)


def _json(url, opener=None, timeout=25, referer=None, headers=None):
    h = {"User-Agent": UA}
    if referer:
        h["Referer"] = referer
    h.update(headers or {})
    if os.environ.get("YOGUNLASMA_DOH") == "1":       # test / zorunlu DoH
        return json.loads(_doh_get(url, h, timeout).decode("utf-8"))
    op = opener or urllib.request.build_opener()
    try:
        with op.open(urllib.request.Request(url, headers=h), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as ex:
        if not _dns_hatasi(ex):
            raise
        return json.loads(_doh_get(url, h, timeout).decode("utf-8"))


def _onbellekli(yol, fn, ttl=ONBELLEK_SN):
    try:
        with open(yol, encoding="utf-8") as f:
            c = json.load(f)
        if time.time() - c["t"] < ttl:
            return c["v"]
    except (OSError, ValueError, KeyError):
        c = None
    try:
        v = fn()
        tmp = yol + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "v": v}, f)
        os.replace(tmp, yol)
        return v
    except Exception:
        if c:
            c["v"]["_eski"] = True
            return c["v"]
        raise


# ----------------------------------------------------------------- FX / XAU / XAG (OANDA book)
def fxssi_kitap(sym, onbellek_dir, opener=None):
    def al():
        d = _json(FXSSI_OB % sym, opener, referer="https://fxssi.com/")
        if not d.get("levels"):
            raise RuntimeError("fxssi: seviye yok")
        return {"price": d["price"], "snap": d["time"], "now": d.get("server_time", int(time.time())),
                "levels": [{"p": x["price"], "pl": x["pl"], "ps": x["ps"], "ol": x["ol"], "os": x["os"]} for x in d["levels"]]}
    return _onbellekli(os.path.join(onbellek_dir, "fxssi_%s.json" % sym), al)


def _yumusat(v, w=1):
    n = len(v)
    return [sum(v[max(0, i - w):i + w + 1]) / len(v[max(0, i - w):i + w + 1]) for i in range(n)]


def kumeler(fiyatlar, degerler, adim, esik_oran=0.5, bosluk=2, en_fazla=2, min_pay=0.03):
    """Ardisik yogun seviyeleri banda cevirir. Doner: [{'lo','hi','pay'}] pay = tum degerin payi."""
    toplam = sum(degerler) or 1e-12
    y = _yumusat(degerler)
    mx = max(y) or 1e-12
    thr = mx * esik_oran
    runs, cur, gap = [], None, 0
    for i, val in enumerate(y):
        if val >= thr:
            if cur is None:
                cur = [i, i]
            else:
                cur[1] = i
            gap = 0
        elif cur is not None:
            gap += 1
            if gap > bosluk:
                runs.append(cur); cur = None; gap = 0
    if cur is not None:
        runs.append(cur)
    out = []
    for a, b in runs:
        pay = sum(degerler[a:b + 1]) / toplam
        out.append({"lo": round(fiyatlar[a] - adim / 2, 6), "hi": round(fiyatlar[b] + adim / 2, 6), "pay": pay})
    out = [o for o in out if o["pay"] >= min_pay]
    return sorted(out, key=lambda o: -o["pay"])[:en_fazla]


def _adim(levels):
    ps = [x["p"] for x in levels]
    return min((b - a) for a, b in zip(ps, ps[1:]) if b > a) if len(ps) > 1 else 0


def fx_bantlar(kitap, aralik_yuzde=3.0):
    pr = kitap["price"]
    lv = [x for x in kitap["levels"] if abs(x["p"] - pr) / pr * 100 <= aralik_yuzde]
    adim = _adim(kitap["levels"])
    P = [x["p"] for x in lv]
    return {"long": kumeler(P, [x["pl"] for x in lv], adim), "short": kumeler(P, [x["ps"] for x in lv], adim)}


# ----------------------------------------------------------------- Kripto: OI'den tahmini likidasyon haritasi
KALDIRAC = ((10, 0.35), (25, 0.30), (50, 0.20), (100, 0.15))


def _kripto_veri(sym, opener=None):
    pair = KRIPTO[sym]
    try:
        k = _json("https://fapi.binance.com/fapi/v1/klines?symbol=%s&interval=1h&limit=500" % pair, opener)
        oi = _json("https://fapi.binance.com/futures/data/openInterestHist?symbol=%s&period=1h&limit=500" % pair, opener)
        lr = _json("https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol=%s&period=1h&limit=500" % pair, opener)
        mum = {int(x[0]): (float(x[2]), float(x[3]), float(x[4])) for x in k}  # high, low, close
        oi_d = {int(x["timestamp"]): float(x["sumOpenInterest"]) for x in oi}
        lr_d = {int(x["timestamp"]): float(x["longAccount"]) for x in lr}
        return mum, oi_d, lr_d, "Binance"
    except Exception:
        pass
    # Bybit yedek
    k = _json("https://api.bybit.com/v5/market/kline?category=linear&symbol=%s&interval=60&limit=200" % pair, opener)["result"]["list"]
    oi = _json("https://api.bybit.com/v5/market/open-interest?category=linear&symbol=%s&intervalTime=1h&limit=200" % pair, opener)["result"]["list"]
    lr = _json("https://api.bybit.com/v5/market/account-ratio?category=linear&symbol=%s&period=1h&limit=200" % pair, opener)["result"]["list"]
    mum = {int(x[0]): (float(x[2]), float(x[3]), float(x[4])) for x in k}
    oi_d = {int(x["timestamp"]): float(x["openInterest"]) for x in oi}
    lr_d = {int(x["timestamp"]): float(x["buyRatio"]) for x in lr}
    return mum, oi_d, lr_d, "Bybit"


def kripto_tahmin(sym, onbellek_dir, opener=None, kutu_yuzde=0.25):
    def al():
        mum, oi, lr, kaynak = _kripto_veri(sym, opener)
        ts = sorted(t for t in mum if t in oi)
        son_fiyat = mum[ts[-1]][2]
        kutular = {"long": {}, "short": {}}
        for i in range(1, len(ts)):
            d = oi[ts[i]] - oi[ts[i - 1]]
            if d <= 0:
                continue
            h, l, c = mum[ts[i]]
            p = (h + l + c) / 3
            la = lr.get(ts[i], 0.5)
            sonrasi_min = min(mum[t][1] for t in ts[i + 1:]) if i + 1 < len(ts) else l
            sonrasi_max = max(mum[t][0] for t in ts[i + 1:]) if i + 1 < len(ts) else h
            for lev, w in KALDIRAC:
                ll = p * (1 - 0.9 / lev)   # uzun likidasyon (bakim marji ~%10 varsayim)
                ls = p * (1 + 0.9 / lev)
                if sonrasi_min > ll and ll < son_fiyat:   # fiyat oraya inmediyse hala duruyor
                    k = round(ll / (son_fiyat * kutu_yuzde / 100))
                    kutular["long"][k] = kutular["long"].get(k, 0) + d * la * w
                if sonrasi_max < ls and ls > son_fiyat:
                    k = round(ls / (son_fiyat * kutu_yuzde / 100))
                    kutular["short"][k] = kutular["short"].get(k, 0) + d * (1 - la) * w
        adim = son_fiyat * kutu_yuzde / 100
        out = {"price": son_fiyat, "adim": adim, "kaynak": kaynak, "saat": len(ts), "son_ts": ts[-1] // 1000}
        for yon in ("long", "short"):
            ks = sorted(kutular[yon])
            if not ks:
                out[yon] = []
                continue
            tum = list(range(ks[0], ks[-1] + 1))
            P = [k * adim for k in tum]
            V = [kutular[yon].get(k, 0.0) for k in tum]
            out[yon] = kumeler(P, V, adim, esik_oran=0.5, bosluk=2, en_fazla=2, min_pay=0.05)
        return out
    return _onbellekli(os.path.join(onbellek_dir, "kripto_%s.json" % sym), al, ttl=3600)


# ----------------------------------------------------------------- Coinglass (yalniz COINGLASS_API_KEY varsa; anahtar ASLA yazdirilmaz)
CG = "https://open-api-v4.coinglass.com"
CG_PLAN_SIRA = {"HOBBYIST": 1, "STARTUP": 2, "STANDARD": 3, "PROFESSIONAL": 4, "ENTERPRISE": 5}


def _cg_anahtar():
    """Ortam degiskeni; yoksa (setx sonrasi henuz yeniden baslamamis gorevler icin) HKCU\\Environment. Asla yazdirilmaz."""
    k = (os.environ.get("COINGLASS_API_KEY") or "").strip()
    if not k and os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                k = str(winreg.QueryValueEx(h, "COINGLASS_API_KEY")[0]).strip()
            if k:
                os.environ["COINGLASS_API_KEY"] = k      # masa_lib.redact de maskelesin
        except OSError:
            k = ""
    return k


def coinglass_plan(onbellek_dir):
    """-> (plan_adi|None, not). Anahtar yoksa (None, ''). 12 saat onbellek (anahtar dosyaya yazilmaz)."""
    k = _cg_anahtar()
    if not k:
        return None, ""
    def al():
        d = _json(CG + "/api/user/account/subscription", headers={"CG-API-KEY": k, "accept": "application/json"}, timeout=20)
        if str(d.get("code")) != "0":
            return {"plan": None, "not": "Coinglass anahtarı reddedildi (kod %s)" % d.get("code")}
        v = d.get("data") or {}
        return {"plan": str(v.get("level") or "").upper() or None, "expired": bool(v.get("expired")), "not": ""}
    try:
        import hashlib
        iz = hashlib.sha256(k.encode()).hexdigest()[:8]          # anahtar degisirse onbellek de degisir (anahtar kendisi yazilmaz)
        v = _onbellekli(os.path.join(onbellek_dir, "coinglass_plan_%s.json" % iz), al, ttl=12 * 3600)
    except Exception as ex:
        return None, "Coinglass plan sorgusu başarısız (%s)" % type(ex).__name__
    if v.get("expired"):
        return None, "Coinglass aboneliği süresi dolmuş görünüyor"
    return v.get("plan"), v.get("not", "")


def _cg_cifti(o):
    """Yanit icinde [fiyat, deger, ...] ciftlerini toplar (sema degisikliklerine dayanikli)."""
    out = []
    if isinstance(o, dict):
        for v in o.values():
            out += _cg_cifti(v)
    elif isinstance(o, list):
        if len(o) >= 2 and all(isinstance(x, (int, float)) for x in o[:2]) and not isinstance(o[0], bool):
            out.append((float(o[0]), float(o[1])))
        else:
            for v in o:
                out += _cg_cifti(v)
    return out


def coinglass_harita(sym, son_fiyat, onbellek_dir, aralik="1d"):
    """PROFESSIONAL+ ise /api/futures/liquidation/aggregated-map. Doner bantlar dict veya None (sessiz yedek)."""
    k = _cg_anahtar()
    plan, _ = coinglass_plan(onbellek_dir)
    if not k or CG_PLAN_SIRA.get(plan or "", 0) < 4:
        return None
    def al():
        d = _json(CG + "/api/futures/liquidation/aggregated-map?symbol=%s&range=%s" % (sym, aralik),
                  headers={"CG-API-KEY": k, "accept": "application/json"}, timeout=30)
        if str(d.get("code")) != "0":
            raise RuntimeError("coinglass kod %s" % d.get("code"))
        return {"ciftler": _cg_cifti(d.get("data")), "t": int(time.time())}
    v = _onbellekli(os.path.join(onbellek_dir, "coinglass_%s.json" % sym), al, ttl=1800)
    pr = son_fiyat
    cf = [(p, x) for p, x in v["ciftler"] if x > 0 and pr * 0.7 < p < pr * 1.3]
    if len(cf) < 5:
        raise RuntimeError("coinglass: haritada yeterli seviye yok")
    adim = pr * 0.0025
    out = {"t": v["t"]}
    for yon, kosul in (("long", lambda p: p < pr), ("short", lambda p: p > pr)):
        kut = {}
        for p, x in cf:
            if kosul(p):
                kk = round(p / adim); kut[kk] = kut.get(kk, 0) + x
        if not kut:
            out[yon] = []; continue
        tum = list(range(min(kut), max(kut) + 1))
        out[yon] = kumeler([q * adim for q in tum], [kut.get(q, 0.0) for q in tum], adim, esik_oran=0.5, bosluk=2, en_fazla=2, min_pay=0.05)
    return out


# ----------------------------------------------------------------- Olcek: OANDA spot -> masa (Yahoo vadeli) olcegi
VADELI = {"XAUUSD": "GC=F", "XAGUSD": "SI=F"}


def vadeli_fark(sym, snap_ts, spot_fiyat):
    """Anlik goruntu saatindeki (vadeli - OANDA spot) farki. masa/SS seviyeleri Yahoo GC=F/SI=F olceginde."""
    tk = VADELI.get(sym)
    if not tk:
        return None
    d = _json("https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=1h&range=5d" % urllib.request.quote(tk), timeout=20)
    res = d["chart"]["result"][0]; ts = res["timestamp"]; cl = res["indicators"]["quote"][0]["close"]
    adaylar = [(abs(t - snap_ts), c) for t, c in zip(ts, cl) if c is not None]
    fark_sn, c = min(adaylar)
    if fark_sn <= 3 * 3600:
        return c - spot_fiyat, "anlık görüntü saatindeki vadeli-spot farkı"
    if sym == "XAUUSD":       # tatil/seans boslugu: son ortak saatte GC=F - PAXG (Binance spot altin token'i, ~spot)
        k = _json("https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval=1h&limit=200", timeout=20)
        px = {int(x[0]) // 1000: float(x[4]) for x in k}
        ort = [(t, c2) for t, c2 in zip(ts, cl) if c2 is not None and (t - t % 3600) in px]
        if ort:
            t, c2 = ort[-1]
            return c2 - px[t - t % 3600], "son ortak saatte GC=F−PAXG farkı (yaklaşık)"
    raise RuntimeError("vadeli fiyat anlik goruntu saatine yakin degil")


# ----------------------------------------------------------------- masa_ind.zones() entegrasyonu
def havuz_bantlari(zones):
    """masa_ind.zones() cikti semasi (masa_lib.igne_ozet'ten dogrulandi):
       {'long': {'zone': (lo, hi), 'sl':..., 'pools': 'metin'}, 'short': {...}}"""
    out = []
    for yon in ("long", "short"):
        z = (zones or {}).get(yon)
        if z and z.get("zone"):
            lo, hi = float(z["zone"][0]), float(z["zone"][1])
            out.append({"yon": yon, "lo": min(lo, hi), "hi": max(lo, hi), "aciklama": str(z.get("pools", ""))})
    return out


# ----------------------------------------------------------------- Ana fonksiyon
def yogunlasma(sym, onbellek_dir, zones=None, opener=None):
    """Doner: {'sym','kaynak','durum','price','bantlar':{'long':[],'short':[]},'havuz':[...],'uyari':[...], 'yas_saat'}"""
    os.makedirs(onbellek_dir, exist_ok=True)
    s, kay = sembol_kaynagi(sym)
    r = {"sym": s, "kaynak": kay, "durum": "ok", "bantlar": {"long": [], "short": []}, "havuz": havuz_bantlari(zones), "uyari": []}
    try:
        if kay == "fxssi_oanda":
            k = fxssi_kitap(s, onbellek_dir, opener)
            r["price"] = k["price"]
            r["bantlar"] = fx_bantlar(k)
            r["yas_saat"] = round((k["now"] - k["snap"]) / 3600, 1)
            r["uyari"].append("OANDA pozisyon defteri (FXSSI deneme ucu) ~%s saat gecikmeli; yalnızca OANDA müşterilerini yansıtır." % r["yas_saat"])
            if s in VADELI:
                try:
                    fk, fyol = vadeli_fark(s, k["snap"], k["price"])
                    for yon in ("long", "short"):
                        for b in r["bantlar"][yon]:
                            b["lo"] = round(b["lo"] + fk, 2); b["hi"] = round(b["hi"] + fk, 2)
                    r["spot_price"] = k["price"]; r["price"] = round(k["price"] + fk, 2); r["olcek"] = VADELI[s]
                    r["uyari"].append("Bantlar OANDA spot defterinden %s (vadeli) ölçeğine çevrildi: %s %+.2f (defter anındaki spot %.2f). Spot/CFD grafiğinde bu farkı çıkarın." % (VADELI[s], fyol, fk, k["price"]))
                except Exception as ex:
                    r["olcek"] = "OANDA spot"
                    r["uyari"].append("DİKKAT: bantlar OANDA SPOT ölçeğinde; masa seviyeleri %s (vadeli) ölçeğinde, aradaki fark çevrilemedi (%s)." % (VADELI[s], type(ex).__name__))
            if k.get("_eski"):
                r["uyari"].append("Kaynağa ulaşılamadı, önbellekteki eski veri kullanıldı.")
        elif kay == "kripto_oi_tahmin":
            k = kripto_tahmin(s, onbellek_dir, opener)
            cgh = None
            if _cg_anahtar():
                plan, cnot = coinglass_plan(onbellek_dir)
                if cnot:
                    r["uyari"].append(cnot + "; tahmin kullanıldı.")
                elif CG_PLAN_SIRA.get(plan or "", 0) < 4:
                    r["uyari"].append("Coinglass API planı %s: likidasyon haritası PROFESSIONAL ve üstünde; tahmin kullanıldı." % (plan or "?"))
            try:
                cgh = coinglass_harita(s, k["price"], onbellek_dir)
            except Exception as ex:
                r["uyari"].append("Coinglass haritası alınamadı (%s); tahmin kullanıldı." % type(ex).__name__)
            if cgh:
                r["kaynak"] = "coinglass"; r["price"] = k["price"]
                r["bantlar"] = {"long": cgh["long"], "short": cgh["short"]}
                r["yas_saat"] = round((time.time() - cgh["t"]) / 3600, 1)
                r["uyari"].append("Coinglass toplu likidasyon haritası (aggregated-map, 1 gün; yoğunluk model çıktısıdır, kesin tutar değil).")
                return r
            r["price"] = k["price"]
            r["bantlar"] = {"long": k["long"], "short": k["short"]}
            r["yas_saat"] = round((time.time() - k["son_ts"]) / 3600, 1)
            r["uyari"].append("TAHMİN: likidasyon modeli (%s açık pozisyon geçmişi, son ~%d saat; kaldıraç dağılımı varsayım). Gerçek likidasyon verisi değildir." % (k["kaynak"], k["saat"]))
        else:
            r["durum"] = "kaynak_yok"
            r["uyari"].append("Fiyat aralığı bazlı ücretsiz kaynak yok; yalnızca masa likidite havuzu (iğne bölgesi) kullanıldı.")
    except Exception as ex:
        r["durum"] = "hata"
        r["uyari"].append("Veri alınamadı (%s); yalnızca masa havuzu kullanıldı." % type(ex).__name__)
    return r


def _f(x, ref):
    d = 5 if ref < 10 else (3 if ref < 200 else (2 if ref < 5000 else 0))
    return ("%.*f" % (d, x)).replace(".", ",") if d else "%d" % round(x)


def satirlar(r, fiyat=None):
    """SS analizine / gruba eklenecek kisa metin satirlari."""
    pr = fiyat or r.get("price")
    out = []
    if r["durum"] == "ok" and pr:
        for yon, ad in (("short", "SHORT"), ("long", "LONG")):
            for b in r["bantlar"][yon]:
                mid = (b["lo"] + b["hi"]) / 2
                if r["kaynak"] == "coinglass":
                    ek = "Coinglass likidasyon kümesi %s" % ("(short squeeze/stop avı)" if yon == "short" else "(long likidasyon riski)")
                elif r["kaynak"] == "kripto_oi_tahmin":
                    ek = "TAHMİN, likidasyon modeli %s" % ("(stop avi/short squeeze)" if yon == "short" else "(long likidasyon riski)")
                elif (yon == "long") == (mid < pr):
                    ek = "long'lar fiyatın altında; kırılırsa stop/zarar tetiklenir" if yon == "long" else "short'lar fiyatın üstünde; yükselirse stop/squeeze"
                else:
                    ek = "sıkışmış long'lar (satış/direnç baskısı)" if yon == "long" else "sıkışmış short'lar (alış/destek baskısı)"
                out.append("%s yoğunluk %s–%s (o tarafın payı %%%d; %s)" % (ad, _f(b["lo"], pr), _f(b["hi"], pr), round(b["pay"] * 100), ek))
    for h in r["havuz"]:
        out.append("Masa havuzu %s iğne bölgesi %s–%s%s" % (h["yon"].upper(), _f(h["lo"], pr or h["lo"]), _f(h["hi"], pr or h["lo"]), (" (%s)" % h["aciklama"]) if h["aciklama"] else ""))
    if not out:
        out.append("Yoğunlaşma bölgesi: veri yok (%s)" % "; ".join(r["uyari"]))
    return out + ["Not: " + u for u in r["uyari"]]


# ----------------------------------------------------------------- Grafik
def grafik(r, yol, ax=None, fiyat=None):
    import matplotlib
    if ax is None:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pr = fiyat or r.get("price")
    olusturan = ax is None
    if olusturan:
        fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=110)
    bantlar = []
    for yon, renk in (("long", "#d64545"), ("short", "#2e9e5b")):
        for b in r["bantlar"][yon]:
            bantlar.append((yon, renk, b["lo"], b["hi"], "%s %s–%s  (%%%d)" % (yon.upper(), _f(b["lo"], pr or b["lo"]), _f(b["hi"], pr or b["lo"]), round(b["pay"] * 100))))
    for h in r["havuz"]:
        bantlar.append(("havuz", "#6b6b6b", h["lo"], h["hi"], "Masa havuzu %s" % h["yon"].upper()))
    vals = [x for b in bantlar for x in (b[2], b[3])] + ([pr] if pr else [])
    if not vals:
        ax.text(0.5, 0.5, "%s: veri yok" % r["sym"], ha="center", va="center"); ax.axis("off")
    else:
        lo, hi = min(vals), max(vals); pad = (hi - lo) * 0.18 or (pr or 1) * 0.002
        ax.set_ylim(lo - pad, hi + pad); ax.set_xlim(0, 1)
        for yon, renk, a, b, et in bantlar:
            kalin = max(b - a, (hi - lo) * 0.012)
            if yon == "long":
                x0, x1, xt, ha = 0.02, 0.49, 0.03, "left"
            elif yon == "short":
                x0, x1, xt, ha = 0.51, 0.98, 0.97, "right"
            else:
                x0, x1, xt, ha = 0.02, 0.98, 0.5, "center"
            ax.axhspan(a, a + kalin, xmin=x0, xmax=x1, color=renk, alpha=0.25 if yon != "havuz" else 0.10, hatch="//" if yon == "havuz" else None, lw=0)
            ax.text(xt, a + kalin / 2, et, va="center", ha=ha, fontsize=8.5, color=renk if yon != "havuz" else "#444")
        if pr:
            ax.axhline(pr, color="#222", lw=1.4, ls="--")
            ax.text(0.5, pr, " son fiyat %s " % _f(pr, pr), va="bottom", ha="center", bbox=dict(fc="white", ec="none", alpha=0.8, pad=1), fontsize=8.5, color="#222", fontweight="bold")
        ax.set_xticks([]); ax.tick_params(axis="y", labelsize=8)
        for sp in ("top", "right", "bottom"):
            ax.spines[sp].set_visible(False)
    bas = {"fxssi_oanda": "OANDA pozisyonları", "kripto_oi_tahmin": "TAHMİN - likidasyon modeli", "coinglass": "Coinglass likidasyon haritası", "yok": "yalnız masa havuzu"}.get(r["kaynak"], r["kaynak"])
    if r.get("olcek") and r["kaynak"] == "fxssi_oanda" and r["sym"] in VADELI:
        bas += ", %s ölçeği" % r["olcek"]
    ax.set_title("%s — long/short yoğunlaşma (%s)" % (r["sym"], bas), fontsize=10)
    if olusturan:
        alt = ("Sol/kırmızı = yoğun LONG, sağ/yeşil = yoğun SHORT; parantez = o tarafın toplamındaki payı. " + (r["uyari"][0] if r["uyari"] else ""))
        import textwrap
        fig.text(0.01, 0.01, "\n".join(textwrap.wrap(alt, 115)), fontsize=6.5, color="#555", va="bottom")
        fig.text(0.99, 0.01, datetime.now(TSI).strftime("%d.%m.%Y %H:%M TSİ"), fontsize=6.5, color="#555", ha="right", va="bottom")
        fig.tight_layout(rect=(0, 0.07, 1, 1))
        fig.savefig(yol); plt.close(fig)
    return yol


def ozet_grafik(sonuclar, yol):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = len(sonuclar); kol = 2 if n > 1 else 1; sat = (n + kol - 1) // kol
    fig, axs = plt.subplots(sat, kol, figsize=(7.2 * kol * 0.8, 3.4 * sat), dpi=100, squeeze=False)
    for i, r in enumerate(sonuclar):
        grafik(r, None, ax=axs[i // kol][i % kol])
    for j in range(n, sat * kol):
        axs[j // kol][j % kol].axis("off")
    fig.text(0.01, 0.005, "Kırmızı = yoğun LONG, yeşil = yoğun SHORT. Kaynaklar: OANDA defteri (gecikmeli), kripto için TAHMİN. Yatırım tavsiyesi değildir.", fontsize=6.5, color="#555")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(yol); plt.close(fig)
    return yol
