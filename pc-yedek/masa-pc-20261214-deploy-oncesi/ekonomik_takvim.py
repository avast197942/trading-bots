# -*- coding: utf-8 -*-
"""Ekonomik takvim veri günü etiketi - her giden mesaja tek satır (anahtarsız, ücretsiz, elle giriş yok).

Kaynak 1: https://nfs.faireconomy.media/ff_calendar_thisweek.json  (ForexFactory haftalık JSON)
Kaynak 2: aynı sunucunun .xml dosyası (zamanlar UTC)
Kaynak 3: api.fxmacrodata.com/v1/calendar/usd  (yalnızca USD, anahtarsız bölüm; yalnızca saati açıklanmış olaylar)
Önbellek: 3 saat (FF sık çekilirse 429 verir). Çekim başarısızsa 24 saate kadar eski önbellek kullanılır; o da yoksa
"takvim alınamadı" yazılır - olay UYDURULMAZ. Hiçbir şey hata fırlatmaz.

Etiket (İstanbul saati, gönderim anında):
  <=2 sa önce  : ⚠️ Veri saati öncesi (2 saat): <olay> <SS:DD>
  <=4 sa önce  : ⏳ Veri penceresi (4 saat): <olay> <SS:DD>
  gün içinde ileride 3 yıldız : ⭐⭐⭐ 3 yıldız veri günü: <olay> <SS:DD>
  3 yıldızlılar geçti : ✅ Veri açıklandı (<SS:DD>): <olay>
  yalnız 2 yıldız : ⭐⭐ 2 yıldız veri günü
  başka : ✅ Normal işlem günü
Ayarlar (ortam): EKO_PARALAR=USD,EUR  EKO_TAKVIM_ONBELLEK=<dosya yolu>  EKO_TAKVIM_KAPALI=1 (etiketi kapatır)
Komut satırı: python ekonomik_takvim.py [--simdi 2026-12-09T09:00]  -> etiketi yazdırır (Telegram'a bir şey göndermez)."""
import json, os, re, sys, tempfile, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

TSI = timezone(timedelta(hours=3))          # İstanbul (UTC+3 sabit, yaz saati yok)
FF_JSON = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FF_XML = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
FXM_USD = "https://api.fxmacrodata.com/v1/calendar/usd"
TTL = 3 * 3600
ESKI_KABUL = 24 * 3600
DENEME_ARA = 600                      # başarısız çekimden sonra 10 dk tekrar denemez
ISARETLER = ("⚠️ Veri saati öncesi", "⏳ Veri penceresi", "⭐⭐⭐ 3 yıldız", "⭐⭐ 2 yıldız veri günü",
             "✅ Veri açıklandı", "✅ Normal işlem günü", "📅 Takvim alınamadı")
YOK = "📅 Takvim alınamadı (veri günü bilinmiyor)"


def _onbellek_yolu():
    p = os.environ.get("EKO_TAKVIM_ONBELLEK")
    if p:
        return p
    home = os.environ.get("MASA_HOME")
    d = os.path.join(home, "state") if home and os.path.isdir(os.path.join(home, "state")) else tempfile.gettempdir()
    return os.path.join(d, "ekonomik_takvim_onbellek.json")


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 forexbot-takvim/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _ts(s):
    s = str(s).strip().replace("Z", "+00:00")
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def _norm(zaman, baslik, para, etki):
    return {"t": float(zaman), "baslik": str(baslik).strip(), "para": str(para).upper(), "etki": str(etki).capitalize()}


def parse_ff_json(raw):
    """FF JSON -> olay listesi + haftanın [başlangıç, bitiş) kapsamı."""
    d = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    ev, ofs = [], None
    for e in d:
        try:
            ev.append(_norm(_ts(e["date"]), e["title"], e["country"], e["impact"]))
            if ofs is None:
                ofs = datetime.fromisoformat(str(e["date"]).replace("Z", "+00:00")).utcoffset()
        except Exception:
            continue
    return ev, _kapsam(ev, ofs)


def _kapsam(ev, ofs):
    """Feed haftası = pazar 00:00'dan (feed saat dilimi) 7 gün. Bugün bu aralıkta değilse veri bayat sayılır."""
    if not ev:
        return None
    ofs = ofs or timedelta(0)
    ilk = datetime.fromtimestamp(min(e["t"] for e in ev), timezone(ofs))
    pazar = (ilk - timedelta(days=(ilk.weekday() + 1) % 7)).replace(hour=0, minute=0, second=0, microsecond=0)
    return [pazar.timestamp(), (pazar + timedelta(days=7)).timestamp()]


def parse_ff_xml(raw):
    kok = ET.fromstring(raw)
    ev = []
    for x in kok.iter("event"):
        try:
            tarih, saat = x.findtext("date").strip(), (x.findtext("time") or "").strip()
            if not re.match(r"\d{1,2}:\d{2}(am|pm)$", saat, re.I):
                continue                                   # "All Day" / "Tentative" -> saati yok
            dt = datetime.strptime(f"{tarih} {saat.upper()}", "%m-%d-%Y %I:%M%p").replace(tzinfo=timezone.utc)
            ev.append(_norm(dt.timestamp(), x.findtext("title"), x.findtext("country"), x.findtext("impact")))
        except Exception:
            continue
    return ev, _kapsam(ev, timedelta(hours=-5))


def parse_fxm(raw):
    d = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    ev = []
    for e in d.get("data", []):
        ts, tier = e.get("announcement_datetime"), e.get("market_tier")
        if not isinstance(ts, (int, float)) or tier not in (1, 2) or e.get("release_time_status") == "not_announced":
            continue
        ts = ts / 1000 if ts > 1e12 else ts
        ad = str(e.get("release") or e.get("name") or "?").replace("_", " ")
        ev.append(_norm(ts, ad, "USD", "High" if tier == 1 else "Medium"))
    return ev, None


KAYNAKLAR = (("ff_json", FF_JSON, parse_ff_json), ("ff_xml", FF_XML, parse_ff_xml), ("fxmacrodata_usd", FXM_USD, parse_fxm))


def _oku_onbellek(yol):
    try:
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _yaz_onbellek(yol, obj):
    try:
        tmp = yol + ".tmp%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, yol)
    except Exception:
        pass


def _kapsiyor(c, simdi_ts):
    k = c.get("kapsam")
    return True if not k else k[0] <= simdi_ts < k[1]


def olaylar_al(simdi_ts=None, yol=None, kaynaklar=None, getir=None):
    """(olaylar, kaynak_adi) | (None, None). Önbellek taze + bugünü kapsıyorsa ağa çıkmaz."""
    simdi_ts = simdi_ts if simdi_ts is not None else time.time()
    yol = yol or _onbellek_yolu()
    getir = getir or _get
    c = _oku_onbellek(yol) or {}
    yas = time.time() - c.get("cekildi", 0) if c.get("olaylar") else None
    if c.get("olaylar") and yas < TTL and _kapsiyor(c, simdi_ts):
        return c["olaylar"], c.get("kaynak")
    if time.time() - c.get("denendi", 0) >= DENEME_ARA:
        for ad, url, parse in (kaynaklar or KAYNAKLAR):
            try:
                ev, kapsam = parse(getir(url))
                if ev:
                    c = {"cekildi": time.time(), "kaynak": ad, "olaylar": ev, "kapsam": kapsam}
                    _yaz_onbellek(yol, c)
                    return ev, ad
            except Exception:
                continue
        c["denendi"] = time.time()
        _yaz_onbellek(yol, c)
    if c.get("olaylar") and yas is not None and yas < ESKI_KABUL and _kapsiyor(c, simdi_ts):
        return c["olaylar"], c.get("kaynak")
    return None, None


def _hm(ts):
    return datetime.fromtimestamp(ts, TSI).strftime("%H:%M")


def _ad(grup):
    """Aynı saatteki olayları kısa yaz: 'USD FOMC Statement / USD Federal Funds Rate +2'."""
    adlar = []
    for e in grup:
        a = f"{e['para']} {e['baslik']}"[:45]
        if a not in adlar:
            adlar.append(a)
    s = " / ".join(adlar[:2])
    return s + (f" +{len(adlar) - 2}" if len(adlar) > 2 else "")


def etiket_olaylardan(olaylar, simdi_ts, paralar=("USD", "EUR")):
    paralar = {p.strip().upper() for p in paralar}
    ev = [e for e in olaylar if e["para"] in paralar and e["etki"] in ("High", "Medium")]
    gun = datetime.fromtimestamp(simdi_ts, TSI).date()
    bugun = [e for e in ev if datetime.fromtimestamp(e["t"], TSI).date() == gun]
    yuksek_ilerde = sorted([e for e in ev if e["etki"] == "High" and e["t"] > simdi_ts], key=lambda e: e["t"])
    if yuksek_ilerde:
        n = yuksek_ilerde[0]
        grup = [e for e in yuksek_ilerde if e["t"] == n["t"]]
        fark = n["t"] - simdi_ts
        if fark <= 2 * 3600:
            return f"⚠️ Veri saati öncesi (2 saat): {_ad(grup)} {_hm(n['t'])}"
        if fark <= 4 * 3600:
            return f"⏳ Veri penceresi (4 saat): {_ad(grup)} {_hm(n['t'])}"
        if datetime.fromtimestamp(n["t"], TSI).date() == gun:
            return f"⭐⭐⭐ 3 yıldız veri günü: {_ad(grup)} {_hm(n['t'])}"
    gecmis = sorted([e for e in bugun if e["etki"] == "High" and e["t"] <= simdi_ts], key=lambda e: e["t"])
    if gecmis:
        son = gecmis[-1]
        return f"✅ Veri açıklandı ({_hm(son['t'])}): {_ad([e for e in gecmis if e['t'] == son['t']])}"
    if any(e["etki"] == "Medium" for e in bugun):
        return "⭐⭐ 2 yıldız veri günü"
    return "✅ Normal işlem günü"


def etiket(simdi=None, paralar=None, olaylar=None, yol=None):
    """Tek satır etiket. simdi: datetime/epoch (varsayılan şimdi). Asla hata vermez."""
    try:
        if os.environ.get("EKO_TAKVIM_KAPALI") == "1":
            return ""
        if isinstance(simdi, datetime):
            ts = simdi.timestamp() if simdi.tzinfo else simdi.replace(tzinfo=TSI).timestamp()
        else:
            ts = float(simdi) if simdi is not None else time.time()
        p = paralar or [x for x in os.environ.get("EKO_PARALAR", "USD,EUR").split(",") if x.strip()]
        if olaylar is None:
            olaylar, _ = olaylar_al(ts, yol=yol)
        if not olaylar:
            return YOK
        return etiket_olaylardan(olaylar, ts, p)
    except Exception:
        return YOK


USTE_ISARETLER = ("⚠️ Veri saati öncesi", "⏳ Veri penceresi", "⭐⭐⭐ 3 yıldız")   # 3 yıldızlı gün / 4sa / 2sa -> EN ÜSTE


def ekle(metin, simdi=None, **kw):
    """Etiketi ekler (zaten varsa dokunmaz). 3 yıldızlı gün ve 4/2 saat pencerelerinde EN ÜSTE, diğer günlerde SONA.
    Hata olursa metni aynen döndürür."""
    try:
        if not isinstance(metin, str) or any(i in metin for i in ISARETLER):
            return metin
        e = etiket(simdi, **kw)
        if not e:
            return metin
        if e.startswith(USTE_ISARETLER):
            return e + "\n\n" + metin.lstrip()
        return metin.rstrip() + "\n\n" + e
    except Exception:
        return metin


if __name__ == "__main__":
    s = None
    if "--simdi" in sys.argv:
        s = datetime.fromisoformat(sys.argv[sys.argv.index("--simdi") + 1])
    ev, kay = olaylar_al(s.replace(tzinfo=s.tzinfo or TSI).timestamp() if s else None)
    print(f"kaynak: {kay}")
    print(etiket(s))
