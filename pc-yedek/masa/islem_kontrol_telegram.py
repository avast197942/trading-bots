"""📈 İşlem Kontrol Botu - Telegram dinleyici (uzun yoklama / getUpdates; hafif, yalnızca standart kütüphane).
Bot: MAIN_TELEGRAM_BOT_TOKEN (@Forexbizimisimizbot, "FoReX Bizim İşimiz" haber botu). Başka hiçbir süreç bu token ile getUpdates çağırmaz.
Çalışma:
  - Özel sohbet: bota ekran görüntüsü (resim) gönderin; başlık yazmak şart değil. Yanıt bota özeldir.
  - FoReX Bizim İşimiz grubu: resmi başlıkla gönderin: "bu işlem nasıl" veya "@Forexbizimisimizbot" veya "/islem"; ya da botun bir mesajına yanıt olarak resim atın.
    (Telegram gizlilik modu nedeniyle bot, grupta başlıksız resimleri görmez; botu grupta yönetici yaparsanız "bu işlem nasıl" başlığı yeter.)
  - Metinle: "/islem XAUUSD long giriş 3750 sl 3730 tp 3800"
Yetki: grup = grup üyeleri; özel sohbet = grup üyesi olanlar veya state\\islem_izinli.txt içindeki Telegram kimlikleri.
Kullanım: islem_kontrol_telegram.py            (dinler)
          islem_kontrol_telegram.py --test-foto resim.png [--not "bu işlem nasıl"] --dry-run   (Telegram'a hiçbir şey göndermez)"""
import json, os, re, socket, sys, time, urllib.parse, urllib.request
import masa_lib as M
import islem_kontrol as K
try:   # KA-20: para akisi/faiz/takvim tam analiz eki + Mehmet Bey'in islem karnesi (yoksa bot eskisi gibi calisir)
    import akis_islem as E
except Exception as _e:
    E = None

GRUP = -1002497758371
LOG = "islem_kontrol"
STATE = os.path.join(M.STATE_DIR, "islem_kontrol_tg.json")
IZIN = os.path.join(M.STATE_DIR, "islem_izinli.txt")
GECMIS = os.path.join(M.STATE_DIR, "islem_kontrol_gecmis.jsonl")
KILIT_PORT = 47231
YARDIM = (f"{K.AD}\n\n"
          "Nasıl kullanılır:\n"
          "1) İşlem ekran görüntüsünü (TradingView, MetaTrader vb.) bana gönderin. Özel sohbette başlık gerekmez.\n"
          "2) Grupta resmi şu başlıkla gönderin: \"bu işlem nasıl\" (ya da @Forexbizimisimizbot yazın).\n"
          "3) Metinle de olur: /islem XAUUSD long giriş 3750 sl 3730 tp 3800\n\n"
          "Size şunları veririm: öneri (AL/SAT, UYGUNDUR, BEKLE, UYGUN DEĞİLDİR), risk seviyesi, günlük ve haftalık destek/direnç, "
          "muhtemel iğne seviyeleri (likidite havuzu), DXY durumu ve gösterge kontrol listesi. Her parite/enstrüman olur.\n"
          "Fiyatlar gerçek veriden hesaplanır; görüntü yalnızca işlemi (enstrüman, yön, giriş, SL, TP) okumak içindir.\n" + K.NOT)


def log(m):
    M.log(M.redact(m), LOG)


class Bot:
    def __init__(self, token, dry=False):
        self.tok, self.dry = token, dry
        self.uyeler = {}
        self.me = {}

    def api(self, method, timeout=30, **p):
        if self.dry:
            return {"ok": True, "result": {}}
        body = urllib.parse.urlencode({k: v for k, v in p.items() if v is not None}).encode()
        try:
            r = urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{self.tok}/{method}", data=body), timeout=timeout)
            return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode())
            except Exception:
                return {"ok": False, "error_code": e.code, "description": "http"}
        except Exception as e:
            return {"ok": False, "error_code": 0, "description": type(e).__name__}

    def indir(self, file_id):
        r = self.api("getFile", file_id=file_id)
        if not r.get("ok"):
            raise RuntimeError("dosya alınamadı")
        yol = r["result"]["file_path"]
        veri = urllib.request.urlopen(f"https://api.telegram.org/file/bot{self.tok}/{yol}", timeout=60).read()
        if len(veri) > 15_000_000:
            raise RuntimeError("dosya çok büyük")
        low = yol.lower()
        return veri, "image/png" if low.endswith(".png") else "image/webp" if low.endswith(".webp") else "image/jpeg"

    def gonder(self, chat, metin, reply_to=None):
        if self.dry:
            print(f"----- DRY-RUN (chat {chat}, reply_to={reply_to}, {len(metin)} karakter) -----\n{metin}\n-----", flush=True)
            return None
        parcalar, cur = [], ""
        for blok in metin.split("\n\n"):
            if len(cur) + len(blok) + 2 > 3800 and cur:
                parcalar.append(cur); cur = blok
            else:
                cur = (cur + "\n\n" + blok) if cur else blok
        if cur:
            parcalar.append(cur)
        mid = None
        for i, p in enumerate(parcalar):
            r = self.api("sendMessage", chat_id=chat, text=p[:4000], disable_web_page_preview="true",
                         reply_to_message_id=reply_to if (i == 0 and reply_to) else None, allow_sending_without_reply="true")
            if not r.get("ok"):
                log(f"gönderim hatası {r.get('error_code')} {str(r.get('description'))[:80]}")
            elif mid is None:
                mid = r["result"].get("message_id")
        return mid

    # ---------------------------------------------------------------- yetki
    def izinli_mi(self, user_id):
        try:
            for satir in open(IZIN, encoding="utf-8"):
                if satir.split("#")[0].strip() == str(user_id):
                    return True
        except Exception:
            pass
        c = self.uyeler.get(user_id)
        if c and time.time() - c[0] < 600:
            return c[1]
        r = self.api("getChatMember", chat_id=GRUP, user_id=user_id)
        st = r.get("result", {}) if r.get("ok") else {}
        ok = st.get("status") in ("creator", "administrator", "member") or (st.get("status") == "restricted" and st.get("is_member"))
        self.uyeler[user_id] = (time.time(), bool(ok))
        return bool(ok)

    # ---------------------------------------------------------------- mesaj işleme
    def tetik(self, msg):
        """-> ('yardim'|'islem'|None, foto_file_id|None, (mime), metin)"""
        ch = msg["chat"]; metin = (msg.get("text") or msg.get("caption") or "").strip()
        low = metin.lower().replace("İ", "i").replace("I", "ı")
        ozel = ch.get("type") == "private"
        mention = bool(self.me.get("username")) and ("@" + self.me["username"].lower()) in metin.lower()
        komut = re.match(r"^/(\w+)(@\w+)?", metin)
        kmd = komut.group(1).lower() if komut else ""
        if kmd in ("start", "yardim", "yardım", "help"):
            return "yardim", None, metin
        foto = None
        for kaynak in (msg, msg.get("reply_to_message") or {}):
            if kaynak.get("photo"):
                foto = kaynak["photo"][-1]["file_id"]; break
            d = kaynak.get("document")
            if d and str(d.get("mime_type", "")).startswith("image/"):
                foto = d["file_id"]; break
        yanit_bota = bool((msg.get("reply_to_message") or {}).get("from", {}).get("id") == self.me.get("id"))
        soru = "işlem nasıl" in low or "islem nasıl" in low or "islem nasil" in low or "bu işlem" in low
        if ozel:
            if foto or kmd == "islem":
                return "islem", foto, metin
            if re.search(r"\b(long|short|buy|sell|al|sat)\b", low) and re.search(r"\d", low):
                return "islem", None, metin
            return None, None, metin
        # grup: yalnızca çağrılınca
        if kmd == "islem" or mention or soru or yanit_bota:
            if foto or re.search(r"\b(long|short|buy|sell)\b", low) and re.search(r"\d", low):
                return "islem", foto, metin
            if kmd == "islem" or mention:
                return "yardim", None, metin
        return None, None, metin

    def isle(self, msg, test_foto=None):
        ch = msg["chat"]; chat = ch["id"]; mid = msg.get("message_id")
        uid = (msg.get("from") or {}).get("id")
        if not test_foto:
            if ch.get("type") != "private" and chat != GRUP:
                return
            if (msg.get("from") or {}).get("is_bot"):
                return
            try:
                if E and E.komut(self, msg):
                    return
            except Exception as e:
                log("karne komutu hatası " + type(e).__name__)
        tr, foto_id, metin = self.tetik(msg) if not test_foto else ("islem", None, msg.get("text", ""))
        if tr is None:
            return
        if not test_foto and ch.get("type") == "private" and not self.izinli_mi(uid):
            log(f"yetkisiz özel sohbet reddedildi (kullanıcı {uid})")
            self.gonder(chat, f"{K.AD}\nBu bot yalnızca FoReX Bizim İşimiz grubu üyelerine hizmet verir.", mid)
            return
        if tr == "yardim":
            self.gonder(chat, YARDIM, mid); return
        # günlük limit (ücretsiz kotaları korur)
        st = M.load_json(STATE, {}); gun = f"{M.now():%Y-%m-%d}"
        if st.get("gun") != gun:
            st["gun"], st["sayi"] = gun, 0
        if st["sayi"] >= 80:
            self.gonder(chat, f"{K.AD}\nBugünkü ücretsiz analiz sınırına (80) ulaşıldı; yarın tekrar deneyin.", mid); return
        st["sayi"] += 1; M.save_json(STATE, st)
        self.api("sendChatAction", chat_id=chat, action="typing")
        ack = None
        if not self.dry:
            r = self.api("sendMessage", chat_id=chat, text=f"{K.AD}: ⏳ grafik okunuyor ve gerçek veriler çekiliyor (30-60 sn)…",
                         reply_to_message_id=mid, allow_sending_without_reply="true")
            ack = (r.get("result") or {}).get("message_id") if r.get("ok") else None
        try:
            img, mime = (None, "image/jpeg")
            if test_foto:
                img = open(test_foto, "rb").read(); mime = "image/png" if test_foto.lower().endswith(".png") else "image/jpeg"
            elif foto_id:
                img, mime = self.indir(foto_id)
            metin_k = re.sub(r"@\w+bot\b", "", metin or "", flags=re.I).strip()
            cevap, ozet = K.kontrol_et(img, mime, metin_k, None, log=log)
        except Exception as e:
            log("işleme hatası: " + type(e).__name__ + " " + str(e)[:150])
            cevap, ozet = f"{K.AD}\nAnaliz sırasında bir hata oluştu ({M.redact(type(e).__name__)}). Biraz sonra tekrar deneyin.", {}
        try:
            if E and ozet.get("sembol") and (test_foto or E.yetkili(self, uid)):
                ek = E.ek_blok(ozet, log=log)
                if ek:
                    cevap = cevap.rstrip() + "\n" + ek
                    ozet["tam_analiz"] = True
        except Exception as e:
            log("tam analiz eki hatası " + type(e).__name__ + " " + str(e)[:120])
        try:   # yalnızca XAUUSD / NAS100: sentiment bloğu (diğer enstrümanlar boş -> değişmez)
            import sentiment_blok as SB
            _tk = ozet.get("sembol")
            _blk = SB.blok_for(_tk, _tk) if _tk else ""
            if _blk:
                cevap = cevap.rstrip() + "\n" + _blk
        except Exception as e:
            log("sentiment bloğu hatası " + type(e).__name__)
        if ack:
            self.api("deleteMessage", chat_id=chat, message_id=ack)
        self.gonder(chat, cevap, mid)
        try:
            with open(GECMIS, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": M.now().isoformat(timespec="seconds"), "chat": chat, "user": uid, "ozet": ozet}, ensure_ascii=False) + "\n")
        except Exception:
            pass


try:   # konu (forum topic) yönlendirmesi - telegram_konular.py; konu ayarı yoksa hiçbir şey değişmez
    import telegram_konular as _TK
    _TK.sar(Bot)
except Exception:
    pass


def kilit():
    s = socket.socket(); 
    try:
        s.bind(("127.0.0.1", KILIT_PORT))
    except OSError:
        return None
    return s


def main(argv):
    dry = "--dry-run" in argv
    if "--test-foto" in argv:
        yol = argv[argv.index("--test-foto") + 1]
        notu = argv[argv.index("--not") + 1] if "--not" in argv else "bu işlem nasıl"
        b = Bot("", dry=True)
        b.isle({"chat": {"id": 0, "type": "private"}, "message_id": 1, "from": {"id": 0}, "text": notu}, test_foto=yol)
        return 0
    tok = (os.environ.get("MAIN_TELEGRAM_BOT_TOKEN") or "").strip()
    if not tok:
        log("MAIN_TELEGRAM_BOT_TOKEN yok; çıkılıyor"); return 2
    k = kilit()
    if k is None:
        log("başka bir dinleyici zaten çalışıyor; çıkılıyor"); return 5
    b = Bot(tok)
    me = b.api("getMe")
    if not me.get("ok"):
        log(f"getMe başarısız ({me.get('error_code')}); çıkılıyor"); return 3
    b.me = me["result"]
    log(f"dinleyici başladı: @{b.me.get('username')} (RAM hafif, uzun yoklama)")
    st = M.load_json(STATE, {})
    offset = st.get("offset")
    hata = 0
    while True:
        body = {"timeout": 50, "allowed_updates": json.dumps(["message"])}
        if offset:
            body["offset"] = offset
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{b.tok}/getUpdates", data=urllib.parse.urlencode(body).encode())
            r = json.loads(urllib.request.urlopen(req, timeout=70).read().decode())
        except urllib.error.HTTPError as e:
            kod = e.code
            log(f"getUpdates HTTP {kod}")
            time.sleep(60 if kod == 409 else 300 if kod in (401, 404) else 15); continue
        except Exception as e:
            hata += 1
            if hata in (1, 5, 20):
                log("getUpdates ağ hatası " + type(e).__name__)
            time.sleep(min(60, 5 * hata)); continue
        hata = 0
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            m = u.get("message")
            if not m:
                continue
            if time.time() - m.get("date", 0) > 1200:   # eski (kapalıyken gelen) mesajları yanıtlama
                continue
            try:
                b.isle(m)
            except Exception as e:
                log("isle hatası " + type(e).__name__ + " " + str(e)[:150])
        if r.get("result"):
            st = M.load_json(STATE, {}); st["offset"] = offset; M.save_json(STATE, st)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
