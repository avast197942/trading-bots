"""OANDA Position Book zonları: yerel geçersiz kılma dosyası (override) + ekran görüntüsünden okuma.
- Dosya: OANDA_ZONES_FILE ya da <MASA_HOME>/state/oanda_zones.json  (sembol -> {fiyat, short[], long[], zaman, kaynak}).
  Sentiment blokları bu dosyayı sentiment_xau.py / sentiment_nas.py içindeki sabit/placeholder verilerden ÖNCE kullanır.
- SS ile: OANDA Position Book ekran görüntüsünü başlığa 'oanda' (ya da 'position book') yazarak gönderin; mevcut ücretsiz Gemini görüntü
  okuyucusu (GEMINI_API_KEY, Grok kotası 0) bölgeleri okur ve dosyaya yazar. Okunamazsa normal grafik analizi çalışır.
- Elle: python sentiment_zonlar.py set NAS100 --fiyat 26850 --short 26800-26900:30,26700-26750:25 --long 26600-26650:40
Standart kütüphane. Hata olursa istisna fırlatmaz (kitap_cevabi None döner)."""
import argparse, base64, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Istanbul")
_HOME = os.environ.get("MASA_HOME") or os.path.dirname(os.path.abspath(__file__))
FILE = os.environ.get("OANDA_ZONES_FILE") or os.path.join(_HOME, "state", "oanda_zones.json")

ALIAS = {
    "XAUUSD": "XAUUSD", "XAU": "XAUUSD", "GOLD": "XAUUSD", "ALTIN": "XAUUSD", "ONS": "XAUUSD", "GC": "XAUUSD", "GOLDM": "XAUUSD",
    "GC=F": "XAUUSD", "XAUUSD=X": "XAUUSD",
    "NAS100": "NAS100", "US100": "NAS100", "NDX": "NAS100", "^NDX": "NAS100", "NQ=F": "NAS100", "NQ": "NAS100", "USTEC": "NAS100",
    "NASDAQ": "NAS100", "NASDAQ100": "NAS100", "NAS100USD": "NAS100", "NAS100_USD": "NAS100", "NAS100/USD": "NAS100",
}


def canon(*names):
    """Sembol/ad -> 'XAUUSD' | 'NAS100' | None (yalnızca desteklenen iki enstrüman)."""
    for n in names:
        k = re.sub(r"\s+", "", str(n or "").upper())
        if k in ALIAS:
            return ALIAS[k]
        k2 = re.sub(r"[_/\-]", "", k)
        if k2 in ALIAS:
            return ALIAS[k2]
    return None


def _load_all():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load(sym):
    """Kayıtlı OANDA zonları (en az bir zon varsa) ya da None."""
    d = _load_all().get(sym)
    if isinstance(d, dict) and (d.get("short") or d.get("long")):
        return d
    return None


def save(sym, fiyat, short, long, zaman=None, kaynak="SS (OANDA Position Book)"):
    allv = _load_all()
    allv[sym] = {"fiyat": fiyat, "short": short, "long": long, "kaynak": kaynak,
                 "zaman": zaman or datetime.now(TZ).isoformat(timespec="minutes")}
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(allv, f, ensure_ascii=False, indent=2)
    return allv[sym]


def _zl(items):
    out = []
    for z in items or []:
        try:
            lo, hi, pct = float(z["lo"]), float(z["hi"]), float(z["pct"])
            if lo > hi:
                lo, hi = hi, lo
            out.append({"lo": lo, "hi": hi, "pct": int(pct) if pct == int(pct) else pct})
        except Exception:
            continue
    return out


def fmt_zones(d):
    g = lambda z: f"{z['lo']:g}-{z['hi']:g} (%{z['pct']:g})"
    return ("  SHORT: " + (", ".join(g(z) for z in d.get("short", [])) or "-"),
            "  LONG: " + (", ".join(g(z) for z in d.get("long", [])) or "-"))


# ---------------------------------------------------------------- CANLI ücretsiz kaynaklar (FXSSI) - token/elle giriş yok
# OANDA Position Book: FXSSI "deneme ucu" (c.fxssi.com/api/order-book) ~2 gün gecikmeli OANDA defteri verir.
# Genel oran: FXSSI current-ratios (OANDA, Dukascopy, InstaForex, XM, FX Blue, AMarkets, MyFxBook ... + ortalama).
# Her çalıştırmada her uç için en fazla 1 istek (önbellek). Hata olursa None döner (çağıran yedeğe düşer).
_UA = {"User-Agent": "Mozilla/5.0 (compatible; forexbot/1.0)"}
_CACHE = {}
BROKER_AD = {"ftroanda": "OANDA", "dukscopy": "Dukascopy", "instfor": "InstaForex", "xm": "XM", "fxblue": "FX Blue",
             "amarkets": "AMarkets", "myfxbook": "MyFxBook", "fiboforx": "FiboGroup"}
FXSSI_PAIR = {"XAUUSD": "XAUUSD", "NAS100": "NAS100"}


def _fx_json(url, referer, timeout=12):
    if url in _CACHE:
        return _CACHE[url]
    h = dict(_UA, Referer=referer, Origin="https://fxssi.com")
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8", "replace"))
    _CACHE[url] = j
    return j


def fxssi_oranlar(sym):
    """Canlı genel oran: {'avg': long%, 'brokers': {ad: long%}, 'zaman': ISO-UTC} ya da None."""
    try:
        j = _fx_json("https://c.fxssi.com/api/current-ratios", "https://fxssi.com/tools/current-ratio")
        d = j["pairs"][FXSSI_PAIR[sym]]
        br = {BROKER_AD[k]: float(v) for k, v in d.items() if k in BROKER_AD}
        z = datetime.fromtimestamp(j["formed"], timezone.utc).isoformat(timespec="minutes")
        return {"avg": float(d["average"]), "brokers": br, "zaman": z}
    except Exception:
        return None


def _pencere_zonlar(lv, key, fiyat, genis, adim, n=3):
    """Seviyeleri kayan pencerelerle topla; birbiriyle örtüşmeyen en yoğun n bölge ([lo,hi,pay%]), fiyat ±%5 içinde."""
    val = {round(l["price"] / adim): float(l.get(key) or 0) for l in lv if abs(l["price"] - fiyat) <= fiyat * 0.05}
    k = max(1, int(round(genis / adim)))
    cand = []
    for i in val:
        t = sum(val.get(i + j, 0.0) for j in range(k))
        if t > 0:
            cand.append((t, i))
    cand.sort(reverse=True)
    secil = []
    for t, i in cand:
        if all(abs(i - a) >= k for _, a in secil):
            secil.append((t, i))
        if len(secil) >= n:
            break
    out = [{"lo": i * adim, "hi": (i + k) * adim, "pct": round(t)} for t, i in secil if round(t) >= 1]
    out.sort(key=lambda z: z["lo"])
    m = []
    for z in out:  # bitişik pencereleri birleştir
        if m and m[-1]["hi"] == z["lo"]:
            m[-1] = {"lo": m[-1]["lo"], "hi": z["hi"], "pct": m[-1]["pct"] + z["pct"]}
        else:
            m.append(z)
    return m


def fxssi_kitap(sym):
    """Canlı (gecikmeli) OANDA Position Book bölgeleri: {fiyat, short[], long[], zaman(ISO UTC), kaynak, gecikme_sa} ya da None."""
    try:
        j = _fx_json(f"https://c.fxssi.com/api/order-book?pair={FXSSI_PAIR[sym]}", "https://fxssi.com/tools/order-book")
        lv, fiyat, adim = j["levels"], float(j["price"]), float(j["step"])
        genis = max(adim, round(fiyat * 0.005 / adim) * adim)
        sh = _pencere_zonlar(lv, "ps", fiyat, genis, adim)   # ps = short pozisyonlar
        lg = _pencere_zonlar(lv, "pl", fiyat, genis, adim)   # pl = long pozisyonlar
        if not (sh or lg):
            return None
        t = datetime.fromtimestamp(j["time"], timezone.utc)
        gec = (datetime.fromtimestamp(j["server_time"], timezone.utc) - t).total_seconds() / 3600
        return {"fiyat": round(fiyat, 2), "short": sh, "long": lg, "zaman": t.isoformat(timespec="minutes"),
                "kaynak": "FXSSI OANDA deneme ucu", "gecikme_sa": round(gec)}
    except Exception:
        return None


def _zt(d):
    try:
        t = datetime.fromisoformat(str(d.get("zaman", "")).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=TZ)
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def en_iyi_zonlar(sym):
    """OANDA bölgeleri: canlı FXSSI defteri ile SS/elle kaydın (varsa) daha YENİ olanı; ikisi de yoksa None
    (o zaman çağıran sentiment_xau/nas.py sabit verisine 'yedek, ESKİ' diye düşer)."""
    canli, kayit = fxssi_kitap(sym), load(sym)
    adaylar = [d for d in (canli, kayit) if d]
    return max(adaylar, key=_zt) if adaylar else None


def zon_baslik(d):
    """Zon bloğu başlığı: tarih + kaynak + (canlı kaynakta) gecikme."""
    t = _zt(d).astimezone(TZ).strftime("%d.%m.%Y %H:%M TSİ")
    ek = f", ~{d['gecikme_sa']} sa gecikmeli" if d.get("gecikme_sa") is not None else ""
    return f"OANDA seviyeleri ({t}, {d.get('kaynak', 'SS')}{ek}):"


# ---------------------------------------------------------------- SS okuma (ücretsiz Gemini)
KITAP_RE = re.compile(r"oanda|position\s*book|pozisyon\s*(defter|kitab)", re.I)
KITAP_ISTEM = """Bu bir OANDA 'Position Book' (pozisyon defteri) ekran görüntüsü olabilir. SADECE görüntüde AÇIKÇA görünen sayıları oku, tahmin etme.
Yalnızca şu JSON'u döndür:
{"kitap": true|false, "enstruman": "ör. XAUUSD, NAS100USD, US100", "son_fiyat": sayı|null,
 "short": [{"lo": sayı, "hi": sayı, "pct": sayı}], "long": [{"lo": sayı, "hi": sayı, "pct": sayı}], "zaman": "görünen tarih/saat"|null}
short/long: grafikte yoğun görünen fiyat aralıkları (kırmızı/yeşil ya da etiketli kutular) ve yanlarındaki yüzde. Sayılar nokta ondalıklı düz sayı. Position Book değilse kitap=false, listeler boş."""


def kitap_ss_mi(yorum):
    return bool(KITAP_RE.search(yorum or ""))


def _gemini_json(img, mime, prompt, log):
    import islem_kontrol as K  # anahtar/model listesi ve JSON ayıklayıcı mevcut modülden
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY yok")
    parts = [{"text": prompt}, {"inline_data": {"mime_type": mime, "data": base64.b64encode(img).decode()}}]
    last = None
    for m in K.GEMINI_MODELLER:
        try:
            body = {"contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {"temperature": 0, "maxOutputTokens": 4000, "responseMimeType": "application/json"}}
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                         data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": key})
            r = json.loads(urllib.request.urlopen(req, timeout=90).read().decode())
            txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"] if not p.get("thought"))
            return K._json_ayikla(txt)
        except Exception as e:
            last = e
            log(f"OANDA book okuma {m}: {type(e).__name__}")
    raise last or RuntimeError("okunamadı")


def kitap_cevabi(img, mime, yorum, log=print, okuyucu=None):
    """OANDA book SS'i ise zonları okuyup kaydeder, kısa onay metni döner; değilse/okunamazsa None (normal analiz sürer)."""
    try:
        if not kitap_ss_mi(yorum) or not img:
            return None
        j = (okuyucu or _gemini_json)(img, mime, KITAP_ISTEM, log)
        sym = canon(j.get("enstruman"))
        short, long = _zl(j.get("short")), _zl(j.get("long"))
        if not j.get("kitap") or not sym or not (short or long):
            log("OANDA book SS: zon okunamadı ya da desteklenmeyen enstrüman")
            return None
        fiyat = j.get("son_fiyat")
        d = save(sym, float(fiyat) if fiyat else None, short, long)
        s1, s2 = fmt_zones(d)
        return (f"📥 OANDA Position Book güncellendi: {sym}" + (f" (son fiyat {d['fiyat']:g})" if d.get("fiyat") else "")
                + f"\n{s1}\n{s2}\nKayıt: {d['zaman'][:16].replace('T', ' ')} TSİ (SS). Bundan sonraki {sym} sentiment blokları bu zonları kullanır.\n"
                  "Okuma hatalıysa aynı görüntüyü net/kırpılmış göndererek ya da elle girerek düzeltin.")
    except Exception as e:
        log("OANDA book SS hatası " + type(e).__name__)
        return None


def _parse_list(s):
    out = []
    for part in (s or "").split(","):
        m = re.fullmatch(r"\s*(-?[\d.]+)\s*-\s*(-?[\d.]+)\s*:\s*([\d.]+)\s*", part)
        if m:
            out.append({"lo": float(m[1]), "hi": float(m[2]), "pct": float(m[3])})
    return _zl(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="OANDA zon geçersiz kılma dosyası")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set"); s.add_argument("sembol"); s.add_argument("--fiyat", type=float)
    s.add_argument("--short", default=""); s.add_argument("--long", default="")
    sub.add_parser("show")
    a = ap.parse_args()
    if a.cmd == "show":
        print(json.dumps(_load_all(), ensure_ascii=False, indent=2))
    else:
        sym = canon(a.sembol) or sys.exit("desteklenen: XAUUSD, NAS100")
        print(json.dumps(save(sym, a.fiyat, _parse_list(a.short), _parse_list(a.long), kaynak="elle"), ensure_ascii=False, indent=2))
