# -*- coding: utf-8 -*-
"""ForexBot grubu KONU (forum topic) yönlendirmesi - 09.12.2026 (t21u).

Konular (grup: FOREXBOT_KANAL_ID, Telegram 'Konular' açık süper grup):
  haberler        -> yalnızca haberler (haber gönderen kod konu="haberler" ile çağırır)
  islem_analizi   -> işlem tavsiyeleri / sinyaller / kâğıt işlem mesajları + KURUCUNUN SS analizleri. Bot mesajları protect_content
                     (iletilemez / kaydedilemez; ekran görüntüsünü yalnızca bazı Telegram istemcileri engeller)
  sohbet          -> herkes yazışır; herkes SS atıp analiz isteyebilir; bot yanıtı korumasız
Kurucu: KURUCU_ID ortam değişkeni, yoksa FOREXBOT_YETKILI_ID içindeki ilk kimlik.
Konu kimlikleri: state/konular.json (kurulum_konular.py yazar) veya ortam: KONU_HABERLER_ID, KONU_ISLEM_ANALIZI_ID, KONU_SOHBET_ID.
Konu kimliği yoksa HİÇBİR ŞEY DEĞİŞMEZ (eski davranış).

Bağlantı (dinleyicilerde tek satırlık kanca): TK.sar(Bot)  -> Bot.isle / Bot.api / Bot.yetkili sarılır; analiz mantığı değişmez.
Zamanlanmış gönderimler: masa_lib.tg_send(..., konu=...) -> gonderim_param() ile message_thread_id / protect_content eklenir.
"""
import json
import os
import threading
import time
import urllib.parse
import urllib.request

try:
    import masa_lib as M
    STATE_DIR = M.STATE_DIR
except Exception:   # masa_lib olmadan da çalışır (test / GitHub Actions)
    M = None
    STATE_DIR = os.path.join(os.environ.get("MASA_HOME") or os.path.dirname(os.path.abspath(__file__)), "state")

KONULAR = {   # anahtar: (Telegram'daki ad, ikon rengi, ortam değişkeni)
    "haberler": ("📰 Haberler", 0x6FB9F0, "KONU_HABERLER_ID"),
    "islem_analizi": ("📊 İşlem Analizi", 0xFFD67E, "KONU_ISLEM_ANALIZI_ID"),
    "sohbet": ("💬 Sohbet", 0x8EEE98, "KONU_SOHBET_ID"),
}
KORUMALI = {"islem_analizi"}
DOSYA = os.path.join(STATE_DIR, "konular.json")
UYARI = os.path.join(STATE_DIR, "konular_uyari.json")
SAYAC = os.path.join(STATE_DIR, "konular_uye_sayac.json")
GONDERIM = ("sendMessage", "sendPhoto", "sendDocument", "sendMediaGroup", "sendChatAction", "sendAnimation", "sendVideo", "copyMessage")
SEND_VARSAYILAN = {"levels": "islem_analizi"}   # masa_lib.tg_send 'levels' (ForexBot grubu) -> İşlem Analizi


def _ids(s):
    out = []
    for p in str(s or "").split(","):
        p = p.strip()
        if p.lstrip("-").isdigit():
            out.append(int(p))
    return out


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


def ayar():
    """{'chat': int, 'konular': {anahtar: thread_id}, 'kurucu': set, 'anonim_kurucu': bool, 'aktif': bool}
    Grup: FOREXBOT_KANAL_ID -> TELEGRAM_CHAT_ID -> state/konular.json 'chat'.
    Kurucu: KURUCU_ID -> FOREXBOT_YETKILI_ID (ilk) -> state/konular.json 'kurucu' -> state/akis_ayar.json 'yetkili' (ilk)."""
    d = _load(DOSYA, {})
    chat = (_ids(os.environ.get("FOREXBOT_KANAL_ID")) or _ids(os.environ.get("TELEGRAM_CHAT_ID")) or [d.get("chat") or 0])[0]
    k = {}
    for ad, (_, _, env) in KONULAR.items():
        v = _ids(os.environ.get(env)) or _ids((d.get("konular") or {}).get(ad))
        if v:
            k[ad] = v[0]
    kur = set(_ids(os.environ.get("KURUCU_ID")) or _ids(os.environ.get("FOREXBOT_YETKILI_ID"))[:1])
    if not kur:
        kur = set(_ids(",".join(str(x) for x in (d.get("kurucu") or []))))
    if not kur:
        kur = set(_ids(",".join(str(x) for x in (_load(os.path.join(STATE_DIR, "akis_ayar.json"), {}).get("yetkili") or [])[:1])))
    return {"chat": chat, "konular": k, "kurucu": kur, "aktif": bool(chat and k),
            "anonim_kurucu": os.environ.get("KONU_ANONIM_KURUCU", "1") != "0",
            "uye_limit": int(os.environ.get("KONU_UYE_GUNLUK", "10") or 10)}


# ------------------------------------------------------------------ politika (saf fonksiyon, test edilebilir)
def _ss_mi(msg):
    for k in (msg, msg.get("reply_to_message") or {}):
        if k.get("photo"):
            return True
        d = k.get("document") or {}
        if str(d.get("mime_type", "")).startswith("image/"):
            return True
    return False


def konu_of(msg, cfg):
    """Mesajın konusu: 'haberler'|'islem_analizi'|'sohbet'|'genel'|'diger'."""
    tid = msg.get("message_thread_id") if msg.get("is_topic_message") else None
    if tid is None:
        return "genel"
    for ad, v in cfg["konular"].items():
        if v == tid:
            return ad
    return "diger"


def kurucu_mu(msg, cfg):
    uid = (msg.get("from") or {}).get("id")
    if uid in cfg["kurucu"]:
        return True
    return bool(cfg.get("anonim_kurucu")) and (msg.get("sender_chat") or {}).get("id") == cfg["chat"]


def decide(update, cfg=None):
    """Bir güncelleme (update ya da doğrudan message) için karar:
    {'islem': 'normal'|'analiz'|'yonlendir'|'yoksay', 'konu', 'thread', 'protect', 'izin', 'sil', 'kurucu', 'neden'}
      normal    : eski davranış (konu yoksa / özel sohbet / başka grup / SS olmayan mesaj); yanıt aynı konuya gider
      analiz    : SS analiz edilir (izin=True -> yetki kontrolü geçilir: Sohbet'te herkes)
      yonlendir : SS bu konuda kabul edilmez -> (üyeyse ve yetki varsa sil) + bir kez 'Sohbet'e atın' notu
      yoksay    : hiçbir şey yapma"""
    cfg = cfg or ayar()
    msg = update.get("message") or update.get("channel_post") or update if isinstance(update, dict) else {}
    kp = "channel_post" in update if isinstance(update, dict) else False
    ch = msg.get("chat") or {}
    r = {"islem": "normal", "konu": None, "thread": None, "protect": False, "izin": False, "sil": False, "kurucu": False, "neden": ""}
    if not cfg["aktif"] or ch.get("id") != cfg["chat"] or ch.get("type") == "private" or kp:
        r["neden"] = "konu ayarı yok / özel sohbet / başka sohbet"
        return r
    konu = konu_of(msg, cfg)
    kur = kurucu_mu(msg, cfg)
    r.update(konu=konu, thread=cfg["konular"].get(konu) if konu in cfg["konular"] else msg.get("message_thread_id"),
             protect=konu in KORUMALI, kurucu=kur)
    if (msg.get("from") or {}).get("is_bot") and not kur:
        r.update(islem="yoksay", neden="bot mesajı")
        return r
    if not _ss_mi(msg):
        r["neden"] = "SS değil"
        return r
    if konu == "sohbet":
        r.update(islem="analiz", izin=True, neden="Sohbet: herkes SS ile analiz isteyebilir")
    elif konu == "islem_analizi" and kur:
        r.update(islem="analiz", izin=True, neden="İşlem Analizi: kurucu SS'i (korumalı yanıt)")
    elif kur:
        r.update(islem="yonlendir", neden="kurucu SS'i bu konuda analiz edilmez (İşlem Analizi ya da Sohbet)")
    else:
        r.update(islem="yonlendir", sil=True, neden="üye SS'i yalnızca Sohbet'te analiz edilir")
    return r


def gonderim_param(chat, which=None, konu=None):
    """Zamanlanmış gönderimler (masa_lib.tg_send) için ek parametreler. Konu ayarı yoksa / başka sohbetse {}."""
    try:
        cfg = ayar()
        if not cfg["aktif"] or str(chat) != str(cfg["chat"]):
            return {}
        if not konu:   # haber betikleri (dosya adında 'haber'/'news' geçen; KONU_HABER_BETIKLERI ile değiştirilebilir) -> Haberler
            import sys
            betik = os.path.basename(sys.argv[0] if sys.argv else "").lower()
            desen = [x.strip().lower() for x in (os.environ.get("KONU_HABER_BETIKLERI") or "haber,news").split(",") if x.strip()]
            if betik and any(x in betik for x in desen):
                konu = "haberler"
        konu = konu or SEND_VARSAYILAN.get(which or "")
        tid = cfg["konular"].get(konu)
        if not tid:
            return {}
        p = {"message_thread_id": str(tid)}
        if konu in KORUMALI:
            p["protect_content"] = "true"
        return p
    except Exception:
        return {}


def _haber_betigi():
    import sys
    betik = os.path.basename(sys.argv[0] if sys.argv else "").lower()
    desen = [x.strip().lower() for x in (os.environ.get("KONU_HABER_BETIKLERI") or "haber,news").split(",") if x.strip()]
    return bool(betik) and any(x in betik for x in desen)


def gonderim_hedefleri(chat, which=None, konu=None):
    """masa_lib.tg_send için hedef listesi (her öğe payload'a eklenecek ek parametreler):
      None  -> konu sistemi bu sohbete uygulanmaz (eski davranış, tek gönderim)
      []    -> GÖNDERME (haber, Haberler konusuna yönlendirilemiyor: General'e düşmesin)
      [..]  -> her hedefe bir gönderim
    Haber  -> yalnızca Haberler. Rutin analiz (ForexBot 'levels') -> İşlem Analizi + General (konusuz).
    Ortam: KONU_GENERAL_KOPYA=0 ile General kopyası kapatılır."""
    try:
        cfg = ayar()
        if not cfg["aktif"] or str(chat) != str(cfg["chat"]):
            return None
        haber = konu == "haberler" or (not konu and _haber_betigi())
        if haber:
            tid = cfg["konular"].get("haberler")
            return [{"message_thread_id": str(tid)}] if tid else []
        k = konu or SEND_VARSAYILAN.get(which or "")
        if not k:
            return None                      # ForexBot dışı hedef (ör. 'main') -> eski davranış
        tid = cfg["konular"].get(k)
        if not tid:
            return None
        p = {"message_thread_id": str(tid)}
        if k in KORUMALI:
            p["protect_content"] = "true"
        hedefler = [p]
        if k == "islem_analizi" and (os.environ.get("KONU_GENERAL_KOPYA") or "1").strip() != "0":
            hedefler.append({})              # General (message_thread_id yok)
        return hedefler
    except Exception:
        return None


def rutin_hedefler(chat):
    """tg_send disindaki rutin analiz gonderimleri (foto, saatlik rapor, veri takibi) icin hedef listesi:
    ForexBot grubu -> [İşlem Analizi konusu, General]; baska sohbet / konu ayari yok -> [{}] (eski davranis)."""
    h = gonderim_hedefleri(chat, "levels", None)
    return h if h else [{}]


def etiketle(metin):
    """Ekonomik takvim veri gunu etiketi (ekonomik_takvim.ekle); hata olursa metin aynen."""
    try:
        import ekonomik_takvim as _EK
        return _EK.ekle(metin)
    except Exception:
        return metin


def send_to_topic(konu, text, protect=None, token_env="TELEGRAM_BOT_TOKEN", reply_to=None, dry=False):
    """Bağımsız gönderim yardımcısı (ör. haber botu): send_to_topic('haberler', metin). Döner: message_id | None."""
    cfg = ayar()
    tid = cfg["konular"].get(konu)
    tok = (os.environ.get(token_env) or "").strip()
    if not (cfg["chat"] and tid and tok):
        return None
    p = {"chat_id": str(cfg["chat"]), "message_thread_id": str(tid), "text": text[:4000], "disable_web_page_preview": "true"}
    if protect if protect is not None else konu in KORUMALI:
        p["protect_content"] = "true"
    if reply_to:
        p.update(reply_to_message_id=str(reply_to), allow_sending_without_reply="true")
    if dry:
        print("DRY send_to_topic", {k: v for k, v in p.items() if k != "text"}, len(text))
        return True
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(
            f"https://api.telegram.org/bot{tok}/sendMessage", data=urllib.parse.urlencode(p).encode()), timeout=30).read().decode())
        return (r.get("result") or {}).get("message_id") if r.get("ok") else None
    except Exception:
        return None


# ------------------------------------------------------------------ dinleyici kancası
_ctx = threading.local()


def _uyari_izni(uid, konu, saat=6):
    d = _load(UYARI, {})
    k = f"{uid}|{konu}"
    if time.time() - d.get(k, 0) < saat * 3600:
        return False
    d[k] = time.time()
    _save(UYARI, d)
    return True


def _uye_kotasi(uid, limit):
    d = _load(SAYAC, {})
    gun = time.strftime("%Y-%m-%d")
    if d.get("gun") != gun:
        d = {"gun": gun}
    n = d.get(str(uid), 0)
    if n >= limit:
        return False
    d[str(uid)] = n + 1
    _save(SAYAC, d)
    return True


def _log(bot, m):
    try:
        if M:
            M.log(m, "konular")
    except Exception:
        pass


def sar(cls):
    """Bot sınıfının isle/api/yetkili/izinli_mi metotlarını konu politikasıyla sarar (bir kez). Analiz kodu değişmez."""
    if getattr(cls, "_tk_sarili", None) is cls:
        return cls
    d = cls.__dict__

    sahip = next((k for k in cls.__mro__ if "api" in k.__dict__), None)   # api'yi tanımlayan sınıf (miras dahil)
    if sahip is not None and not getattr(sahip.__dict__["api"], "_tk", False):
        org_api = sahip.__dict__["api"]

        def api(self, method, timeout=30, **p):
            c = getattr(_ctx, "c", None)
            if c and method in GONDERIM and str(p.get("chat_id")) == str(c["chat"]):
                if c.get("thread") and not p.get("message_thread_id"):
                    p["message_thread_id"] = c["thread"]
                if c.get("protect") and method != "sendChatAction":
                    p["protect_content"] = "true"
            return org_api(self, method, timeout=timeout, **p)
        api._tk = True
        sahip.api = api

    # Giden analiz/rapor yanıtlarına ekonomik takvim (veri günü) etiketi - ekonomik_takvim.py; çok kısa servis notlarına eklenmez
    sg = next((k for k in cls.__mro__ if "gonder" in k.__dict__), None)
    if sg is not None and not getattr(sg.__dict__["gonder"], "_tk", False):
        org_gonder = sg.__dict__["gonder"]

        def gonder(self, chat, metin, *a, **kw):
            try:
                if isinstance(metin, str) and len(metin) >= int(os.environ.get("EKO_MIN_UZUNLUK", "80")):
                    import ekonomik_takvim as _EK
                    metin = _EK.ekle(metin)
            except Exception:
                pass
            try:   # ABD 10Y tahvil satırı (us10y.py) - her analizde
                if isinstance(metin, str) and len(metin) >= int(os.environ.get("EKO_MIN_UZUNLUK", "80")):
                    import us10y as _U
                    metin = _U.ekle(metin)
            except Exception:
                pass
            return org_gonder(self, chat, metin, *a, **kw)
        gonder._tk = True
        sg.gonder = gonder

    for ad in ("yetkili", "izinli_mi"):
        if ad in d and not getattr(d[ad], "_tk", False):
            org = d[ad]

            def yetki(self, uid, _org=org):
                c = getattr(_ctx, "c", None)
                if c and c.get("izin"):
                    return True
                return _org(self, uid)
            yetki._tk = True
            setattr(cls, ad, yetki)

    if "isle" in d and not getattr(d["isle"], "_tk", False):
        org_isle = d["isle"]

        def isle(self, msg, *a, **kw):
            if kw.get("test_foto"):
                return org_isle(self, msg, *a, **kw)
            cfg = ayar()
            karar = decide({"channel_post": msg} if kw.get("kanal_post") else {"message": msg}, cfg)
            if karar["konu"] is None:        # konu ayarı yok / özel / başka sohbet -> aynen eski davranış
                return org_isle(self, msg, *a, **kw)
            uid = (msg.get("from") or {}).get("id")
            chat = msg["chat"]["id"]
            if karar["islem"] == "yoksay":
                return None
            if karar["islem"] == "yonlendir":
                _log(self, f"SS yönlendirildi (kullanıcı {uid}, konu {karar['konu']}): {karar['neden']}")
                silindi = False
                if karar["sil"]:
                    silindi = bool(self.api("deleteMessage", chat_id=chat, message_id=msg.get("message_id")).get("ok"))
                if _uyari_izni(uid, karar["konu"]):
                    sohbet = cfg["konular"].get("sohbet")
                    metin = ("📌 Grafik/SS analiz talepleri yalnızca 💬 Sohbet konusunda yanıtlanır. SS'inizi Sohbet'e atın."
                             if not karar["kurucu"] else
                             "📌 Bu konuda SS analizi yapılmaz. Korumalı analiz için 📊 İşlem Analizi, açık analiz için 💬 Sohbet.")
                    p = {"chat_id": chat, "text": metin}
                    if karar["thread"]:
                        p["message_thread_id"] = karar["thread"]
                    if not silindi:
                        p.update(reply_to_message_id=msg.get("message_id"), allow_sending_without_reply="true")
                    self.api("sendMessage", **p)
                    _ = sohbet
                return None
            if karar["islem"] == "analiz" and not karar["kurucu"] and not _uye_kotasi(uid, cfg["uye_limit"]):
                if _uyari_izni(uid, "kota", 12):
                    self.api("sendMessage", chat_id=chat, message_thread_id=karar["thread"], reply_to_message_id=msg.get("message_id"),
                             allow_sending_without_reply="true", text=f"Günlük üye analiz sınırı ({cfg['uye_limit']}) doldu; yarın tekrar deneyin.")
                return None
            _ctx.c = {"chat": chat, "thread": karar["thread"], "protect": karar["protect"], "izin": karar["izin"]}
            try:
                return org_isle(self, msg, *a, **kw)
            finally:
                _ctx.c = None
        isle._tk = True
        cls.isle = isle

    cls._tk_sarili = cls
    return cls


# ------------------------------------------------------------------ giden mesaj kaydı + otomatik temizlik (yalnızca TEMIZLE konuları)
GIDEN = os.path.join(STATE_DIR, "konular_giden.jsonl")
TEMIZLE_SAAT = {"haberler": float(os.environ.get("KONU_HABER_SAAT", "47"))}   # Telegram: botlar 48 saatten eski mesajı silemez


def kaydet(chat, yanit, payload):
    """tg_send sonrası çağrılır: Haberler konusuna giden mesajın kimliğini state/konular_giden.jsonl'ye yazar. Asla hata vermez."""
    try:
        cfg = ayar()
        tid = str(payload.get("message_thread_id") or "")
        konu = next((ad for ad, v in cfg["konular"].items() if str(v) == tid), None)
        if konu not in TEMIZLE_SAAT or not (yanit or {}).get("ok"):
            return
        mid = (yanit.get("result") or {}).get("message_id")
        if mid:
            with open(GIDEN, "a", encoding="utf-8") as f:
                f.write(json.dumps({"chat": str(chat), "mid": mid, "konu": konu, "ts": time.time()}) + "\n")
    except Exception:
        pass


def temizle(token_env="TELEGRAM_BOT_TOKEN", dry=False):
    """Süresi dolan (haberler: 47 sa) kayıtlı bot mesajlarını siler. Saatlik çalıştırılır. Sohbet / İşlem Analizi'ne dokunmaz.
    Döner: (silinen, bekleyen, hata)."""
    tok = (os.environ.get(token_env) or "").strip()
    if not tok or not os.path.exists(GIDEN):
        return 0, 0, 0
    now = time.time()
    kalan, silinen, hata = [], 0, 0
    with open(GIDEN, encoding="utf-8") as f:
        satirlar = [l for l in f if l.strip()]
    for l in satirlar:
        try:
            r = json.loads(l)
        except Exception:
            continue
        sure = TEMIZLE_SAAT.get(r.get("konu"))
        yas = (now - r.get("ts", now)) / 3600
        if sure is None:
            continue
        if yas < sure:
            kalan.append(r); continue
        if dry:
            silinen += 1; continue
        try:
            y = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"https://api.telegram.org/bot{tok}/deleteMessage",
                data=urllib.parse.urlencode({"chat_id": r["chat"], "message_id": r["mid"]}).encode()), timeout=20).read().decode())
            ok = bool(y.get("ok"))
        except urllib.error.HTTPError as e:
            try:
                ok = "not found" in json.loads(e.read().decode()).get("description", "").lower()   # zaten silinmiş
            except Exception:
                ok = False
        except Exception:
            ok = False
        if ok:
            silinen += 1
        else:
            hata += 1
            if yas < 48:       # 48 saati geçtiyse Telegram artık sildirmez: kaydı bırak
                kalan.append(r)
    if not dry:
        tmp = GIDEN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for r in kalan:
                f.write(json.dumps(r) + "\n")
        os.replace(tmp, GIDEN)
    return silinen, len(kalan), hata


if __name__ == "__main__":
    import sys
    if "--temizle" in sys.argv:
        a, b, c = temizle(dry="--deneme" in sys.argv)
        print(f"silinen={a} bekleyen={b} hata={c}")
        try:
            if M and (a or c):
                M.log(f"temizle: silinen={a} bekleyen={b} hata={c}", "konular")
        except Exception:
            pass
    else:
        print(json.dumps({k: (sorted(v) if isinstance(v, set) else v) for k, v in ayar().items()}, ensure_ascii=False))
