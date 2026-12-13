# -*- coding: utf-8 -*-
"""🌍 Dünya Ekonomik Takvim konusu (ForexBot grubu, konu sayfası) - 13.12.2026 (t77u/t78u).

Ne yapar (ücretsiz, anahtarsız, elle giriş YOK; rakam UYDURULMAZ):
  1) Tüm dünya (tüm para birimleri/ülkeler) 3★ (yüksek) ve 2★ (orta) etkili verileri toplar.
  2) Her verinin BEKLENTİSİNİ bağımsız kaynaklardan çapraz teyit eder: 2★ için en az 2, 3★ için en az 3 kaynak.
     Kaynaklar (hepsi ücretsiz, anahtarsız): ForexFactory (JSON, yedek XML), FXStreet takvim API, FXEmpire takvim API,
     Nasdaq ekonomik takvim API, Myfxbook takvim RSS. Yeterli kaynak yoksa: "⚠️ teyit yetersiz (N kaynak)".
  3) Ons (XAUUSD), EURUSD, USDJPY, US100'ü DOĞRUDAN etkileyenleri 🎯 ile işaretler (USD -> dördü, EUR -> EURUSD, JPY -> USDJPY).
  4) 🎯 veriler için senaryolar: beklentiye uygun / beklentiden iyi / beklentiden kötü / önceki ile aynı (sabit) ->
     her enstrüman için yükseliş / düşüş / nötr + işlem doğrultusu (Long / Short / İşlem yok). Kurallar aşağıda (YON_KURALLARI).
  5) Kontrol ajanları (mevcut akış ajanları: akis_fx / akis_emtia / akis_endeks, akis_baglam, faiz_bot) state dosyalarından
     okunur ve beklenti yönünü oylar (teyit / çelişki / veri yok). Sonuç state/dunya_takvim_karar.json'a yazılır; karar verici
     ajan (akis_birlestirici.py) bu dosyayı okur (bilgi amaçlı satır; mevcut 3★ işlem kuralları AYNEN sürer).
  6) Veri açıklanınca: gerçekleşen / beklenti, sürpriz yönü, gerçekleşen senaryo ve ilk piyasa tepkisi (Yahoo 5 dk).
  7) 3★ günlerinde PDF: etkilenen enstrümanlar için YALNIZCA Long / Short likidite (iğne) bölgeleri (dunya_takvim_pdf.py).

Konu: "🌍 Dünya Ekonomik Takvim" ilk çalıştırmada bot tarafından açılır (createForumTopic), kimlik state/konular.json
['konular']['dunya_takvim'] (ya da ortam KONU_DUNYA_TAKVIM_ID) içine yazılır ve konu kapatılır (yalnız yöneticiler yazar).
Haber akışı bu konuya GİTMEZ (telegram_konular.KONULAR'a eklenmedi; yalnız bu betik yazar).

Zamanlama (PC, Görev Zamanlayıcı 'Masa Dunya Takvim', 15 dk'da bir: dunya_takvim.py --oto):
  hafta içi 08:30 sonrası günlük gönderi (günde 1) | pazartesi haftalık özet (haftada 1) |
  3★ 🎯 veriden 45-75 dk önce güncelleme (+ PDF) | 3★ 🎯 veri açıklandıktan 5-120 dk sonra sonuç mesajı (veri başına 1).
Komut satırı:
  python dunya_takvim.py --dry-run [--gunluk|--haftalik|--oto] [--cikti KLASOR]   (Telegram'a hiçbir şey GÖNDERMEZ)
  python dunya_takvim.py --kaynak-test      (her kaynağın canlı çalışıp çalışmadığını yazar)
  python dunya_takvim.py --konu-kur         (yalnız konuyu açar/kapatır)
Gizli bilgi: TELEGRAM_BOT_TOKEN yalnız ortamdan okunur; ekrana / günlüğe yazılmaz."""
import html as _html
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

try:   # Windows sertifika deposu (PC); yoksa sessizce geç
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

TSI = timezone(timedelta(hours=3))
HOME = os.environ.get("MASA_HOME") or os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HOME, "state")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
KONU_ANAHTAR, KONU_ADI, KONU_RENK, KONU_ENV = "dunya_takvim", "🌍 Dünya Ekonomik Takvim", 0xCB86DB, "KONU_DUNYA_TAKVIM_ID"
ENSTRUMANLAR = ("XAUUSD", "EURUSD", "USDJPY", "US100")
ENS_AD = {"XAUUSD": "Ons", "EURUSD": "EURUSD", "USDJPY": "USDJPY", "US100": "US100"}
DOGRUDAN = {"USD": ENSTRUMANLAR, "EUR": ("EURUSD",), "JPY": ("USDJPY",)}
GEREKEN = {3: 3, 2: 2}            # yıldız -> en az kaç bağımsız kaynakta beklenti
KAYNAK_AD = {"ff": "ForexFactory", "fxstreet": "FXStreet", "fxempire": "FXEmpire", "nasdaq": "Nasdaq", "myfxbook": "Myfxbook"}
KISA = {"ff": "FF", "fxstreet": "FXS", "fxempire": "FXE", "nasdaq": "NDQ", "myfxbook": "MFX"}
SIRA = ("ff", "fxstreet", "fxempire", "myfxbook", "nasdaq")
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
TG_LIMIT = 3900

# ------------------------------------------------------------------ ülke -> para birimi
ULKE_PARA = {
    "united states": "USD", "us": "USD", "usa": "USD", "euro area": "EUR", "euro zone": "EUR", "eurozone": "EUR", "european union": "EUR",
    "emu": "EUR", "eu": "EUR", "germany": "EUR", "de": "EUR", "france": "EUR", "fr": "EUR", "italy": "EUR", "it": "EUR", "spain": "EUR",
    "es": "EUR", "netherlands": "EUR", "portugal": "EUR", "ireland": "EUR", "austria": "EUR", "belgium": "EUR", "finland": "EUR",
    "greece": "EUR", "slovakia": "EUR", "slovenia": "EUR", "latvia": "EUR", "lithuania": "EUR", "estonia": "EUR", "croatia": "EUR",
    "japan": "JPY", "jp": "JPY", "united kingdom": "GBP", "uk": "GBP", "gb": "GBP", "canada": "CAD", "ca": "CAD", "australia": "AUD",
    "au": "AUD", "new zealand": "NZD", "nz": "NZD", "switzerland": "CHF", "ch": "CHF", "china": "CNY", "cn": "CNY", "hong kong": "HKD",
    "india": "INR", "in": "INR", "brazil": "BRL", "mexico": "MXN", "mx": "MXN", "south africa": "ZAR", "south korea": "KRW",
    "singapore": "SGD", "sweden": "SEK", "se": "SEK", "norway": "NOK", "no": "NOK", "turkey": "TRY", "türkiye": "TRY", "russia": "RUB",
    "ru": "RUB", "indonesia": "IDR", "poland": "PLN", "czech republic": "CZK", "hungary": "HUF", "israel": "ILS", "saudi arabia": "SAR",
    "thailand": "THB", "denmark": "DKK", "chile": "CLP", "colombia": "COP", "argentina": "ARS", "philippines": "PHP", "malaysia": "MYR",
    "taiwan": "TWD", "romania": "RON", "peru": "PEN", "pakistan": "PKR", "vietnam": "VND", "egypt": "EGP", "nigeria": "NGN",
}
EUR_BOLGE = {"germany": "de", "de": "de", "france": "fr", "fr": "fr", "italy": "it", "it": "it", "spain": "es", "es": "es"}
FF_BOLGE = (("german", "de"), ("french", "fr"), ("italian", "it"), ("spanish", "es"))


def para_of(ulke):
    k = str(ulke or "").strip().lower().replace("-", " ")
    return ULKE_PARA.get(k) or (k.upper() if len(k) == 3 else None)


# ------------------------------------------------------------------ yardımcılar
def _sim():
    return time.time()


def _ts_iso(s):
    d = datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _bos(v):
    v = _html.unescape(str(v if v is not None else "")).replace("\xa0", " ").strip()
    return "" if v in ("-", "—", "N/A", "n/a", "None") else v


def sayi(v):
    """'-0.4%' / '215K' / '¥2769B' / '0/9' / 2.6 -> sayı kısmı (float) ya da None.
    K/M/B çarpanı UYGULANMAZ: kaynaklar aynı veriyi '190K' / '190' gibi farklı yazar; karşılaştırma sayı kısmıyla yapılır."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = _bos(v).replace(",", "").replace("$", "").replace("€", "").replace("£", "").replace("¥", "").replace("\u200b", "")
    m = re.match(r"^[<>~]?\s*(-?\d+(?:\.\d+)?)\s*([KMBT%]?)", t, re.I)
    if not m:
        return None
    return float(m.group(1))


def tr(v):
    """Ekranda Türkçe ondalık: '-0.4%' -> '-0,4%'."""
    return re.sub(r"(\d)\.(\d)", r"\1,\2", str(v))


def hm(ts):
    return datetime.fromtimestamp(ts, TSI).strftime("%H:%M")


def _http(url, headers=None, timeout=25):
    h = {"User-Agent": UA, "Accept": "application/json, text/plain, */*"}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def _ev(kaynak, t, para, ad, etki=None, tahmin="", onceki="", gercek="", ulke="", konusma=False, gun_boyu=False):
    return {"kaynak": kaynak, "t": float(t), "para": str(para or "").upper(), "ad": str(ad).strip(), "etki": etki,
            "tahmin": _bos(tahmin), "onceki": _bos(onceki), "gercek": _bos(gercek), "ulke": str(ulke or "").lower(),
            "konusma": bool(konusma), "gun_boyu": bool(gun_boyu)}


def _deger(v, birim):
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)):
        s = f"{v:g}"
        return s + (birim if birim in ("%", "K", "M", "B", "T") else "")
    return str(v)


# ------------------------------------------------------------------ kaynaklar (her biri: getir(bas_ts, son_ts) -> [olay])
FF_JSON = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FF_XML = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
FF_ETKI = {"high": 3, "medium": 2, "low": 1, "holiday": 0}


def parse_ff_json(raw):
    out = []
    for e in json.loads(raw):
        try:
            t = _ts_iso(e["date"])
        except Exception:
            continue
        out.append(_ev("ff", t, e.get("country"), e.get("title", ""), FF_ETKI.get(str(e.get("impact", "")).lower()),
                       e.get("forecast", ""), e.get("previous", ""), e.get("actual", ""),
                       konusma=bool(re.search(r"speaks|testif|press conference|minutes|statement", str(e.get("title")), re.I))))
    return out


def parse_ff_xml(raw):
    out = []
    root = ET.fromstring(raw)
    for e in root.iter("event"):
        g = lambda k: (e.findtext(k) or "").strip()
        try:
            gun = datetime.strptime(g("date"), "%m-%d-%Y")
            sa = g("time").lower()
            if re.match(r"^\d{1,2}:\d{2}(am|pm)$", sa):
                d = datetime.strptime(g("date") + " " + sa, "%m-%d-%Y %I:%M%p").replace(tzinfo=timezone.utc)
                gb = False
            else:
                d, gb = gun.replace(tzinfo=timezone.utc), True
        except Exception:
            continue
        out.append(_ev("ff", d.timestamp(), g("country"), g("title"), FF_ETKI.get(g("impact").lower()), g("forecast"), g("previous"),
                       gun_boyu=gb, konusma=bool(re.search(r"speaks|testif|press conference|minutes", g("title"), re.I))))
    return out


def src_ff(bas, son):
    try:
        return parse_ff_json(_http(FF_JSON))
    except Exception:
        return parse_ff_xml(_http(FF_XML))


FXS_URL = "https://calendar-api.fxstreet.com/en/api/v1/eventDates/{a}/{b}?volatilities=HIGH&volatilities=MEDIUM"
FXS_ETKI = {"HIGH": 3, "MEDIUM": 2, "LOW": 1, "NONE": 0}


def parse_fxs(raw):
    out = []
    for e in json.loads(raw):
        try:
            t = _ts_iso(e["dateUtc"])
        except Exception:
            continue
        u = e.get("unit")
        out.append(_ev("fxstreet", t, e.get("currencyCode"), e.get("name", ""), FXS_ETKI.get(str(e.get("volatility")).upper()),
                       _deger(e.get("consensus"), u), _deger(e.get("previous"), u), _deger(e.get("actual"), u),
                       ulke=e.get("countryCode", ""), konusma=bool(e.get("isSpeech")), gun_boyu=bool(e.get("isAllDay"))))
    return out


def src_fxstreet(bas, son):
    f = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return parse_fxs(_http(FXS_URL.format(a=f(bas), b=f(son)), {"Referer": "https://www.fxstreet.com/", "Origin": "https://www.fxstreet.com"}))


FXE_URL = "https://www.fxempire.com/api/v1/en/economic-calendar?dateFrom={a}&dateTo={b}&timezone=UTC&impact={i}"


def parse_fxe(raw):
    out = []
    for gun in (json.loads(raw).get("calendar") or []):
        for e in gun.get("events") or []:
            if "holiday" in str(e.get("category", "")).lower():
                continue
            try:
                t = _ts_iso(e["date"])
            except Exception:
                continue
            out.append(_ev("fxempire", t, para_of(e.get("country")), e.get("name", ""), e.get("impact"), e.get("forecast", ""),
                           e.get("previous", ""), e.get("actual", ""), ulke=str(e.get("country", "")).replace("-", " "),
                           gun_boyu=bool(e.get("allDay")), konusma=bool(re.search(r"speech|speaks|testimony|minutes", str(e.get("name")), re.I))))
    return out


def src_fxempire(bas, son):
    gunler = []
    d = datetime.fromtimestamp(bas, timezone.utc).date()
    while d <= datetime.fromtimestamp(son, timezone.utc).date():
        gunler.append(d)
        d += timedelta(days=1)
    out, gor = [], set()
    for imp in (3, 2):
        parca = parse_fxe(_http(FXE_URL.format(a=gunler[0], b=gunler[-1], i=imp)))
        if len(parca) >= 50:          # uç 50 olayla sınırlı: gün gün iste
            parca = []
            for g in gunler:
                try:
                    parca += parse_fxe(_http(FXE_URL.format(a=g, b=g, i=imp)))
                except Exception:
                    pass
        for e in parca:
            k = (e["t"], e["ad"], e["ulke"])
            if k not in gor:
                gor.add(k)
                out.append(e)
    return out


NDQ_URL = "https://api.nasdaq.com/api/calendar/economicevents?date={d}"


def _et_ofs(gun):
    """ABD Doğu saati farkı (saat): yaz saati mart 2. pazar - kasım 1. pazar."""
    try:
        from zoneinfo import ZoneInfo
        return datetime(gun.year, gun.month, gun.day, 12, tzinfo=ZoneInfo("America/New_York")).utcoffset().total_seconds() / 3600
    except Exception:
        def pazar(ay, n):
            d = datetime(gun.year, ay, 1)
            d += timedelta(days=(6 - d.weekday()) % 7)
            return (d + timedelta(days=7 * (n - 1))).date()
        return -4 if pazar(3, 2) <= gun < pazar(11, 1) else -5


def parse_nasdaq(raw, gun):
    """Nasdaq: 'gmt' alanı aslında ABD Doğu saati; date=G sorgusu G-1 gününün olaylarını döndürür (13.12.2026 canlı denemesi)."""
    out = []
    ofs = _et_ofs(gun)
    for r in ((json.loads(raw).get("data") or {}).get("rows") or []):
        g = _bos(r.get("gmt"))
        m = re.match(r"^(\d{1,2}):(\d{2})$", g)
        if m:
            t = datetime(gun.year, gun.month, gun.day, int(m.group(1)), int(m.group(2)), tzinfo=timezone(timedelta(hours=ofs))).timestamp()
            gb = False
        else:
            t, gb = datetime(gun.year, gun.month, gun.day, tzinfo=timezone.utc).timestamp(), True
        out.append(_ev("nasdaq", t, para_of(r.get("country")), _html.unescape(str(r.get("eventName", ""))), None, r.get("consensus"),
                       r.get("previous"), r.get("actual"), ulke=r.get("country", ""), gun_boyu=gb,
                       konusma=bool(re.search(r"speech|speaks|testimony|minutes", str(r.get("eventName")), re.I))))
    return out


def src_nasdaq(bas, son):
    out = []
    d = datetime.fromtimestamp(bas, timezone.utc).date()
    while d <= datetime.fromtimestamp(son, timezone.utc).date():
        if d.weekday() < 5:
            try:
                out += parse_nasdaq(_http(NDQ_URL.format(d=(d + timedelta(days=1)).isoformat())), d)
            except Exception:
                pass
        d += timedelta(days=1)
    if not out:
        raise RuntimeError("nasdaq boş")
    return out


MFX_RSS = "https://www.myfxbook.com/rss/forex-economic-calendar-events"
_ULKELER = sorted(ULKE_PARA, key=len, reverse=True)


def parse_mfx(raw):
    s = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    out = []
    for it in re.findall(r"<item>(.*?)</item>", s, re.S):
        try:
            baslik = _html.unescape(re.search(r"<title>(.*?)</title>", it, re.S).group(1)).strip()
            t = datetime.strptime(re.search(r"<pubDate>(.*?)</pubDate>", it).group(1).strip(), "%a, %d %b %Y %H:%M GMT").replace(tzinfo=timezone.utc)
            desc = _html.unescape(re.search(r"<description>(.*?)</description>", it, re.S).group(1))
        except Exception:
            continue
        imp = re.search(r"sprite-([a-z]+)-impact", desc)
        etki = {"high": 3, "medium": 2, "low": 1, "no": 0}.get(imp.group(1) if imp else "", None)
        tds = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<td>(.*?)</td>", desc, re.S)]
        tds += [""] * (5 - len(tds))
        ulke, ad = "", baslik
        for u in _ULKELER:
            if len(u) > 3 and baslik.lower().startswith(u + " "):
                ulke, ad = u, baslik[len(u) + 1:]
                break
        out.append(_ev("myfxbook", t.timestamp(), para_of(ulke), ad, etki, tds[3], tds[2], tds[4], ulke=ulke,
                       konusma=bool(re.search(r"speech|speaks|testimony|minutes", ad, re.I))))
    return out


def src_myfxbook(bas, son):
    return parse_mfx(_http(MFX_RSS))


KAYNAKLAR = {"ff": src_ff, "fxstreet": src_fxstreet, "fxempire": src_fxempire, "nasdaq": src_nasdaq, "myfxbook": src_myfxbook}
TTL = {"ff": 3 * 3600, "fxstreet": 1800, "fxempire": 3600, "nasdaq": 7200, "myfxbook": 1800}   # FF sık çekilirse 429 verir
TTL_SICAK = 300                    # 3★ veri çevresinde (beklenti / gerçekleşen tazeliği)


def _load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def _save(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


ONBELLEK = lambda: os.path.join(STATE, "dunya_takvim_onbellek.json")


def kaynaklari_al(bas, son, sicak=False, getir=None, onbellek=True):
    """-> ({kaynak: [olay]}, {kaynak: 'canlı'|'önbellek'|'HATA ...'}). Hata fırlatmaz; başarısız kaynak önbellekten (<=24 sa)."""
    getir = getir or KAYNAKLAR
    ob = _load(ONBELLEK(), {}) if onbellek else {}
    simdi = _sim()
    out, durum = {}, {}
    for k, fn in getir.items():
        c = ob.get(k) or {}
        ttl = TTL_SICAK if sicak and k != "ff" else TTL.get(k, 3600)
        kapsar = c.get("bas", 1e18) <= bas + 60 and c.get("son", 0) >= min(son, simdi + 86400 * 6) - 60
        if onbellek and c.get("olaylar") is not None and simdi - c.get("ts", 0) < ttl and kapsar:
            out[k], durum[k] = c["olaylar"], "önbellek"
            continue
        if onbellek and simdi - c.get("hata_ts", 0) < 600 and c.get("olaylar") is None:
            durum[k] = "HATA (10 dk bekleme)"
            continue
        try:
            evs = fn(bas, son)
            out[k], durum[k] = evs, f"canlı ({len(evs)} olay)"
            ob[k] = {"ts": simdi, "bas": bas, "son": son, "olaylar": evs}
        except Exception as e:
            ad = type(e).__name__ + (f" {e.code}" if hasattr(e, "code") else "")
            if c.get("olaylar") is not None and simdi - c.get("ts", 0) < 86400:
                out[k], durum[k] = c["olaylar"], f"eski önbellek ({ad})"
            else:
                durum[k] = f"HATA {ad}"
            c["hata_ts"] = simdi
            ob[k] = c
    if onbellek:
        try:
            _save(ONBELLEK(), ob)
        except Exception:
            pass
    return out, durum


# ------------------------------------------------------------------ ad normalleştirme + eşleştirme
ESANLAM = [
    (r"harmoni[sz]ed index of consumer prices|\bhicp\b", " cpi "), (r"consumer price index|inflation rate|\bcpi\b|consumer prices", " cpi "),
    (r"producer price index|\bppi\b|producer prices", " ppi "), (r"personal consumption expenditures?|\bpce\b", " pce "),
    (r"gross domestic product|\bgdp\b", " gdp "), (r"non[- ]?farm (payrolls|employment change)|\bnfp\b", " nfp "),
    (r"continuing (jobless )?claims", " contclaims "), (r"(initial )?jobless claims|unemployment claims|initial claims", " claims "),
    (r"claimant count( change)?", " claimant "), (r"(ilo )?unemployment rate|jobless rate", " unemp "),
    (r"purchasing managers'? index|\bpmi\b", " pmi "),
    (r"interest rate decision|rate decision|policy rate|official bank rate|cash rate|federal funds rate|fed funds|"
     r"main refinancing( operations)? rate|refinancing rate|deposit facility rate|overnight rate|benchmark (interest )?rate|interest rate", " rate "),
    (r"retail sales", " retail "), (r"industrial production|industrial output", " indprod "), (r"trade balance", " trade "),
    (r"average (hourly )?earnings|wage growth|wages", " earnings "), (r"consumer confidence|consumer sentiment|uom consumer sentiment|michigan consumer sentiment", " conf "),
    (r"business confidence|business climate", " bizconf "), (r"economic sentiment", " econsent "),
    (r"manufacturing|\bmfg\b", " manuf "), (r"\bservices\b", " serv "), (r"composite", " comp "), (r"employment change", " empchange "),
    (r"housing starts", " hstarts "), (r"building permits", " permits "), (r"philly fed|philadelphia fed", " philly "),
    (r"empire state|ny empire", " empire "), (r"ex food (& |and )?energy|\bcore\b", " core "), (r"inflation expectations", " infexp "),
    (r"control group", " control "), (r"retail sales ex autos|ex autos|ex-autos", " retail core "),
]
DURAK = {"index", "the", "of", "s", "a", "sa", "nsa", "n", "change", "final", "flash", "prelim", "preliminary", "advance", "estimate",
         "s&p", "global", "hcob", "au", "jibun", "bank", "survey", "report", "data", "and", "&", "–", "-", "revised", "sentiment", "m",
         "3m", "3mo", "yr", "3mo/yr", "including", "bonus", "excl", "excluding", "level", "monthly", "annual", "y", "q", "uom", "michigan",
         "university", "national", "nbs", "mom", "yoy", "qoq", "including", "fed", "ecb", "boj", "boe", "rba", "rbnz", "snb", "boc", "pboc"}
TERS = {"unemp", "claims", "contclaims", "claimant"}           # yüksek gelmesi para birimi için KÖTÜ
ENFLASYON = {"cpi", "ppi", "pce", "earnings", "infexp"}
ISTIHDAM = {"nfp", "unemp", "claims", "contclaims", "claimant", "empchange"}


def ad_coz(ad):
    """-> (anahtar sözcük kümesi, dönem 'mom'|'yoy'|'qoq'|'', core bool, bölge (EUR ulusal) '')."""
    s = " " + str(ad).lower() + " "
    bolge = ""
    for k, v in FF_BOLGE:
        if s.strip().startswith(k):
            bolge = v
    donem = ""
    if re.search(r"\bm/m\b|\bmom\b|month[- ]over[- ]month|\(mom\)", s):
        donem = "mom"
    elif re.search(r"\by/y\b|\byoy\b|year[- ]over[- ]year|\(yoy\)|3mo/yr|\(3m\)|3m/yr", s):
        donem = "yoy"
    elif re.search(r"\bq/q\b|\bqoq\b|quarter[- ]over[- ]quarter|\(qoq\)", s):
        donem = "qoq"
    for d, y in ESANLAM:
        s = re.sub(d, y, s)
    s = re.sub(r"\b(m/m|y/y|q/q|mom|yoy|qoq)\b|[()'’,:;\[\]]", " ", s)
    for k, _ in FF_BOLGE:
        s = s.replace(k, " ")
    toks = {t for t in re.split(r"[\s/]+", s) if t and t not in DURAK and not re.match(r"^\d", t)}
    core = "core" in toks
    toks.discard("core")
    return toks, donem, core, bolge


def _bolge(e):
    if e["para"] != "EUR":
        return ""
    if e["kaynak"] == "ff":
        return ad_coz(e["ad"])[3]
    return EUR_BOLGE.get(e.get("ulke", ""), "")


def benzerlik(a, b):
    """0..1; para / zaman / dönem / core / bölge uyuşmazsa 0."""
    if a["para"] != b["para"] or not a["para"]:
        return 0.0
    dt = abs(a["t"] - b["t"])
    if a.get("gun_boyu") or b.get("gun_boyu"):
        if dt > 86400:
            return 0.0
    elif dt > 20 * 60:
        if not (dt <= 90 * 60 and "rate" in ad_coz(a["ad"])[0] and "rate" in ad_coz(b["ad"])[0]):   # MB kararı saati 'belirsiz' olabilir
            return 0.0
    if _bolge(a) != _bolge(b):
        return 0.0
    if a.get("konusma") and b.get("konusma"):
        return 0.7 if dt <= 30 * 60 else 0.0
    ta, da, ca, _ = ad_coz(a["ad"])
    tb, db, cb, _ = ad_coz(b["ad"])
    if ca != cb or (da and db and da != db):
        return 0.0
    if not ta or not tb:
        return 0.0
    ort = len(ta & tb)
    if not ort:
        return 0.0
    s = ort / min(len(ta), len(tb))
    s = 0.5 * s + 0.5 * (ort / len(ta | tb))
    if da != db:          # biri dönem belirtmemiş
        s -= 0.1
    if dt > 5 * 60 and not (a.get("gun_boyu") or b.get("gun_boyu")):
        s -= 0.05
    return max(0.0, s)


ESIK = 0.55


def eslestir(kaynak_olay):
    """Kaynak listelerini aynı olay kümelerinde birleştirir. Küme: {'uyeler': {kaynak: olay}, ...}. Her kaynaktan en fazla 1 olay.
    Küme açabilen: etkisi >=2 olan FF / FXStreet / FXEmpire / Myfxbook olayları. Nasdaq (etki bilgisi yok) yalnız eklenir."""
    kumeler = []
    for k in SIRA:
        evs = [e for e in (kaynak_olay.get(k) or []) if e.get("para")]
        if not evs:
            continue
        adaylar = []
        for i, e in enumerate(evs):
            for j, c in enumerate(kumeler):
                if k in c["uyeler"]:
                    continue
                s = max(benzerlik(u, e) for u in c["uyeler"].values())
                if s >= ESIK:
                    ft = sayi(e["tahmin"]); fk = [sayi(u["tahmin"]) for u in c["uyeler"].values() if sayi(u["tahmin"]) is not None]
                    if ft is not None and fk:                 # eşitlikte beklentisi yakın olan önce
                        s += 0.01 / (1 + abs(ft - statistics.median(fk)))
                    adaylar.append((s, i, j))
        adaylar.sort(reverse=True)
        kullanilan_e, kullanilan_c = set(), set()
        for s, i, j in adaylar:
            if i in kullanilan_e or j in kullanilan_c:
                continue
            kumeler[j]["uyeler"][k] = evs[i]
            kullanilan_e.add(i)
            kullanilan_c.add(j)
        if k == "nasdaq":
            continue
        for i, e in enumerate(evs):
            if i not in kullanilan_e and (e.get("etki") or 0) >= 2:
                kumeler.append({"uyeler": {k: e}})
    out = []
    for c in kumeler:
        u = c["uyeler"]
        ana = u.get("ff") or u.get("fxstreet") or u.get("fxempire") or u.get("myfxbook")
        yildiz = (u["ff"].get("etki") if "ff" in u else max((x.get("etki") or 0) for x in u.values())) or 0
        if yildiz < 2:
            continue
        if "ff" not in u and not any(x.get("tahmin") or x.get("onceki") or x.get("konusma") for x in u.values()):
            continue          # zirve / toplantı gibi sayısal olmayan etkinlikler (gürültü; FF listeliyorsa kalır)
        out.append(olay_ozeti(ana, u, int(min(3, yildiz))))
    out.sort(key=lambda o: (o["t"], -o["yildiz"], o["para"]))
    return out


def tolerans(med):
    """Kaynak uyumu eşiği (lehine/aleyhine eşiği bunun yarısı): en az 0,05, değerin %1'i."""
    return max(0.05, 0.01 * abs(med or 0))


def olay_ozeti(ana, uyeler, yildiz):
    toks, donem, core, _ = ad_coz(ana["ad"])
    tahminler = {k: e["tahmin"] for k, e in uyeler.items() if e.get("tahmin") and sayi(e["tahmin"]) is not None}
    sayilar = [sayi(v) for v in tahminler.values()]
    med = statistics.median(sayilar) if sayilar else None
    uyum = None
    if len(sayilar) >= 2:
        uyum = (max(sayilar) - min(sayilar)) <= tolerans(med)
    gerek = GEREKEN.get(yildiz, 2)
    onceki = next((uyeler[k]["onceki"] for k in SIRA if k in uyeler and uyeler[k].get("onceki")), "")
    gercek = next((uyeler[k]["gercek"] for k in ("fxstreet", "fxempire", "myfxbook", "nasdaq", "ff") if k in uyeler and uyeler[k].get("gercek")), "")
    konusma = any(e.get("konusma") for e in uyeler.values())
    kategori = "konusma" if konusma else "faiz" if "rate" in toks else "enflasyon" if toks & ENFLASYON else "istihdam" if toks & ISTIHDAM else "buyume"
    ad = ana["ad"]
    bl = _bolge(ana)
    if bl and ana["kaynak"] != "ff":               # FF adı zaten 'German ...' der; diğerlerinde ülke eklenir
        ad += {"de": " (Almanya)", "fr": " (Fransa)", "it": " (İtalya)", "es": " (İspanya)"}[bl]
    return {"id": f"{ana['para']}|{int(ana['t'])}|{ana['ad']}", "t": ana["t"], "para": ana["para"], "ad": ad, "yildiz": yildiz,
            "gun_boyu": bool(ana.get("gun_boyu")), "kaynaklar": sorted(uyeler, key=SIRA.index), "tahminler": tahminler,
            "beklenti": med, "beklenti_metin": _yakin_metin(tahminler, med), "uyum": uyum, "gerek": gerek, "teyitli": len(sayilar) >= gerek,
            "onceki": onceki, "gercek": gercek, "ters": bool(toks & TERS), "kategori": kategori,
            "enstrumanlar": list(DOGRUDAN.get(ana["para"], ()))}


def _yakin_metin(tahminler, med):
    if med is None:
        return ""
    return min(tahminler.values(), key=lambda v: abs(sayi(v) - med))


# ------------------------------------------------------------------ yön kuralları (şeffaf; değiştirmek için yalnız burası)
YON_KURALLARI = """Para birimi GÜÇLENİRSE (veri para birimi lehine):
  USD güçlü: Ons düşüş (dolar + reel getiri baskısı), EURUSD düşüş, USDJPY yükseliş;
             US100: enflasyon / faiz / istihdam verisinde ve MB konuşmalarında düşüş (getiri artışı), büyüme verisinde nötr.
  EUR güçlü: EURUSD yükseliş.   JPY güçlü: USDJPY düşüş.
Para birimi ZAYIFLARSA: hepsi tersine.
'Lehine' = normal verilerde gerçek > beklenti; işsizlik oranı / işsizlik başvuruları gibi TERS verilerde gerçek < beklenti.
Faiz kararında yüksek = şahin = lehine. Konuşmalarda: şahin ton lehine, güvercin ton aleyhine.
Beklentiye uygun: nötr (fiyatlanmış; mevcut para akışı yönü sürer).
Önceki ile aynı (sabit): beklenti önceki değerden farklıysa, sabit kalmak beklentiye göre iyi/kötü sayılır; aynıysa 'uygun'."""


def yon(para, sym, guc, kategori):
    """guc: +1 para birimi güçlenir / -1 zayıflar / 0 -> enstrüman yönü +1 / -1 / 0."""
    if not guc:
        return 0
    if para == "USD":
        if sym == "XAUUSD" or sym == "EURUSD":
            return -guc
        if sym == "USDJPY":
            return guc
        if sym == "US100":
            return -guc if kategori in ("enflasyon", "faiz", "istihdam", "konusma") else 0
    if para == "EUR" and sym == "EURUSD":
        return guc
    if para == "JPY" and sym == "USDJPY":
        return -guc
    return 0


def lehine(o, gercek_say, beklenti):
    """Gerçek / beklenti karşılaştırması -> +1 lehine, -1 aleyhine, 0 uygun (tolerans içinde)."""
    if gercek_say is None or beklenti is None:
        return None
    fark = gercek_say - beklenti
    if abs(fark) <= tolerans(beklenti) / 2:
        return 0
    g = 1 if fark > 0 else -1
    return -g if o["ters"] else g


def senaryolar(o):
    """-> [(ad, aciklama, guc)]"""
    if o["kategori"] == "konusma":
        return [("Şahin (sıkı) ton", f"{o['para']} lehine", 1), ("Güvercin (gevşek) ton", f"{o['para']} aleyhine", -1)]
    if o["beklenti"] is None:
        return []
    ust, alt = ("Beklentiden düşük", "Beklentiden yüksek") if o["ters"] else ("Beklentiden yüksek", "Beklentiden düşük")
    S = [("Beklentiye uygun", tr(o["beklenti_metin"]), 0), (ust, f"{o['para']} lehine", 1), (alt, f"{o['para']} aleyhine", -1)]
    on = sayi(o["onceki"])
    if on is not None:
        S.append(("Önceki ile aynı (sabit " + tr(o["onceki"]) + ")", "", lehine(o, on, o["beklenti"])))
    return S


def beklenti_yonu(o):
    """Beklenti önceki değere göre para birimi lehine mi? +1/-1/0/None."""
    return lehine(o, o["beklenti"], sayi(o["onceki"])) if o["beklenti"] is not None else None


OK = {1: "yükseliş ⬆️", -1: "düşüş ⬇️", 0: "nötr ➖"}
ISLEM = {1: "Long", -1: "Short", 0: "İşlem yok"}


# ------------------------------------------------------------------ kontrol ajanları (mevcut akış ajanlarının state dosyaları)
AKIS_AJANI = {"XAUUSD": "akis_emtia", "EURUSD": "akis_fx", "USDJPY": "akis_fx", "US100": "akis_endeks"}
TAZE_SN = 2 * 3600


def ajan_durumu(state_dir=None):
    d = state_dir or STATE
    oku = lambda n: _load(os.path.join(d, n), {})
    st = {n: oku(n + ".json") for n in ("akis_fx", "akis_emtia", "akis_endeks", "akis_baglam", "faiz")}

    def taze(v):
        ep = v.get("epoch")
        if not ep and v.get("ts"):
            try:
                ep = datetime.fromisoformat(v["ts"]).timestamp()
            except Exception:
                ep = 0
        return bool(ep) and _sim() - ep < TAZE_SN
    return {n: (v if v and taze(v) else {}) for n, v in st.items()}


def ajan_oylari(sym, beklenen, durum):
    """beklenen: enstrüman için beklenti yönü (+1/-1). -> [(ajan, oy, not)] oy: 1 teyit, -1 çelişki, 0 nötr, None veri yok."""
    oy = []
    b = AKIS_AJANI[sym]
    sk = ((durum.get(b) or {}).get("skor") or {}).get(sym)
    if sk is None:
        oy.append(("Akış ajanı", None, "veri yok"))
    else:
        s = int(sk.get("skor", 0))
        oy.append(("Akış ajanı", 0 if s == 0 else (1 if (s > 0) == (beklenen > 0) else -1), f"{b} skor {s:+d}"))
    eg = ((durum.get("akis_baglam") or {}).get("egilim") or {}).get(sym)
    if eg is None:
        oy.append(("Bağlam ajanı", None, "veri yok"))
    else:
        y = int(eg.get("yon", 0))
        oy.append(("Bağlam ajanı", 0 if y == 0 else (1 if (y > 0) == (beklenen > 0) else -1), f"eğilim {y:+d}"))
    fz = durum.get("faiz") or {}
    bp = fz.get("us10y_24s_bp")
    if bp is None:
        bp = ((durum.get("akis_fx") or {}).get("ek") or {}).get("us10y_4s_bp")
    if bp is None:
        oy.append(("Faiz ajanı", None, "veri yok"))
    else:
        usd = 1 if bp >= 2 else -1 if bp <= -2 else 0          # ABD 10Y yükseliyorsa USD lehine
        y = yon("USD", sym, usd, "faiz")
        oy.append(("Faiz ajanı", 0 if y == 0 else (1 if (y > 0) == (beklenen > 0) else -1), f"ABD 10Y {bp:+.1f} bp".replace(".", ",")))
    rejim = ((durum.get("akis_endeks") or {}).get("ek") or {}).get("rejim")
    if not rejim:
        oy.append(("Rejim ajanı", None, "veri yok"))
    else:
        r = 1 if "ON" in rejim else -1 if "OFF" in rejim else 0
        y = {"US100": r, "USDJPY": r, "XAUUSD": -r if r < 0 else 0, "EURUSD": 0}[sym]
        oy.append(("Rejim ajanı", 0 if y == 0 else (1 if (y > 0) == (beklenen > 0) else -1), rejim))
    return oy


def ajan_karari(oylar):
    t = sum(1 for _, o, _ in oylar if o == 1)
    c = sum(1 for _, o, _ in oylar if o == -1)
    yok = sum(1 for _, o, _ in oylar if o is None)
    if yok == len(oylar):
        return "ajan verisi yok", t, c
    return ("destekli" if t > c else "çelişkili" if c > t else "karışık"), t, c


# ------------------------------------------------------------------ analiz (tüm parçalar bir arada)
def analiz(olaylar, durum=None):
    """Her 🎯 olaya senaryo, beklenti yönü ve ajan oylarını ekler. -> olaylar (yerinde günceller)."""
    durum = durum if durum is not None else ajan_durumu()
    for o in olaylar:
        if not o["enstrumanlar"]:
            continue
        S = senaryolar(o)
        o["senaryolar"] = [{"ad": a, "not": n, "guc": g, "yon": {s: (yon(o["para"], s, g, o["kategori"]) if g is not None else None)
                                                                 for s in o["enstrumanlar"]}} for a, n, g in S]
        by = beklenti_yonu(o)
        o["beklenti_yonu"] = by
        o["ajan"] = {}
        for s in o["enstrumanlar"]:
            bekl = yon(o["para"], s, by, o["kategori"]) if by else 0
            if not bekl:
                o["ajan"][s] = {"beklenen": 0, "karar": "beklenti nötr (oylama yok)", "oylar": []}
                continue
            oy = ajan_oylari(s, bekl, durum)
            k, t, c = ajan_karari(oy)
            o["ajan"][s] = {"beklenen": bekl, "karar": k, "teyit": t, "celiski": c, "oylar": [list(x) for x in oy]}
        if o.get("gercek") and o["kategori"] != "konusma":
            g = lehine(o, sayi(o["gercek"]), o["beklenti"])
            o["gerceklesen"] = {"guc": g, "yon": {s: yon(o["para"], s, g, o["kategori"]) if g is not None else None for s in o["enstrumanlar"]}}
    return olaylar


def karar_yaz(olaylar, dry=False, state_dir=None):
    """Karar verici ajan (akis_birlestirici) için state/dunya_takvim_karar.json."""
    simdi = _sim()
    oz = {}
    for o in olaylar:
        if o["yildiz"] < 3 or not o["enstrumanlar"] or o["t"] < simdi - 3600 or o["t"] > simdi + 36 * 3600:
            continue
        for s in o["enstrumanlar"]:
            if s in oz:
                continue
            a = (o.get("ajan") or {}).get(s, {})
            sen = {x["ad"]: x["yon"].get(s) for x in o.get("senaryolar", [])}
            oz[s] = {"olay": f"{o['para']} {o['ad']}", "saat_tsi": datetime.fromtimestamp(o["t"], TSI).strftime("%d.%m %H:%M"), "t": o["t"],
                     "beklenti": o["beklenti_metin"], "teyit": o["teyitli"], "kaynak_sayisi": len(o["tahminler"]),
                     "beklenti_yonu": a.get("beklenen", 0), "ajan_karari": a.get("karar", ""), "senaryo": sen,
                     "gerceklesen": (o.get("gerceklesen") or {}).get("yon", {}).get(s)}
    obj = {"ts": datetime.fromtimestamp(simdi, TSI).isoformat(timespec="seconds"), "epoch": int(simdi), "bot": "dunya_takvim",
           "sembol_ozet": oz, "olay_sayisi": len(olaylar),
           "olaylar": [{k: v for k, v in o.items() if k in ("id", "t", "para", "ad", "yildiz", "beklenti_metin", "teyitli", "enstrumanlar",
                                                            "beklenti_yonu", "ajan", "senaryolar", "gerceklesen", "gercek")}
                       for o in olaylar if o["enstrumanlar"]]}
    if not dry:
        _save(os.path.join(state_dir or STATE, "dunya_takvim_karar.json"), obj)
    return obj


# ------------------------------------------------------------------ metin
def _teyit_metni(o):
    n = len(o["tahminler"])
    if o["kategori"] == "konusma":
        return "konuşma"
    if n == 0:
        return "beklenti yayınlanmadı"
    if n < o["gerek"]:
        return f"⚠️ teyit yetersiz ({n} kaynak)"
    return f"✅ {n} kaynak" + ("" if o["uyum"] is None else (", uyumlu" if o["uyum"] else ", ⚠️ farklı"))


def olay_satiri(o, ayrinti=True, gun=False):
    """Tek olay. ayrinti=True: 3★ ve 🎯 olaylarda kaynak kaynak beklentiler ikinci satırda."""
    yz = "⭐⭐⭐" if o["yildiz"] == 3 else "⭐⭐"
    zam = (GUNLER[datetime.fromtimestamp(o["t"], TSI).weekday()][:3] + " ") if gun else ""
    zam += "gün boyu" if o["gun_boyu"] else hm(o["t"])
    hedef = (" 🎯 " + ", ".join(ENS_AD[s] for s in o["enstrumanlar"])) if o["enstrumanlar"] else ""
    bas = f"{yz} {zam} {o['para']} {o['ad']}{hedef}"
    if o["kategori"] == "konusma":
        return [bas + " | konuşma (yön tona bağlı)"]
    bk = (tr(o["beklenti_metin"]) + " " + _teyit_metni(o)) if o["tahminler"] else "yayınlanmadı"
    on = f" | Önc: {tr(o['onceki'])}" if o["onceki"] else ""
    ac = f" | Açıklanan: {tr(o['gercek'])}" if o.get("gercek") else ""
    L = [f"{bas} | Bkl: {bk}{on}{ac}"]
    if ayrinti and len(o["tahminler"]) >= 1 and (o["yildiz"] == 3 or o["enstrumanlar"]):
        L.append("   Kaynaklar: " + " | ".join(f"{KISA[k]} {tr(v)}" for k, v in o["tahminler"].items()))
    return L


def _yon_listesi(sc):
    return " | ".join(f"{ENS_AD[s]} {OK[v].split()[1]} {ISLEM[v]}" if v else f"{ENS_AD[s]} ➖ nötr" for s, v in sc["yon"].items())


def senaryo_satirlari(o):
    if not o.get("senaryolar"):
        return []
    L = []
    by = o.get("beklenti_yonu")
    if by is not None and o["kategori"] != "konusma":
        L.append(f"   Beklenti yönü: önceki {tr(o['onceki'])} → {tr(o['beklenti_metin'])} ("
                 + {1: f"{o['para']} lehine", -1: f"{o['para']} aleyhine", 0: "değişim yok"}[by] + ")")
    adlar = {}
    for sc in o["senaryolar"]:
        g = sc["guc"]
        if g is None:
            continue
        kisa = sc["ad"].replace("Beklentiden ", "").replace("Beklentiye uygun", "Uygun").capitalize()
        if sc["ad"].startswith("Önceki ile aynı"):
            ref = adlar.get(g)
            L.append(f"   • Sabit kalırsa (önceki {tr(o['onceki'])}): " + (f"= '{ref}' senaryosu" if ref else _yon_listesi(sc)))
            continue
        adlar[g] = kisa
        if g == 0:
            L.append(f"   • {kisa} ({sc['not']}): nötr → İşlem yok (mevcut para akışı yönü sürer)")
        else:
            L.append(f"   • {kisa} ({sc['not']}): {_yon_listesi(sc)}")
    aj = o.get("ajan") or {}
    parca = [f"{ENS_AD[s]} {OK[a['beklenen']].split()[1]} {a['karar']} ({a['teyit']}✅/{a['celiski']}❌)"
             for s, a in aj.items() if a.get("oylar") and a["karar"] != "ajan verisi yok"]
    if parca:
        L.append("   🤖 Ajan kontrolü: " + " | ".join(parca))
    elif any(a.get("oylar") for a in aj.values()):
        L.append("   🤖 Ajan kontrolü: akış ajanlarının güncel verisi yok")
    return L


def kaynak_satiri(durum):
    return "Kaynaklar: " + ", ".join(f"{KAYNAK_AD[k]} {'✅' if not str(v).startswith('HATA') else '❌'}" for k, v in durum.items())


ALT_NOT = ("3★ veride mevcut işlem kuralı aynen geçerli (veriden 15 dk önce / 30 dk sonra yeni sinyal yok).\n"
           "Bilgi amaçlıdır, yatırım tavsiyesi değildir.")


def gunluk_metin(olaylar, durum, simdi=None, baslik="DÜNYA EKONOMİK TAKVİM"):
    simdi = simdi or _sim()
    g = datetime.fromtimestamp(simdi, TSI)
    u3 = sum(1 for o in olaylar if o["yildiz"] == 3)
    L = [f"🌍 {baslik} — {GUNLER[g.weekday()]} {g:%d.%m.%Y} (TSİ)",
         f"3★: {u3} | 2★: {len(olaylar) - u3} | 🎯 Ons / EURUSD / USDJPY / US100'ü doğrudan etkiler",
         kaynak_satiri(durum) + " | teyit: 3★ ≥3, 2★ ≥2 kaynak", ""]
    if not olaylar:
        L.append("Bugün 3★ / 2★ veri yok (ya da kaynaklardan alınamadı).")
    onem = [o for o in olaylar if o["yildiz"] == 3 or o["enstrumanlar"]]
    diger = [o for o in olaylar if not (o["yildiz"] == 3 or o["enstrumanlar"])]
    for o in onem:
        L += olay_satiri(o)
        if o["enstrumanlar"]:
            L += senaryo_satirlari(o)
        L.append("")
    if diger:
        L.append("Diğer 2★:")
        for o in diger:
            L += olay_satiri(o, ayrinti=False)
        L.append("")
    L.append(ALT_NOT)
    return "\n".join(L)


def haftalik_metin(olaylar, durum, simdi=None):
    simdi = simdi or _sim()
    g = datetime.fromtimestamp(simdi, TSI)
    L = [f"🗓 HAFTALIK DÜNYA TAKVİMİ — {g:%d.%m.%Y} haftası (TSİ)", kaynak_satiri(durum),
         "Tüm 3★ ve 🎯 2★ veriler. Senaryolar her sabahki günlük gönderide.", ""]
    gun = None
    onem = [o for o in olaylar if o["yildiz"] == 3 or o["enstrumanlar"]]
    for o in onem:
        d = datetime.fromtimestamp(o["t"], TSI).date()
        if d != gun:
            gun = d
            L.append(f"— {GUNLER[d.weekday()]} {d:%d.%m} —")
        L += olay_satiri(o, ayrinti=False)
    diger = [o for o in olaylar if o not in onem]
    if diger:
        say = {}
        for o in diger:
            say[o["para"]] = say.get(o["para"], 0) + 1
        L += ["", f"Diğer 2★: {len(diger)} veri (" + ", ".join(f"{k} {v}" for k, v in sorted(say.items(), key=lambda x: -x[1])) + ") — günlük gönderide."]
    if not olaylar:
        L.append("Bu hafta 3★ / 2★ veri bulunamadı (ya da kaynaklardan alınamadı).")
    L += ["", "Bilgi amaçlıdır, yatırım tavsiyesi değildir."]
    return "\n".join(L)


def sonuc_metin(o, tepki=None):
    L = [f"📌 VERİ AÇIKLANDI — {hm(o['t'])} {o['para']} {o['ad']} {'⭐⭐⭐' if o['yildiz'] == 3 else '⭐⭐'}",
         f"Açıklanan: {tr(o['gercek'])} | Beklenti: {tr(o['beklenti_metin']) or 'yok'} ({_teyit_metni(o)})"
         + (f" | Önceki: {tr(o['onceki'])}" if o["onceki"] else "")]
    gs = o.get("gerceklesen") or {}
    g = gs.get("guc")
    if g is None:
        L.append("Sonuç okunamadı (beklenti ya da açıklanan sayı yok).")
    else:
        L.append("Gerçekleşen senaryo: " + {1: f"beklentiden iyi ({o['para']} lehine)", -1: f"beklentiden kötü ({o['para']} aleyhine)",
                                            0: "beklentiye uygun (nötr)"}[g])
        for s, v in gs["yon"].items():
            t = (tepki or {}).get(s)
            tm = ""
            if t is not None:
                ok = (v > 0 and t > 0.03) or (v < 0 and t < -0.03) or (v == 0)
                tm = f" | ilk tepki {'+' if t >= 0 else '−'}%{abs(t):.2f}".replace(".", ",") + (" ✅ uyumlu" if ok else " ⚠️ ters")
            L.append(f"   {ENS_AD[s]}: {OK[v]} → {ISLEM[v]}{tm}")
    L += ["Mevcut kural: veriden 30 dk sonra işlem sinyalleri yeniden açılır.", "Bilgi amaçlıdır, yatırım tavsiyesi değildir."]
    return "\n".join(L)


def parcala(metin, limit=TG_LIMIT):
    """Telegram 4096 sınırı: satır satır doldur, mümkünse boş satırdan böl; her parçaya (i/n)."""
    if len(metin) <= limit:
        return [metin]
    out, cur, lim = [], "", limit - 12
    for satir in metin.split("\n"):
        ek = satir if not cur else cur + "\n" + satir
        if len(ek) <= lim:
            cur = ek
            continue
        k = cur.rfind("\n\n")
        if k > lim * 0.6:
            out.append(cur[:k])
            cur = cur[k + 2:] + "\n" + satir
        else:
            out.append(cur)
            cur = satir
        while len(cur) > lim:
            out.append(cur[:lim])
            cur = cur[lim:]
    if cur.strip():
        out.append(cur)
    n = len(out)
    return [f"{p}\n({i}/{n})" for i, p in enumerate(out, 1)]


# ------------------------------------------------------------------ piyasa tepkisi (ücretsiz Yahoo, 5 dk)
YAHOO = {"XAUUSD": "GC=F", "EURUSD": "EURUSD=X", "USDJPY": "JPY=X", "US100": "NQ=F"}


def tepki(o, semboller):
    out = {}
    for s in semboller:
        try:
            j = json.loads(_http(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(YAHOO[s])}?interval=5m&range=1d"))
            r = j["chart"]["result"][0]
            ts, cl = r["timestamp"], r["indicators"]["quote"][0]["close"]
            once = [c for t, c in zip(ts, cl) if c is not None and t <= o["t"]]
            sonra = [c for t, c in zip(ts, cl) if c is not None and t > o["t"]]
            if once and sonra:
                out[s] = (sonra[-1] / once[-1] - 1) * 100
        except Exception:
            continue
    return out


# ------------------------------------------------------------------ Telegram (yalnız TELEGRAM_BOT_TOKEN ortamdan; ekrana yazılmaz)
def _token():
    t = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not t and os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                t = str(winreg.QueryValueEx(k, "TELEGRAM_BOT_TOKEN")[0]).strip()
        except Exception:
            t = ""
    return t


def api(method, dosya=None, **p):
    tok = _token()
    if not tok:
        return {"ok": False, "description": "TELEGRAM_BOT_TOKEN yok"}
    url = f"https://api.telegram.org/bot{tok}/{method}"
    try:
        if dosya:
            sinir = uuid.uuid4().hex
            govde = b""
            for k, v in p.items():
                if v is None:
                    continue
                govde += f"--{sinir}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
            ad, veri, alan = dosya
            govde += (f"--{sinir}\r\nContent-Disposition: form-data; name=\"{alan}\"; filename=\"{ad}\"\r\n"
                      f"Content-Type: application/pdf\r\n\r\n").encode("utf-8") + veri + f"\r\n--{sinir}--\r\n".encode()
            req = urllib.request.Request(url, data=govde, headers={"Content-Type": f"multipart/form-data; boundary={sinir}"})
        else:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({k: v for k, v in p.items() if v is not None}).encode())
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"ok": False, "description": f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "description": type(e).__name__}


def _konular_dosyasi():
    return os.path.join(STATE, "konular.json")


def grup_id():
    for k in ("FOREXBOT_KANAL_ID", "TELEGRAM_CHAT_ID"):
        v = (os.environ.get(k) or "").strip()
        if v.lstrip("-").isdigit():
            return int(v)
    try:
        import telegram_konular as TK
        c = TK.ayar().get("chat")
        if c:
            return int(c)
    except Exception:
        pass
    v = _load(_konular_dosyasi(), {}).get("chat")
    return int(v) if v else -1004294339593


def konu_kur(api_fn=None, dry=False):
    """Konu kimliği: ortam KONU_DUNYA_TAKVIM_ID -> state/konular.json -> yoksa createForumTopic + closeForumTopic (yalnız yöneticiler)."""
    api_fn = api_fn or api
    v = (os.environ.get(KONU_ENV) or "").strip()
    if v.isdigit():
        return int(v)
    d = _load(_konular_dosyasi(), {})
    tid = (d.get("konular") or {}).get(KONU_ANAHTAR)
    if tid:
        return int(tid)
    if dry:
        return None
    chat = grup_id()
    r = api_fn("createForumTopic", chat_id=chat, name=KONU_ADI, icon_color=KONU_RENK)
    if not r.get("ok"):
        print("Konu açılamadı:", r.get("description"))
        return None
    tid = int(r["result"]["message_thread_id"])
    d = _load(_konular_dosyasi(), {})          # yeniden oku (başka betik yazmış olabilir), yalnız kendi anahtarını ekle
    d.setdefault("konular", {})[KONU_ANAHTAR] = tid
    d.setdefault("chat", chat)
    _save(_konular_dosyasi(), d)
    c = api_fn("closeForumTopic", chat_id=chat, message_thread_id=tid)
    if not (c.get("ok") or "TOPIC_NOT_MODIFIED" in str(c.get("description"))):
        print("Konu kapatılamadı (üyeler yazabilir):", c.get("description"))
    m = api_fn("sendMessage", chat_id=chat, message_thread_id=tid, disable_web_page_preview="true",
               text="🌍 Bu konu yalnızca dünya ekonomik takvimi içindir: tüm dünyadaki 3★ / 2★ veriler, en az 2-3 kaynak teyitli beklentiler, "
                    "Ons / EURUSD / USDJPY / US100 senaryoları ve 3★ günlerinde Long / Short likidite bölgeleri (PDF). Haber akışı buraya gelmez. "
                    "Bilgi amaçlıdır, yatırım tavsiyesi değildir.")
    if m.get("ok"):
        api_fn("pinChatMessage", chat_id=chat, message_id=m["result"]["message_id"], disable_notification="true")
    print(f"Konu açıldı: {KONU_ADI} (kimlik {tid})")
    return tid


DURUM = lambda: os.path.join(STATE, "dunya_takvim_durum.json")
KORUMA = lambda: (os.environ.get("DUNYA_TAKVIM_KORUMA") or "1").strip() != "0"


class Gonderici:
    """dry=True: hiçbir şey göndermez, metin/PDF'yi toplar (ve --cikti klasörüne yazar)."""

    def __init__(self, dry=False, cikti=None, api_fn=None):
        self.dry, self.cikti, self.api = dry, cikti, api_fn or api
        self.giden = []
        self.tid = None if dry else konu_kur(self.api)
        self.chat = grup_id()

    def metin(self, tur, metin):
        ids = []
        for p in parcala(metin):
            self.giden.append((tur, "metin", p))
            if self.dry or not self.tid:
                continue
            r = self.api("sendMessage", chat_id=self.chat, message_thread_id=self.tid, text=p, disable_web_page_preview="true",
                         protect_content="true" if KORUMA() else None)
            if r.get("ok"):
                ids.append(r["result"]["message_id"])
            else:
                print("Gönderilemedi:", r.get("description"))
        self._kaydet(tur, ids)
        return ids

    def pdf(self, tur, ad, veri, aciklama):
        self.giden.append((tur, "pdf", ad))
        if self.cikti:
            os.makedirs(self.cikti, exist_ok=True)
            with open(os.path.join(self.cikti, ad), "wb") as f:
                f.write(veri)
        if self.dry or not self.tid:
            return []
        r = self.api("sendDocument", dosya=(ad, veri, "document"), chat_id=self.chat, message_thread_id=self.tid, caption=aciklama[:1000],
                     protect_content="true" if KORUMA() else None)
        if not r.get("ok"):
            print("PDF gönderilemedi:", r.get("description"))
            return []
        self._kaydet(tur, [r["result"]["message_id"]])
        return [r["result"]["message_id"]]

    def _kaydet(self, tur, ids):
        if self.dry or not ids:
            return
        d = _load(DURUM(), {})
        d.setdefault("mesajlar", []).extend({"id": i, "ts": _sim(), "tur": tur} for i in ids)
        d["mesajlar"] = d["mesajlar"][-300:]
        _save(DURUM(), d)

    def eskileri_sil(self, en_az_sa=12):
        """Sayfa temiz kalsın: günlük/güncelleme/sonuç/PDF mesajlarından en_az_sa..47 sa arasındakileri siler (haftalık kalır)."""
        if self.dry or not self.tid:
            return 0
        d = _load(DURUM(), {})
        kalan, n = [], 0
        for m in d.get("mesajlar", []):
            yas = (_sim() - m["ts"]) / 3600
            if m["tur"] != "haftalik" and en_az_sa <= yas < 47:
                r = self.api("deleteMessage", chat_id=self.chat, message_id=m["id"])
                n += 1 if r.get("ok") else 0
                continue
            if yas < 7 * 24:
                kalan.append(m)
        d["mesajlar"] = kalan
        _save(DURUM(), d)
        return n


# ------------------------------------------------------------------ akış
def pencere(simdi, tur):
    g = datetime.fromtimestamp(simdi, TSI)
    gb = g.replace(hour=0, minute=0, second=0, microsecond=0)
    if tur == "haftalik":
        bas = gb - timedelta(days=g.weekday())
        return bas.timestamp(), (bas + timedelta(days=7)).timestamp()
    return gb.timestamp(), (gb + timedelta(days=1)).timestamp()


def topla(simdi=None, sicak=False, getir=None, onbellek=True, durum_ajan=None):
    """Bu haftanın (bugün - 1 gün .. +7 gün) olayları: (olaylar, kaynak durumu)."""
    simdi = simdi or _sim()
    bas, son = pencere(simdi, "gunluk")[0] - 86400, simdi + 7 * 86400
    if datetime.fromtimestamp(simdi, TSI).weekday() < 5:          # hafta içi: haftanın başından itibaren (haftalık özet)
        bas = min(bas, pencere(simdi, "haftalik")[0])
    ko, durum = kaynaklari_al(bas, son, sicak=sicak, getir=getir, onbellek=onbellek)
    ol = eslestir(ko)
    return analiz(ol, durum_ajan), durum


def secim(olaylar, bas, son):
    return [o for o in olaylar if bas <= o["t"] < son]


def pdf_uret(olaylar, simdi, baslik_ek=""):
    """3★ olayların etkilediği enstrümanlar için likidite PDF'i -> (ad, bytes) ya da None."""
    uc = [o for o in olaylar if o["yildiz"] == 3]
    if not uc:
        return None
    try:
        import dunya_takvim_pdf as P
    except Exception as e:
        print("PDF modülü yok:", type(e).__name__)
        return None
    return P.uret(uc, simdi, baslik_ek)


def calistir(mod, dry=False, cikti=None, simdi=None, getir=None, api_fn=None, zorla=False):
    simdi = simdi or _sim()
    g = datetime.fromtimestamp(simdi, TSI)
    d = _load(DURUM(), {})
    sicak = False
    olaylar, durum = topla(simdi, getir=getir)
    yakin3 = [o for o in olaylar if o["yildiz"] == 3 and o["enstrumanlar"] and -2 * 3600 < simdi - o["t"] < 2 * 3600]
    if yakin3 and mod == "oto" and getir is None:        # 3★ çevresinde beklenti / gerçekleşen tazeliği
        olaylar, durum = topla(simdi, sicak=True)
        sicak = True
    karar_yaz(olaylar, dry=dry)
    G = Gonderici(dry=dry, cikti=cikti, api_fn=api_fn)
    gun = g.date().isoformat()
    hafta = f"{g.isocalendar()[0]}-W{g.isocalendar()[1]:02d}"
    yapilan = []
    hafta_ici = g.weekday() < 5
    if mod == "haftalik" or (mod == "oto" and hafta_ici and g.weekday() == 0 and (g.hour, g.minute) >= (8, 0) and d.get("haftalik") != hafta):
        b, s = pencere(simdi, "haftalik")
        G.metin("haftalik", haftalik_metin(secim(olaylar, b, s), durum, simdi))
        d["haftalik"] = hafta
        yapilan.append("haftalik")
    if mod == "gunluk" or (mod == "oto" and hafta_ici and (g.hour, g.minute) >= (8, 30) and d.get("gunluk") != gun):
        G.eskileri_sil()
        b, s = pencere(simdi, "gunluk")
        bugun = secim(olaylar, b, s)
        G.metin("gunluk", gunluk_metin(bugun, durum, simdi))
        p = pdf_uret(bugun, simdi)
        if p:
            G.pdf("pdf", p[0], p[1], "📄 3★ veri günü — Long / Short likidite (iğne) bölgeleri")
        d["gunluk"] = gun
        yapilan.append("gunluk")
    if mod == "oto":
        for o in olaylar:
            if o["yildiz"] != 3 or not o["enstrumanlar"]:
                continue
            kalan = (o["t"] - simdi) / 60
            grup = f"{int(o['t'])}"
            if 45 <= kalan <= 75 and grup not in d.get("yenilenen", []):
                ayni = [x for x in olaylar if abs(x["t"] - o["t"]) < 60 and x["enstrumanlar"]]
                G.metin("yenile", gunluk_metin(ayni, durum, simdi, baslik=f"VERİ ÖNCESİ GÜNCELLEME ({int(kalan)} dk kaldı)"))
                p = pdf_uret(ayni, simdi, "veri öncesi güncel")
                if p:
                    G.pdf("pdf", p[0], p[1], "📄 Veri öncesi güncel Long / Short likidite bölgeleri")
                d.setdefault("yenilenen", []).append(grup)
                yapilan.append("yenile")
            if 5 <= -kalan <= 120 and o.get("gercek") and o["id"] not in d.get("sonuclanan", []):
                G.metin("sonuc", sonuc_metin(o, tepki(o, o["enstrumanlar"]) if not dry else None))
                d.setdefault("sonuclanan", []).append(o["id"])
                yapilan.append("sonuc")
        d["yenilenen"] = d.get("yenilenen", [])[-100:]
        d["sonuclanan"] = d.get("sonuclanan", [])[-300:]
    if not dry:
        d["son_calisma"] = g.isoformat(timespec="seconds")
        _save(DURUM(), d)
    return {"yapilan": yapilan, "giden": G.giden, "durum": durum, "olay": len(olaylar), "sicak": sicak}


def kaynak_test():
    simdi = _sim()
    ko, durum = kaynaklari_al(simdi - 86400, simdi + 7 * 86400, onbellek=False)
    for k in SIRA:
        evs = ko.get(k) or []
        print(f"{KAYNAK_AD[k]:13} {durum.get(k)} | beklentili: {sum(1 for e in evs if e['tahmin'])}")
    ol = analiz(eslestir(ko), {})
    for y in (3, 2):
        x = [o for o in ol if o["yildiz"] == y and o["kategori"] != "konusma"]
        tey = sum(1 for o in x if o["teyitli"])
        dag = {}
        for o in x:
            dag[len(o["tahminler"])] = dag.get(len(o["tahminler"]), 0) + 1
        print(f"{y}★: {len(x)} sayısal olay, teyitli {tey}; beklenti kaynak sayısı dağılımı {dict(sorted(dag.items()))}")
    return ol


def main(argv):
    dry = "--dry-run" in argv or os.environ.get("MASA_DRYRUN") == "1"
    cikti = argv[argv.index("--cikti") + 1] if "--cikti" in argv else None
    if "--kaynak-test" in argv:
        kaynak_test()
        return 0
    if "--konu-kur" in argv:
        return 0 if konu_kur(dry=dry) else 1
    mod = "gunluk" if "--gunluk" in argv else "haftalik" if "--haftalik" in argv else "oto"
    r = calistir(mod, dry=dry, cikti=cikti)
    if dry:
        for tur, tip, p in r["giden"]:
            print(f"----- [{tur} / {tip}] -----")
            print(p)
        if cikti:
            os.makedirs(cikti, exist_ok=True)
            with open(os.path.join(cikti, f"dunya_takvim_{mod}.txt"), "w", encoding="utf-8") as f:
                f.write("\n\n".join(f"----- [{t} / {k}] -----\n{p}" for t, k, p in r["giden"]))
    print("yapılan:", r["yapilan"] or "yok", "| olay:", r["olay"], "| kaynaklar:", r["durum"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
