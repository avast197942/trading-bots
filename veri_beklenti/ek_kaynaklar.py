# -*- coding: utf-8 -*-
"""Farklı açı kaynakları: resmi Fed anlık tahmin modelleri + tahmin piyasası fiyatlaması (23.12.2026, t123u).

Anket konsensüsünü (ForexFactory/FXStreet/FXEmpire/Myfxbook) tekrar etmeyen, bağımsız bakışlar:
  - Cleveland Fed Enflasyon Nowcast (CPI / Çekirdek CPI / PCE / Çekirdek PCE; aylık ve yıllık)  [resmi model]
  - Atlanta Fed GDPNow (ABD reel GSYH anlık tahmini)                                           [resmi model]
  - Kalshi tahmin piyasası (Çekirdek PCE, CPI, istihdam, işsizlik, GSYH, Fed kararı)           [piyasa olasılığı]
  - Polymarket tahmin piyasası (PCE, Çekirdek PCE, CPI, Fed kararı)                             [piyasa olasılığı]
Hepsi ücretsiz ve anahtarsızdır. Kaynak başarısızsa ilgili satır "veri yok" olur; rakam UYDURULMAZ.
Canlı test 23.12.2026: CME FedWatch (403), MarketWatch (401), Wells Fargo RSS (404), TradingEconomics (takvim
JS ile yükleniyor, veri yok), Econoday (takvim verisi HTML'de yok), NY Fed Nowcast (teknik kesinti notu) -> EKLENMEDİ."""
import html as _html
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CLEV_AY = "https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_month.json?sc_lang=en"
CLEV_YIL = "https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_year.json?sc_lang=en"
GDPNOW = "https://www.atlantafed.org/cqer/research/gdpnow"
KALSHI = "https://api.elections.kalshi.com/trade-api/v2/events?series_ticker={s}&status=open&with_nested_markets=true"
POLY = "https://gamma-api.polymarket.com/public-search?q={q}"
AYLAR = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
AY_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def _get(url, timeout=8, retries=1):
    son = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            son = e
            if i < retries:
                time.sleep(0.8 * (i + 1))
    raise son


def _f(x):
    try:
        return float(x)
    except Exception:
        return None


def ay_adi(yil_ay):
    try:
        y, m = yil_ay.split("-")
        return f"{AY_TR[int(m) - 1]} {y}"
    except Exception:
        return yil_ay or ""


# ---------------- Cleveland Fed ----------------
def _clev_parse(raw):
    """FusionCharts JSON -> {yil_ay: {seri: son_nowcast}} ve {(yil_ay, seri): actual_var_mi}."""
    out = {}
    for c in json.loads(raw):
        donem = (c.get("chart") or {}).get("subcaption")
        if not donem:
            continue
        seri = {}
        for ds in c.get("dataset") or []:
            ad = str(ds.get("seriesname") or "")
            vals = [_f(v.get("value")) for v in ds.get("data") or [] if _f(v.get("value")) is not None]
            if vals:
                seri[ad] = vals[-1]
        out[donem] = seri
    return out


def cleveland():
    ay, yil = _clev_parse(_get(CLEV_AY)), _clev_parse(_get(CLEV_YIL))
    sonuc = {}
    for anahtar, seri_ad, actual_ad in (
        ("cpi", "CPI Inflation", "Actual CPI Inflation"),
        ("core_cpi", "Core CPI Inflation", "Actual Core CPI Inflation"),
        ("pce", "PCE Inflation", "Actual PCE Inflation"),
        ("core_pce", "Core PCE Inflation", "Actual Core PCE Inflation"),
    ):
        for etiket, veri in (("mom", ay), ("yoy", yil)):
            # Sıradaki açıklanacak veri = gerçekleşeni yayımlanmış EN SON aydan sonraki ilk ay
            # (eski aylarda gerçekleşen eksik olabilir, ör. 2025-10; bu yüzden "en erken eksik" kullanılmaz)
            anahtar_ay = lambda d: tuple(int(x) for x in d.split("-"))
            gerceklesen = sorted((d for d, s in veri.items() if actual_ad in s), key=anahtar_ay)
            if not gerceklesen:
                continue
            son_gercek = anahtar_ay(gerceklesen[-1])
            aday = sorted((d for d, s in veri.items() if seri_ad in s and anahtar_ay(d) > son_gercek), key=anahtar_ay)
            if aday:
                d = aday[0]
                sonuc[f"{anahtar}_{etiket}"] = {"donem": d, "deger": veri[d][seri_ad]}
    if not sonuc:
        raise RuntimeError("Cleveland nowcast verisi bulunamadı")
    return sonuc


# ---------------- Atlanta Fed GDPNow ----------------
def gdpnow():
    h = _get(GDPNOW)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?<\/script>|<style.*?</style>", " ", h, flags=re.S)))
    t = re.sub(r"\s+", " ", t)
    m = re.search(r"(-?\d+(?:\.\d+)?)%%?\s+(?:First|Second|Third|Fourth)-Quarter GDPNow Estimate for (\d{4}:Q\d)\s+Updated:\s+([A-Za-z]+ \d{1,2}, \d{4})", t)
    if not m:
        raise RuntimeError("GDPNow tahmini sayfada bulunamadı")
    return {"deger": float(m.group(1)), "donem": m.group(2), "guncelleme": m.group(3)}


# ---------------- Kalshi ----------------
def _kalshi_events(seri):
    return json.loads(_get(KALSHI.format(s=seri))).get("events") or []


def _kalshi_olasilik(mk):
    bid, ask = _f(mk.get("yes_bid_dollars")), _f(mk.get("yes_ask_dollars"))
    if bid is not None and ask is not None and ask > 0 and (ask - bid) <= 0.25:
        return (bid + ask) / 2.0
    return _f(mk.get("last_price_dollars"))


def kalshi_esik_medyan(markets):
    """'Above X' eşik piyasalarından P(değer > X) eğrisini çıkarıp medyanı (P=0.5) doğrusal ara değerle bulur."""
    pts = []
    for mk in markets:
        if str(mk.get("strike_type") or "greater") not in ("greater", "greater_or_equal"):
            continue
        x, p = _f(mk.get("floor_strike")), _kalshi_olasilik(mk)
        if x is None or p is None:
            continue
        pts.append((x, p))
    pts = sorted(set(pts))
    if len(pts) < 2:
        return None
    # monoton azalan olmalı; küçük gürültüyü yumuşat
    for i in range(1, len(pts)):
        if pts[i][1] > pts[i - 1][1]:
            pts[i] = (pts[i][0], pts[i - 1][1])
    if pts[0][1] < 0.5 or pts[-1][1] > 0.5:
        return None   # medyan aralık dışında: tahmin üretme
    for (x1, p1), (x2, p2) in zip(pts, pts[1:]):
        if p1 >= 0.5 >= p2:
            if p1 == p2:
                return (x1 + x2) / 2.0
            return x1 + (p1 - 0.5) * (x2 - x1) / (p1 - p2)
    return None


def _ay_kodu(yil, ay):
    return f"{yil % 100:02d}{['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'][ay - 1]}"


def kalshi():
    sonuc = {}
    simdi = datetime.now(timezone.utc)
    for anahtar, seri in (("core_pce_mom", "KXPCECORE"), ("cpi_mom", "KXCPI"), ("core_cpi_mom", "KXCPICORE"),
                          ("core_cpi_yoy", "KXCPICOREYOY"), ("nfp", "KXPAYROLLS"), ("issizlik", "KXU3"), ("gdp", "KXGDP")):
        try:
            evs = []
            for e in _kalshi_events(seri):
                mk = e.get("markets") or []
                kapanis = min((m.get("close_time") or "9" for m in mk), default="9")
                try:
                    kt = datetime.fromisoformat(kapanis.replace("Z", "+00:00"))
                except Exception:
                    continue
                if kt >= simdi:
                    evs.append((kt, e))
            if not evs:
                continue
            kt, e = sorted(evs, key=lambda x: x[0])[0]
            med = kalshi_esik_medyan(e.get("markets") or [])
            if med is None:
                continue
            sonuc[anahtar] = {"medyan": med, "baslik": e.get("title") or "", "kapanis": kt.isoformat(),
                              "ticker": e.get("event_ticker")}
        except Exception:
            continue
    try:
        evs = []
        for e in _kalshi_events("KXFEDDECISION"):
            mk = e.get("markets") or []
            kapanis = min((m.get("close_time") or "9" for m in mk), default="9")
            kt = datetime.fromisoformat(kapanis.replace("Z", "+00:00"))
            if kt >= simdi:
                evs.append((kt, e))
        if evs:
            kt, e = sorted(evs, key=lambda x: x[0])[0]
            o = {"indirim": 0.0, "sabit": 0.0, "artirim": 0.0}
            for mk in e.get("markets") or []:
                tk = str(mk.get("ticker") or "").rsplit("-", 1)[-1]
                p = _kalshi_olasilik(mk) or 0.0
                if tk.startswith("C"):
                    o["indirim"] += p
                elif tk.startswith("H") and tk != "H0":
                    o["artirim"] += p
                elif tk == "H0":
                    o["sabit"] += p
            top = sum(o.values())
            if top > 0:
                o = {k: v / top for k, v in o.items()}
                o["tarih"] = kt.astimezone(timezone.utc).strftime("%d.%m.%Y")
                sonuc["fed"] = o
    except Exception:
        pass
    if not sonuc:
        raise RuntimeError("Kalshi verisi yok")
    return sonuc


# ---------------- Polymarket ----------------
def _poly_kova(baslik):
    s = str(baslik or "").replace("%", "").strip()
    m = re.match(r"^[≤<]=?\s*(-?\d+(?:\.\d+)?)$", s)
    if m:
        return float(m.group(1)), "alt"
    m = re.match(r"^[≥>]=?\s*(-?\d+(?:\.\d+)?)|(-?\d+(?:\.\d+)?)\s*\+$", s)
    if m:
        return float(m.group(1) or m.group(2)), "ust"
    try:
        return float(s), "tam"
    except Exception:
        return None


def poly_dagilim(markets):
    kovalar = []
    for mk in markets:
        if mk.get("closed"):
            continue
        try:
            fiyatlar = json.loads(mk.get("outcomePrices") or "[]")
            sonuclar = json.loads(mk.get("outcomes") or "[]")
            p = float(fiyatlar[[str(o).lower() for o in sonuclar].index("yes")])
        except Exception:
            continue
        k = _poly_kova(mk.get("groupItemTitle"))
        if k is None:
            continue
        kovalar.append((k[0], k[1], p))
    top = sum(p for _, _, p in kovalar)
    if not kovalar or top <= 0:
        return None
    kovalar = [(v, t, p / top) for v, t, p in kovalar]
    en = max(kovalar, key=lambda x: x[2])
    tam = sorted([(v, p) for v, t, p in kovalar if t == "tam"])
    medyan = None
    if tam:
        kum = sum(p for _, t, p in kovalar if t == "alt")
        for v, p in tam:
            kum += p
            if kum >= 0.5:
                medyan = v
                break
    return {"en_olasi": en[0], "en_olasi_tip": en[1], "en_olasi_p": en[2], "medyan": medyan}


def polymarket():
    simdi = datetime.now(timezone.utc)
    sonuc = {}
    bulunan = {}
    for q in ("PCE", "CPI", "Fed decision"):
        try:
            for e in json.loads(_get(POLY.format(q=urllib.parse.quote(q)))).get("events") or []:
                if e.get("closed"):
                    continue
                try:
                    bitis = datetime.fromisoformat(str(e.get("endDate")).replace("Z", "+00:00"))
                except Exception:
                    continue
                if bitis < simdi:
                    continue
                bulunan[e.get("slug") or e.get("id")] = (bitis, e)
        except Exception:
            continue
    kaliplar = [
        ("core_pce_mom", r"^Core PCE MoM - (\w+) (\d{4})$"),
        ("core_pce_yoy", r"^Core PCE YoY - (\w+) (\d{4})$"),
        ("pce_mom", r"^PCE MoM - (\w+) (\d{4})$"),
        ("pce_yoy", r"^PCE YoY - (\w+) (\d{4})$"),
        ("core_cpi_mom", r"^Core CPI MoM - (\w+) (\d{4})$"),
        ("core_cpi_yoy", r"^Core CPI YoY - (\w+) (\d{4})$"),
    ]
    for bitis, e in sorted(bulunan.values(), key=lambda x: x[0]):
        baslik = str(e.get("title") or "").strip()
        for anahtar, kal in kaliplar:
            m = re.match(kal, baslik)
            if m and anahtar not in sonuc and m.group(1).lower() in AYLAR:
                d = poly_dagilim(e.get("markets") or [])
                if d:
                    d["donem"] = f"{m.group(2)}-{AYLAR.index(m.group(1).lower()) + 1:02d}"
                    sonuc[anahtar] = d
        m = re.match(r"^Fed [Dd]ecision in (\w+)\??$", baslik)
        if m and "fed" not in sonuc:
            o = {"indirim": 0.0, "sabit": 0.0, "artirim": 0.0}
            for mk in e.get("markets") or []:
                soru = str(mk.get("question") or "").lower()
                try:
                    fiyatlar = json.loads(mk.get("outcomePrices") or "[]")
                    sonuclar = json.loads(mk.get("outcomes") or "[]")
                    p = float(fiyatlar[[str(x).lower() for x in sonuclar].index("yes")])
                except Exception:
                    continue
                if "decrease" in soru:
                    o["indirim"] += p
                elif "increase" in soru:
                    o["artirim"] += p
                elif "no change" in soru:
                    o["sabit"] += p
            top = sum(o.values())
            if top > 0:
                o = {k: v / top for k, v in o.items()}
                o["ay"] = AY_TR[AYLAR.index(m.group(1).lower())] if m.group(1).lower() in AYLAR else m.group(1)
                o["yil"] = bitis.year
                sonuc["fed"] = o
    if not sonuc:
        raise RuntimeError("Polymarket verisi yok")
    return sonuc


def ek_kaynaklari_cek():
    isler = {"Cleveland Fed": cleveland, "Atlanta Fed GDPNow": gdpnow, "Kalshi": kalshi, "Polymarket": polymarket}
    veri, durum = {}, {}
    from concurrent.futures import wait
    ex = ThreadPoolExecutor(max_workers=4)
    gelecek = {ad: ex.submit(fn) for ad, fn in isler.items()}
    wait(list(gelecek.values()), timeout=30)   # yavaş kaynak (Kalshi/Polymarket) tüm raporu bekletmez
    for ad, f in gelecek.items():
        if not f.done():
            veri[ad] = None
            durum[ad] = {"ok": False, "hata": "zaman aşımı (30 sn)"}
            continue
        try:
            veri[ad] = f.result()
            durum[ad] = {"ok": True, "hata": ""}
        except Exception as e:
            veri[ad] = None
            durum[ad] = {"ok": False, "hata": f"{type(e).__name__}: {e}"[:160]}
    ex.shutdown(wait=False, cancel_futures=True)
    return {"veri": veri, "durum": durum}
