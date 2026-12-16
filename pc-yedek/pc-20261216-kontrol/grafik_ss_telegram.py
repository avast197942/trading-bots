"""📊 Grafik SS Analiz Botu - Telegram dinleyici (26.11.2026; t209u/t210u). Uzun yoklama / getUpdates; yalnızca standart kütüphane; Grok kotası 0.
Bot: TELEGRAM_BOT_TOKEN (@avast1979bot = ForexBot (levels2) yayın botu, ForexBot grubunda yönetici). Bu token ile getUpdates çağıran BAŞKA süreç YOK
(masa_lib/akis yalnızca sendMessage/sendPhoto yapar; webhook yok - 26.11.2026 kontrol edildi). İşlem Kontrol
(@Forexbizimisimizbot) botundan tamamen ayrı token -> çakışma/409 yok, onun akışı değişmez.
Çalışma:
  - ForexBot grubu (-1004294339593, birincil): yetkili (Mehmet Bey / ayar 'yetkili' / grup yöneticisi) grafik resmi atınca, başlık şart değil.
    Başlığa ufuk yazın: '2h' -> 30m grafikle, '4h' -> 4h, '1D' -> günlük. Yanıt aynı gruba, resme yanıt (reply) olarak.
  - Özel sohbet (yedek): Mehmet Bey bota resim gönderir, aynı analiz özelden döner.
  - Bir resme yanıt olarak '/analiz' veya 'analiz' yazmak da tetikler.
Analiz: islem_kontrol.kontrol_et (görsel okuma + günlük teknik) + grafik_tf.blok (seçilen TF: yapı/BOS-CHoCH, mum, EMA/RSI/MACD/ATR, D/R,
likidite havuzları, plan) + akis_islem.ek_blok (para akışı, iğne, plan, %1 risk, 3★/MB takvim, faiz, güven). Emir YOK.
Kullanım: grafik_ss_telegram.py                 (dinler)
          grafik_ss_telegram.py --test-foto resim.png [--not "4h"]   (kuru çalıştırma; Telegram'a hiçbir şey göndermez)"""
import json, os, re, socket, sys, time, urllib.parse, urllib.request
import masa_lib as M
import akis_lib as A
import islem_kontrol as K
import islem_kontrol_telegram as IKT
import grafik_tf as G
try:
    import akis_islem as E
except Exception:
    E = None
try:
    import sentiment_blok as SB       # XAUUSD / NAS100 sentiment eki (yoksa SS aynen çalışır)
except Exception:
    SB = None
try:
    import sentiment_zonlar as Z      # OANDA Position Book SS'inden zon okuma
except Exception:
    Z = None

KANAL = -1004294339593          # ForexBot (levels2) süper grubu
MEHMET = 680205596
LOG = "grafik_ss"
STATE = os.path.join(M.STATE_DIR, "grafik_ss_tg.json")
GECMIS = os.path.join(M.STATE_DIR, "grafik_ss_gecmis.jsonl")
IZIN = os.path.join(M.STATE_DIR, "islem_izinli.txt")
KILIT_PORT = 47233
GUNLUK_LIMIT = 60
AD = "📊 Grafik Analiz"
YARDIM = (f"{AD}\nGrafik ekran görüntüsünü (parite, emtia, endeks, kripto - sınır yok) bu gruba ya da bana özelden gönderin.\n"
          "Başlığa ufku yazın: 2h → 30m grafikle, 4h → 4 saatlik, 1D → günlük. Yorumunuzu (ör. 'long düşünüyorum 4h') da yazabilirsiniz.\n"
          "Çıktı: para akışı, günlük destek/direnç, PA (yapı, BOS/CHoCH, mum), EMA/RSI/MACD/ATR, likidite havuzları, muhtemel iğne seviyeleri, "
          "takvim/faiz ve yön-giriş-SL-TP-R:R. Fiyatlar gerçek veriden hesaplanır. Emir gönderilmez.")


def log(m):
    M.log(M.redact(m), LOG)


def hb(ok=True, note=""):
    A.heartbeat("grafik_ss", ok, note)


class Bot(IKT.Bot):
    def __init__(self, token, dry=False):
        super().__init__(token, dry)
        self._adm = {}

    def yetkili(self, uid):
        if uid is None:
            return False
        if uid == MEHMET or uid in (A.ayar().get("yetkili") or []):
            return True
        try:
            for s in open(IZIN, encoding="utf-8"):
                if s.split("#")[0].strip() == str(uid):
                    return True
        except Exception:
            pass
        c = self._adm.get(uid)
        if c and time.time() - c[0] < 600:
            return c[1]
        r = self.api("getChatMember", chat_id=KANAL, user_id=uid)
        ok = bool(r.get("ok")) and (r.get("result") or {}).get("status") in ("creator", "administrator")
        self._adm[uid] = (time.time(), ok)
        return ok

    @staticmethod
    def foto_of(msg):
        for kaynak in (msg, msg.get("reply_to_message") or {}):
            if kaynak.get("photo"):
                return kaynak["photo"][-1]["file_id"], kaynak
            d = kaynak.get("document")
            if d and str(d.get("mime_type", "")).startswith("image/"):
                return d["file_id"], kaynak
        return None, None

    def isle(self, msg, kanal_post=False, test_foto=None):
        ch = msg["chat"]; chat = ch["id"]; mid = msg.get("message_id")
        frm = msg.get("from") or {}; uid = frm.get("id")
        metin = (msg.get("caption") or msg.get("text") or "").strip()
        if not test_foto:
            ozel = ch.get("type") == "private"
            if not ozel and chat != KANAL:
                return                                   # yalnızca ForexBot grubu + özel sohbet
            anonim_admin = (msg.get("sender_chat") or {}).get("id") == KANAL
            if frm.get("is_bot") and not anonim_admin:
                return
            low = metin.lower()
            if re.match(r"^/(start|yardim|yardım|help)\b", low):
                if ozel or kanal_post or anonim_admin or self.yetkili(uid):
                    self.gonder(chat, YARDIM, mid)
                return
            foto_id, kaynak = self.foto_of(msg)
            if not foto_id:
                return
            if kaynak is not msg and not re.search(r"\banaliz\b|/analiz", low):
                return                                   # başka resme yanıt: yalnızca 'analiz' ile
            if not (kanal_post or anonim_admin or self.yetkili(uid)):
                if ozel:
                    self.gonder(chat, f"{AD}\nBu bot yalnızca yetkili kullanıcılara hizmet verir.", mid)
                log(f"yetkisiz istek yok sayıldı (kullanıcı {uid}, sohbet {chat})")
                return
            if kaynak is not msg and not (kaynak.get("caption") or "").strip() == "":
                metin = (kaynak.get("caption") or "") + " " + metin
        st = M.load_json(STATE, {}); gun = f"{M.now():%Y-%m-%d}"
        if st.get("gun") != gun:
            st["gun"], st["sayi"] = gun, 0
        if st.get("sayi", 0) >= GUNLUK_LIMIT and not test_foto:
            self.gonder(chat, f"{AD}\nBugünkü ücretsiz analiz sınırına ({GUNLUK_LIMIT}) ulaşıldı.", mid); return
        st["sayi"] = st.get("sayi", 0) + 1; M.save_json(STATE, st)
        ack = None
        if not self.dry:
            self.api("sendChatAction", chat_id=chat, action="typing")
            r = self.api("sendMessage", chat_id=chat, text=f"{AD}: ⏳ grafik okunuyor, gerçek veriler çekiliyor (30-90 sn)…",
                         reply_to_message_id=mid, allow_sending_without_reply="true")
            ack = (r.get("result") or {}).get("message_id") if r.get("ok") else None
        png = None                                       # EK 27.11.2026
        t0 = time.time()
        try:
            if test_foto:
                img = open(test_foto, "rb").read(); mime = "image/png" if test_foto.lower().endswith(".png") else "image/jpeg"
            else:
                img, mime = self.indir(foto_id)
            yorum = re.sub(r"@\w+bot\b|/analiz\b", "", metin or "", flags=re.I).strip()
            kitap = Z.kitap_cevabi(img, mime, yorum, log) if Z else None   # 'oanda' notlu Position Book SS'i -> zon kaydı
            if kitap:
                cevap, ozet = f"{AD}\n{kitap}", {}
                try:
                    kc = Z.canon(*re.findall(r"güncellendi: (\w+)", kitap))
                    blk = SB.blok_for(kc, kc) if SB and kc else ""
                    cevap = cevap + ("\n" + blk if blk else "")
                except Exception:
                    pass
            else:
                cevap, ozet = K.kontrol_et(img, mime, yorum, None, log=log)
            tk = ozet.get("sembol")
            if tk:
                sym = (E.MAP.get(tk) if E else None) or re.sub(r"[^A-Z0-9]", "", tk.upper())[:10] or "X"
                try:
                    cevap = cevap.rstrip() + "\n" + G.blok(tk, sym, ozet.get("isl") or {}, yorum, log=log)
                except Exception as e:
                    log("TF bloğu hatası " + type(e).__name__ + " " + str(e)[:120])
                    cevap += "\n\n⏱ Zaman dilimi analizi yapılamadı (" + type(e).__name__ + ")."
                if E:
                    try:
                        ek = E.ek_blok(ozet, log=log)
                        if ek:
                            if "3★/faiz kararı" not in ek and "sinyal yasağı" not in ek:
                                ek = ek.replace("\nFaiz:", "\nTakvim: 24 saat içinde bu enstrümanı etkileyen 3★ veri / MB kararı yok (FF ortak önbellek).\nFaiz:", 1)
                            cevap = cevap.rstrip() + "\n" + ek
                    except Exception as e:
                        log("akış eki hatası " + type(e).__name__ + " " + str(e)[:120])
                        cevap += "\n\n🌊 Para akışı / temel analiz eki alınamadı (" + type(e).__name__ + ")."
                try:                                     # EK 27.11.2026: kontrol listesi + senaryolar + olay riski + COT + yoğunlaşma (+PNG)
                    import senaryo_lib as SL
                    ek2, png = SL.ss_ek(tk, sym, ozet.get("isl") or {}, yorum, log=log,
                                        png_yol=os.path.join(M.STATE_DIR, "yogunlasma", f"ss_{sym}.png"))
                    if ek2:
                        cevap = cevap.rstrip() + "\n" + ek2
                except Exception as e:
                    log("senaryo eki hatası " + type(e).__name__ + " " + str(e)[:120])
            if SB and tk:   # yalnızca XAUUSD / NAS100: sentiment bloğu; diğer enstrümanlar '' -> değişmez
                try:
                    blk = SB.blok_for(tk, sym)
                    if blk:
                        cevap = cevap.rstrip() + "\n" + blk
                except Exception as e:
                    log("sentiment bloğu hatası " + type(e).__name__)
            cevap = cevap.replace(K.AD, AD, 1)
            if yorum:
                cevap = f"Yorumunuz: “{yorum[:200]}”\n" + cevap
            hb(True, f"son analiz {tk or 'enstrüman okunamadı'} {time.time() - t0:.0f} sn")
        except Exception as e:
            log("işleme hatası: " + type(e).__name__ + " " + str(e)[:150])
            cevap, ozet = f"{AD}\nAnaliz sırasında hata oluştu ({M.redact(type(e).__name__)}). Biraz sonra tekrar deneyin.", {}
        if ack:
            self.api("deleteMessage", chat_id=chat, message_id=ack)
        self.gonder(chat, cevap, mid)
        if png:                                          # EK 27.11.2026: yoğunlaşma grafiği aynı sohbete, analize yanıt
            try:
                import ek_ortak as EO
                EO.foto_gonder(png, f"{AD}: {sym} long/short yoğunlaşma (kırmızı=long, yeşil=short, gri=masa iğne bölgesi)",
                               reply_to=mid, chat=chat, token=self.tok, dry=self.dry)
            except Exception as e:
                log("yoğunlaşma grafiği gönderilemedi " + type(e).__name__)
        try:
            with open(GECMIS, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": M.now().isoformat(timespec="seconds"), "chat": chat, "user": uid, "dry": bool(self.dry),
                                    "ozet": ozet}, ensure_ascii=False, default=str) + "\n")
        except Exception:
            pass
        log(f"analiz yanıtlandı (sohbet {chat}, {len(cevap)} karakter, {time.time() - t0:.0f} sn)")


try:   # konu (forum topic) yönlendirmesi - telegram_konular.py; konu ayarı yoksa hiçbir şey değişmez
    import telegram_konular as _TK
    _TK.sar(Bot)
except Exception:
    pass

try:   # EK 16.12.2026: Setup Tarayıcı konusu (14965) /kontrol -> setup_tarayici\setup_kontrol_kanca.py; hata olursa eski davranış
    sys.path.append(os.path.join(os.path.expanduser("~"), "kaya", "setup_tarayici"))
    import setup_kontrol_kanca as _SKK
    _SKK.kur(Bot)
except Exception:
    pass


def kilit():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", KILIT_PORT))
    except OSError:
        return None
    return s


def main(argv):
    if "--test-foto" in argv:
        yol = argv[argv.index("--test-foto") + 1]
        notu = argv[argv.index("--not") + 1] if "--not" in argv else ""
        b = Bot("", dry=True)
        b.isle({"chat": {"id": KANAL, "type": "supergroup"}, "message_id": 1, "from": {"id": MEHMET}, "caption": notu}, test_foto=yol)
        return 0
    tok = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not tok:
        log("TELEGRAM_BOT_TOKEN yok; çıkılıyor"); hb(False, "token yok"); return 2
    k = kilit()
    if k is None:
        log("başka bir dinleyici zaten çalışıyor; çıkılıyor"); return 5
    b = Bot(tok)
    me = b.api("getMe")
    if not me.get("ok"):
        log(f"getMe başarısız ({me.get('error_code')}); çıkılıyor"); hb(False, "getMe başarısız"); return 3
    b.me = me["result"]
    log(f"dinleyici başladı: @{b.me.get('username')} (ForexBot grubu + özel sohbet)")
    hb(True, "dinleyici başladı")
    st = M.load_json(STATE, {})
    offset = st.get("offset")
    hata, son_hb = 0, time.time()
    while True:
        body = {"timeout": 50, "allowed_updates": json.dumps(["message", "channel_post"])}
        if offset:
            body["offset"] = offset
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{b.tok}/getUpdates", data=urllib.parse.urlencode(body).encode())
            r = json.loads(urllib.request.urlopen(req, timeout=70).read().decode())
        except urllib.error.HTTPError as e:
            kod = e.code
            log(f"getUpdates HTTP {kod}")
            hb(kod not in (401, 404, 409), f"getUpdates HTTP {kod}" + (" (başka dinleyici aynı token'ı kullanıyor)" if kod == 409 else ""))
            time.sleep(60 if kod == 409 else 300 if kod in (401, 404) else 15); continue
        except Exception as e:
            hata += 1
            if hata in (1, 5, 20):
                log("getUpdates ağ hatası " + type(e).__name__)
            if hata >= 20:
                hb(False, "Telegram'a ulaşılamıyor")
            time.sleep(min(60, 5 * hata)); continue
        hata = 0
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            kp = "channel_post" in u
            m = u.get("message") or u.get("channel_post")
            if not m:
                continue
            if time.time() - m.get("date", 0) > 1200:      # kapalıyken gelen eski mesajlar yanıtlanmaz
                continue
            try:
                b.isle(m, kanal_post=kp)
            except Exception as e:
                log("isle hatası " + type(e).__name__ + " " + str(e)[:150])
        if r.get("result"):
            st = M.load_json(STATE, {}); st["offset"] = offset; M.save_json(STATE, st)
        if time.time() - son_hb > 300:
            hb(True, "dinliyor"); son_hb = time.time()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
