# -*- coding: utf-8 -*-
"""Çok kaynaklı ücretsiz ekonomik takvim (2★/3★) ve canlı piyasa (DXY, Ons, US10Y, Nasdaq) çekici.

Kaynaklar (tamamı ücretsiz, API anahtarsız, canlı):
  1. ForexFactory (JSON, yedek XML)
  2. FXStreet Takvim API (HIGH / MEDIUM)
  3. FXEmpire Takvim API (impact 3 / 2)
  4. Myfxbook Takvim RSS
Piyasa anlık (Yahoo Finance):
  - DXY (DX-Y.NYB)
  - Ons Altın / XAUUSD (GC=F)
  - ABD 10Y Tahvil / US10Y (^TNX)
  - Nasdaq 100 / US100 (^NDX, yedek NQ=F)
"""
import html as _html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

TSI = timezone(timedelta(hours=3))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

FF_JSON = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FF_XML = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
FXS_URL = "https://calendar-api.fxstreet.com/en/api/v1/eventDates/{a}/{b}?volatilities=HIGH&volatilities=MEDIUM"
FXE_URL = "https://www.fxempire.com/api/v1/en/economic-calendar?dateFrom={a}&dateTo={b}&timezone=UTC&impact={i}"
MFX_RSS = "https://www.myfxbook.com/rss/forex-economic-calendar-events"

ULKE_PARA = {
    "united-states": "USD", "united states": "USD", "us": "USD", "usa": "USD",
    "euro-area": "EUR", "euro area": "EUR", "eurozone": "EUR", "germany": "EUR",
    "france": "EUR", "italy": "EUR", "spain": "EUR", "netherlands": "EUR", "eu": "EUR",
    "united-kingdom": "GBP", "united kingdom": "GBP", "uk": "GBP",
    "japan": "JPY", "jp": "JPY",
    "canada": "CAD", "ca": "CAD",
    "australia": "AUD", "au": "AUD",
    "new-zealand": "NZD", "new zealand": "NZD", "nz": "NZD",
    "switzerland": "CHF", "ch": "CHF",
    "china": "CNY", "cn": "CNY",
    "turkey": "TRY", "turkiye": "TRY", "tr": "TRY",
}

MAJORS = {"USD", "EUR", "GBP", "JPY", "CAD", "AUD", "NZD", "CHF", "CNY"}


def _http_get(url, headers=None, timeout=8, retries=1):
    hdrs = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
    raise last_err


def _clean_val(val, unit=None):
    if val is None:
        return ""
    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "n/a", "-", "--"):
        return ""
    if unit and unit not in s and re.match(r"^-?\d+(\.\d+)?$", s):
        if unit in ("%", "K", "M", "B", "T"):
            s = f"{s}{unit}"
    return s


def _parse_iso(s):
    s = str(s).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _para_of(country_or_ccy):
    s = str(country_or_ccy or "").strip()
    if not s:
        return ""
    up = s.upper()
    if len(up) == 3 and up.isalpha():
        return up
    return ULKE_PARA.get(s.lower().replace("_", "-"), up[:3] if len(up) >= 3 else up)


def _make_event(kaynak, dt_utc, para, ad, yildiz, beklenti="", onceki="", gerceklesen=""):
    return {
        "kaynak": kaynak,
        "dt_utc": dt_utc,
        "ts": int(dt_utc.timestamp()),
        "para": _para_of(para),
        "ad": _html.unescape(str(ad or "").strip()),
        "yildiz": int(yildiz) if yildiz in (2, 3) else 0,
        "beklenti": _clean_val(beklenti),
        "onceki": _clean_val(onceki),
        "gerceklesen": _clean_val(gerceklesen),
    }


def _on_tsi_date(dt_utc, hedef_gun):
    return dt_utc.astimezone(TSI).date() == hedef_gun


def parse_forexfactory_json(raw, hedef_gun):
    etki_map = {"high": 3, "medium": 2}
    out = []
    for item in json.loads(raw):
        imp = etki_map.get(str(item.get("impact", "")).lower(), 0)
        if imp < 2:
            continue
        try:
            dt = _parse_iso(item["date"])
        except Exception:
            continue
        if not _on_tsi_date(dt, hedef_gun):
            continue
        out.append(_make_event(
            "ForexFactory", dt, item.get("country", ""), item.get("title", ""),
            imp, item.get("forecast", ""), item.get("previous", ""), item.get("actual", "")
        ))
    return out


def parse_forexfactory_xml(raw, hedef_gun):
    etki_map = {"high": 3, "medium": 2}
    out = []
    root = ET.fromstring(raw)
    for el in root.iter("event"):
        g = lambda k: (el.findtext(k) or "").strip()
        imp = etki_map.get(g("impact").lower(), 0)
        if imp < 2:
            continue
        try:
            t_str = g("time").lower()
            if re.match(r"^\d{1,2}:\d{2}(am|pm)$", t_str):
                dt = datetime.strptime(f"{g('date')} {t_str}", "%m-%d-%Y %I:%M%p").replace(tzinfo=timezone.utc)
            else:
                dt = datetime.strptime(g("date"), "%m-%d-%Y").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if not _on_tsi_date(dt, hedef_gun):
            continue
        out.append(_make_event("ForexFactory", dt, g("country"), g("title"), imp, g("forecast"), g("previous")))
    return out


def fetch_forexfactory(hedef_gun):
    try:
        return parse_forexfactory_json(_http_get(FF_JSON), hedef_gun)
    except Exception:
        return parse_forexfactory_xml(_http_get(FF_XML), hedef_gun)


def parse_fxstreet(raw, hedef_gun):
    etki_map = {"HIGH": 3, "MEDIUM": 2}
    out = []
    for item in json.loads(raw):
        imp = etki_map.get(str(item.get("volatility", "")).upper(), 0)
        if imp < 2:
            continue
        try:
            dt = _parse_iso(item["dateUtc"])
        except Exception:
            continue
        if not _on_tsi_date(dt, hedef_gun):
            continue
        unit = item.get("unit") or ""
        out.append(_make_event(
            "FXStreet", dt, item.get("currencyCode") or item.get("countryCode", ""),
            item.get("name", ""), imp,
            _clean_val(item.get("consensus"), unit),
            _clean_val(item.get("previous"), unit),
            _clean_val(item.get("actual"), unit),
        ))
    return out


def fetch_fxstreet(hedef_gun):
    bas = datetime(hedef_gun.year, hedef_gun.month, hedef_gun.day, 0, 0, tzinfo=TSI).astimezone(timezone.utc)
    son = datetime(hedef_gun.year, hedef_gun.month, hedef_gun.day, 23, 59, 59, tzinfo=TSI).astimezone(timezone.utc)
    url = FXS_URL.format(a=bas.strftime("%Y-%m-%dT%H:%M:%SZ"), b=son.strftime("%Y-%m-%dT%H:%M:%SZ"))
    raw = _http_get(url, headers={"Referer": "https://www.fxstreet.com/", "Origin": "https://www.fxstreet.com"})
    return parse_fxstreet(raw, hedef_gun)


def parse_fxempire(raw, hedef_gun):
    out = []
    data = json.loads(raw)
    for day_obj in (data.get("calendar") or []):
        for item in (day_obj.get("events") or []):
            cat = str(item.get("category", "")).lower()
            name = str(item.get("name", ""))
            if "holiday" in cat or re.search(r"holiday|poya day|bank holiday|day off|market closed", name, re.I):
                continue
            imp = item.get("impact")
            if imp not in (2, 3):
                continue
            try:
                dt = _parse_iso(item["date"])
            except Exception:
                continue
            if not _on_tsi_date(dt, hedef_gun):
                continue
            out.append(_make_event(
                "FXEmpire", dt, item.get("country", ""), name, imp,
                item.get("forecast", ""), item.get("previous", ""), item.get("actual", "")
            ))
    return out


def fetch_fxempire(hedef_gun):
    d_from = (hedef_gun - timedelta(days=1)).isoformat()
    d_to = hedef_gun.isoformat()
    out = []
    seen = set()
    for imp in (3, 2):
        raw = _http_get(FXE_URL.format(a=d_from, b=d_to, i=imp))
        for ev in parse_fxempire(raw, hedef_gun):
            key = (ev["ts"], ev["para"], ev["ad"].lower())
            if key not in seen:
                seen.add(key)
                out.append(ev)
    return out


def parse_myfxbook(raw, hedef_gun):
    etki_map = {"high": 3, "medium": 2}
    out = []
    root = ET.fromstring(raw)
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        desc = (item.findtext("description") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        dt = None
        for fmt in ("%a, %d %b %Y %H:%M %Z", "%a, %d %b %Y %H:%M:%S %Z", "%a, %d %b %Y %H:%M:%S %z"):
            try:
                dt = datetime.strptime(pub, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                else:
                    dt = dt.astimezone(timezone.utc)
                break
            except Exception:
                continue
        if dt is None or not _on_tsi_date(dt, hedef_gun):
            continue
        m_imp = re.search(r"sprite-(high|medium|low)-impact|>(High|Medium|Low)<", desc, re.I)
        imp_str = (m_imp.group(1) or m_imp.group(2) or "").lower() if m_imp else ""
        imp = etki_map.get(imp_str, 0)
        if imp < 2:
            continue
        tds = [re.sub(r"<[^>]+>", "", td).strip() for td in re.findall(r"<td[^>]*>(.*?)</td>", desc, re.S | re.I)]
        onceki = beklenti = gerceklesen = ""
        if len(tds) >= 3:
            onceki, beklenti, gerceklesen = tds[-3], tds[-2], tds[-1]
        para = ""
        m_ccy = re.match(r"^(USD|EUR|GBP|JPY|CAD|AUD|NZD|CHF|CNY|TRY)\b", title)
        if m_ccy:
            para = m_ccy.group(1)
            ad = title[len(para):].strip(" -:")
        else:
            ad = title
            tl = title.lower()
            for k, v in ULKE_PARA.items():
                if len(k) > 2 and k in tl:
                    para = v
                    break
        out.append(_make_event("Myfxbook", dt, para, ad, imp, beklenti, onceki, gerceklesen))
    return out


def fetch_myfxbook(hedef_gun):
    return parse_myfxbook(_http_get(MFX_RSS), hedef_gun)


def _norm_title(ad):
    s = ad.lower()
    replacements = [
        ("core personal consumption expenditures - price index", "core pce price index"),
        ("personal consumption expenditures - price index", "pce price index"),
        ("core personal consumption expenditures", "core pce"),
        ("personal consumption expenditures", "pce"),
        ("gross domestic product", "gdp"),
        ("consumer price index", "cpi"),
        ("producer price index", "ppi"),
        ("nonfarm payrolls", "non farm payrolls"),
        ("non-farm payrolls", "non farm payrolls"),
        ("non-farm employment change", "non farm payrolls"),
        ("month-over-month", "mom"),
        ("m/m", "mom"),
        ("quarter-over-quarter", "qoq"),
        ("q/q", "qoq"),
        ("year-over-year", "yoy"),
        ("y/y", "yoy"),
        ("final ", ""),
        ("preliminary ", "prelim "),
        ("advance ", ""),
        ("flash ", ""),
        ("annualized", ""),
        ("united states ", ""),
        ("us ", ""),
        ("eurozone ", ""),
        ("canada ", ""),
    ]
    for a, b in replacements:
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    toks = [t for t in s.split() if t not in ("the", "of", "in", "for", "and", "index", "rate", "sa", "nsa")]
    return set(toks)


def _benzer_olay(e1, e2):
    if e1["para"] != e2["para"]:
        return False
    if abs(e1["ts"] - e2["ts"]) > 5400:
        return False
    t1, t2 = _norm_title(e1["ad"]), _norm_title(e2["ad"])
    if not t1 or not t2:
        return False
    # Ayırt edici niteleyiciler uyuşmalı (Core vs manşet, GDP vs GDP Price Index, Income vs Spending, ex-kalemler)
    for ayirici in ("core", "price", "deflator", "ex", "excluding", "income", "spending", "sales", "orders", "stock", "change"):
        if (ayirici in t1) != (ayirici in t2):
            return False
    for p in ("mom", "yoy", "qoq"):
        in1, in2 = p in t1, p in t2
        if in1 != in2 and ({"mom", "yoy", "qoq"} & t1) and ({"mom", "yoy", "qoq"} & t2):
            return False
    inter = len(t1 & t2)
    union = len(t1 | t2)
    jacc = inter / union if union else 0.0
    sub = inter / min(len(t1), len(t2))
    return jacc >= 0.55 or (inter >= 2 and sub >= 0.8)


def _sayisal_deger(s):
    if not s:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s.replace(",", "."))
    return float(m.group(0)) if m else None


# Tatil / piyasa kapalı kayıtları veri değildir (FXEmpire bunları 3★ olarak listeler; 25.12.2026'da 80+ "Christmas" kaydı).
TATIL_KALIP = re.compile(
    r"\bholiday\b|christmas|\bboxing day\b|new year|thanksgiving|good friday|easter|poya day|day off|market closed|"
    r"independence day|national day|bank holiday|martin luther king|presidents.? day|memorial day|labor day|juneteenth|"
    r"\bholiday eve\b|\beve\b$",
    re.I,
)


def tatil_mi(ad):
    return bool(TATIL_KALIP.search(str(ad or "")))


def birlestir_olaylar(kaynak_olaylari):
    """Farklı kaynaklardan gelen 2★/3★ olayları tek listede birleştirir, beklentileri yan yana toplar."""
    gruplar = []
    for kaynak, olaylar in kaynak_olaylari.items():
        for ev in olaylar:
            if ev["yildiz"] < 2 or tatil_mi(ev.get("ad")):
                continue
            eslesti = False
            for grp in gruplar:
                if _benzer_olay(grp["temsilci"], ev):
                    grp["kaynaklar"][kaynak] = ev
                    if ev["yildiz"] > grp["yildiz"]:
                        grp["yildiz"] = ev["yildiz"]
                    if kaynak == "ForexFactory":
                        grp["ad"] = ev["ad"]
                    if not grp["onceki"] and ev["onceki"]:
                        grp["onceki"] = ev["onceki"]
                    if not grp["gerceklesen"] and ev["gerceklesen"]:
                        grp["gerceklesen"] = ev["gerceklesen"]
                    eslesti = True
                    break
            if not eslesti:
                gruplar.append({
                    "temsilci": ev,
                    "ts": ev["ts"],
                    "dt_utc": ev["dt_utc"],
                    "para": ev["para"],
                    "ad": ev["ad"],
                    "yildiz": ev["yildiz"],
                    "onceki": ev["onceki"],
                    "gerceklesen": ev["gerceklesen"],
                    "kaynaklar": {kaynak: ev},
                })

    sonuc = []
    for grp in gruplar:
        beklentiler = {}
        sayisallar = []
        for k, ev in grp["kaynaklar"].items():
            b = ev["beklenti"] or "veri yok"
            beklentiler[k] = b
            v = _sayisal_deger(ev["beklenti"])
            if v is not None:
                sayisallar.append((k, ev["beklenti"], v))

        if len(sayisallar) >= 2:
            vals = [x[2] for x in sayisallar]
            if max(vals) - min(vals) <= 0.051:
                uzlasi = f"{len(sayisallar)} kaynak hemfikir ({sayisallar[0][1]})"
            else:
                fark_str = " / ".join(f"{k}: {txt}" for k, txt, _ in sayisallar)
                uzlasi = f"{len(sayisallar)} kaynakta ayrışma ({fark_str})"
        elif len(sayisallar) == 1:
            uzlasi = f"teyit yetersiz (1 kaynak: {sayisallar[0][1]})"
        else:
            uzlasi = "sayısal beklenti yok (konuşma/açıklama veya veri yok)"

        sonuc.append({
            "ts": grp["ts"],
            "saat_tsi": grp["dt_utc"].astimezone(TSI).strftime("%H:%M"),
            "para": grp["para"],
            "ad": grp["ad"],
            "yildiz": grp["yildiz"],
            "onceki": grp["onceki"] or "veri yok",
            "gerceklesen": grp["gerceklesen"] or "",
            "beklentiler": beklentiler,
            "beklenti_kaynak_sayisi": len(sayisallar),
            "toplam_kaynak_sayisi": len(grp["kaynaklar"]),
            "uzlasi": uzlasi,
            "majormu": grp["para"] in MAJORS,
        })

    sonuc.sort(key=lambda x: (-x["yildiz"], 0 if x["majormu"] else 1, x["ts"], x["para"], x["ad"]))
    return sonuc


def tum_takvimleri_cek(hedef_gun, zaman_asimi=25):
    """4 kaynağı PARALEL çeker; yavaş/engelli kaynak (ör. Myfxbook) diğerlerini bekletmez.
    Her kaynak kısa zaman aşımı + tek tekrar kullanır; toplam süre zaman_asimi ile sınırlıdır."""
    from concurrent.futures import ThreadPoolExecutor, wait
    fetchers = [
        ("ForexFactory", fetch_forexfactory),
        ("FXStreet", fetch_fxstreet),
        ("FXEmpire", fetch_fxempire),
        ("Myfxbook", fetch_myfxbook),
    ]
    kaynak_olaylari, durum = {}, {}
    ex = ThreadPoolExecutor(max_workers=len(fetchers))
    gelecek = {ad: ex.submit(fn, hedef_gun) for ad, fn in fetchers}
    wait(list(gelecek.values()), timeout=zaman_asimi)
    for ad, f in gelecek.items():
        if not f.done():
            kaynak_olaylari[ad] = []
            durum[ad] = {"ok": False, "sayi": 0, "hata": f"zaman aşımı ({zaman_asimi} sn)"}
            continue
        try:
            evs = f.result()
            kaynak_olaylari[ad] = evs
            durum[ad] = {"ok": True, "sayi": len(evs), "hata": ""}
        except Exception as exc:
            kaynak_olaylari[ad] = []
            durum[ad] = {"ok": False, "sayi": 0, "hata": f"{type(exc).__name__}: {exc}"}
    ex.shutdown(wait=False, cancel_futures=True)
    olaylar = birlestir_olaylar(kaynak_olaylari)
    return {"olaylar": olaylar, "durum": durum}


def _yahoo_son(sembol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sembol)}?interval=1d&range=5d"
    raw = _http_get(url, timeout=12, retries=1)
    data = json.loads(raw)
    res = data["chart"]["result"][0]
    meta = res.get("meta") or {}
    son = meta.get("regularMarketPrice")
    closes = [c for c in (res.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c is not None]
    if son is None and closes:
        son = closes[-1]
    onceki = meta.get("previousClose") or meta.get("regularMarketPreviousClose")
    if onceki is None and len(closes) >= 2:
        onceki = closes[-2]
    if onceki is None:
        onceki = meta.get("chartPreviousClose")
    if son is None:
        return None
    son = float(son)
    onceki = float(onceki) if onceki is not None else None
    degisim_yuzde = ((son - onceki) / onceki * 100.0) if (onceki and onceki != 0) else None
    degisim_fark = (son - onceki) if onceki is not None else None
    return {"fiyat": son, "onceki": onceki, "degisim_yuzde": degisim_yuzde, "degisim_fark": degisim_fark, "sembol": sembol}


def piyasa_anlik():
    """Canlı DXY, Ons Altın (XAUUSD), US10Y ve Nasdaq (US100) verilerini çeker. Yoksa None döner."""
    sonuc = {}
    hedefler = {
        "DXY": ["DX-Y.NYB"],
        "XAUUSD": ["GC=F", "XAUUSD=X"],
        "US10Y": ["^TNX"],
        "US100": ["^NDX", "NQ=F"],
    }
    for ad, semboller in hedefler.items():
        val = None
        for sem in semboller:
            try:
                val = _yahoo_son(sem)
                if val is not None:
                    break
            except Exception:
                continue
        sonuc[ad] = val
    return sonuc
