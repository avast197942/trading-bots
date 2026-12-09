# -*- coding: utf-8 -*-
"""Çevrimdışı testler: python -m unittest testler.test_konular -v   (forexbot klasöründe). Telegram'a hiçbir şey gitmez."""
import io, json, os, sys, tempfile, unittest, urllib.parse, urllib.request

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["MASA_HOME"] = tempfile.mkdtemp()
GRUP, KURUCU, UYE = -1001234567890, 111, 222
os.environ.update(FOREXBOT_KANAL_ID=str(GRUP), FOREXBOT_YETKILI_ID=f"{KURUCU},333", KONU_HABERLER_ID="10",
                  KONU_ISLEM_ANALIZI_ID="20", KONU_SOHBET_ID="30", MASA_DRYRUN="0")
for k in ("KURUCU_ID", "KONU_ANONIM_KURUCU", "KONU_UYE_GUNLUK"):
    os.environ.pop(k, None)
import telegram_konular as TK

FOTO = [{"file_id": "f1"}]


def m(uid=UYE, thread=None, photo=True, chat=GRUP, typ="supergroup", text=None, **kw):
    d = {"message_id": 5, "date": 0, "chat": {"id": chat, "type": typ}, "from": {"id": uid}}
    if thread is not None:
        d.update(message_thread_id=thread, is_topic_message=True)
    if photo:
        d["photo"] = FOTO
    if text:
        d["text"] = text
    d.update(kw)
    return d


class Karar(unittest.TestCase):
    def k(self, msg):
        return TK.decide({"message": msg})

    def test_kurucu_ss_islem_analizi(self):
        r = self.k(m(KURUCU, 20))
        self.assertEqual((r["islem"], r["konu"], r["thread"], r["protect"], r["izin"]), ("analiz", "islem_analizi", 20, True, True))

    def test_uye_ss_islem_analizi(self):
        r = self.k(m(UYE, 20))
        self.assertEqual((r["islem"], r["sil"]), ("yonlendir", True))

    def test_uye_ss_sohbet(self):
        r = self.k(m(UYE, 30))
        self.assertEqual((r["islem"], r["thread"], r["protect"], r["izin"]), ("analiz", 30, False, True))

    def test_ss_genel(self):
        self.assertEqual(self.k(m(UYE))["islem"], "yonlendir")
        r = self.k(m(KURUCU))
        self.assertEqual((r["islem"], r["sil"], r["konu"]), ("yonlendir", False, "genel"))

    def test_metin_haberler(self):
        r = self.k(m(UYE, 10, photo=False, text="merhaba"))
        self.assertEqual((r["islem"], r["konu"], r["thread"]), ("normal", "haberler", 10))

    def test_ozel_sohbet_eski_davranis(self):
        r = self.k(m(UYE, chat=UYE, typ="private"))
        self.assertEqual((r["islem"], r["konu"]), ("normal", None))

    def test_baska_grup(self):
        self.assertIsNone(self.k(m(UYE, 30, chat=-100999))["konu"])

    def test_anonim_yonetici_kurucu_sayilir(self):
        msg = m(1087968824, 20); msg["sender_chat"] = {"id": GRUP}
        self.assertEqual(self.k(msg)["islem"], "analiz")

    def test_kurucu_ss_haberler(self):
        self.assertEqual(self.k(m(KURUCU, 10))["islem"], "yonlendir")

    def test_resme_yanit_analiz_sohbet(self):
        msg = m(UYE, 30, photo=False, text="analiz", reply_to_message={"photo": FOTO, "message_id": 4})
        self.assertEqual(self.k(msg)["islem"], "analiz")

    def test_konu_ayari_yok(self):
        cfg = TK.ayar(); cfg["konular"] = {}; cfg["aktif"] = False
        self.assertEqual(TK.decide({"message": m(UYE, 20)}, cfg)["konu"], None)

    def test_zamanlanmis_gonderim(self):
        self.assertEqual(TK.gonderim_param(GRUP, "levels"), {"message_thread_id": "20", "protect_content": "true"})
        self.assertEqual(TK.gonderim_param(GRUP, "levels", "haberler"), {"message_thread_id": "10"})
        self.assertEqual(TK.gonderim_param(-100999, "main"), {})


class Sahte:   # gerçek dinleyiciyle aynı arayüz: api + yetkili + isle
    def __init__(self):
        self.cagri = []

    def api(self, method, timeout=30, **p):
        self.cagri.append((method, p)); return {"ok": True, "result": {"message_id": 99}}

    def yetkili(self, uid):
        return uid == KURUCU

    def isle(self, msg, kanal_post=False, test_foto=None):
        if not self.yetkili(msg["from"]["id"]):
            return "yetkisiz"
        self.api("sendMessage", chat_id=msg["chat"]["id"], text="ANALIZ", reply_to_message_id=msg["message_id"])
        return "analiz"


TK.sar(Sahte)


class Kanca(unittest.TestCase):
    def setUp(self):
        for f in (TK.UYARI, TK.SAYAC):
            if os.path.exists(f):
                os.remove(f)

    def test_kurucu_islem_korumali(self):
        b = Sahte(); self.assertEqual(b.isle(m(KURUCU, 20)), "analiz")
        meth, p = b.cagri[-1]
        self.assertEqual((meth, p["message_thread_id"], p["protect_content"], p["text"]), ("sendMessage", 20, "true", "ANALIZ"))

    def test_uye_sohbet_korumasiz_ve_yetki(self):
        b = Sahte(); self.assertEqual(b.isle(m(UYE, 30)), "analiz")
        p = b.cagri[-1][1]
        self.assertEqual(p["message_thread_id"], 30); self.assertNotIn("protect_content", p)

    def test_uye_islem_sil_ve_bir_kez_uyar(self):
        b = Sahte(); b.isle(m(UYE, 20)); b.isle(m(UYE, 20))
        yontem = [c[0] for c in b.cagri]
        self.assertEqual(yontem, ["deleteMessage", "sendMessage", "deleteMessage"])   # 2. kez uyarı yok
        self.assertNotIn("ANALIZ", [c[1].get("text") for c in b.cagri])

    def test_ozel_eski(self):
        b = Sahte(); self.assertEqual(b.isle(m(UYE, chat=UYE, typ="private")), "yetkisiz")
        self.assertEqual(b.isle(m(KURUCU, chat=KURUCU, typ="private")), "analiz")
        self.assertNotIn("message_thread_id", b.cagri[-1][1])

    def test_uye_gunluk_sinir(self):
        os.environ["KONU_UYE_GUNLUK"] = "2"
        try:
            b = Sahte(); s = [b.isle(m(UYE, 30)) for _ in range(3)]
            self.assertEqual(s[:2], ["analiz", "analiz"]); self.assertIsNone(s[2])
        finally:
            os.environ.pop("KONU_UYE_GUNLUK")


class GercekDinleyici(unittest.TestCase):
    """grafik_ss_telegram.Bot (yamalı) - analiz fonksiyonları sahte, Telegram istekleri yakalanır."""
    def test_grafik_ss(self):
        try:
            import grafik_ss_telegram as GS
        except Exception as e:
            self.skipTest("bağımlılık yok: " + str(e)); return
        if "telegram_konular" not in open(GS.__file__, encoding="utf-8").read():
            self.skipTest("dosya yamalı değil"); return
        GS.KANAL = GRUP
        istek = []

        class R:
            def __init__(s, b): s.b = b
            def read(s): return s.b

        def sahte_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            if "/file/" in url:
                return R(b"img")
            p = dict(urllib.parse.parse_qsl((req.data or b"").decode()))
            istek.append((url.rsplit("/", 1)[-1], p))
            if url.endswith("getFile"):
                return R(json.dumps({"ok": True, "result": {"file_path": "a.png"}}).encode())
            return R(json.dumps({"ok": True, "result": {"message_id": 7}}).encode())
        eski = urllib.request.urlopen
        urllib.request.urlopen = sahte_urlopen
        GS.K.kontrol_et = lambda *a, **k: (GS.K.AD + "\nGÖVDE", {})
        GS.SB = None; GS.Z = None
        try:
            b = GS.Bot("1:X")
            import time as _t
            b.isle(m(KURUCU, 20) | {"date": int(_t.time())})
            b.isle(m(UYE, 30) | {"date": int(_t.time())})
        finally:
            urllib.request.urlopen = eski
        cevap = [p for meth, p in istek if meth == "sendMessage" and "GÖVDE" in p.get("text", "")]
        self.assertEqual(len(cevap), 2)
        self.assertEqual((cevap[0]["message_thread_id"], cevap[0].get("protect_content")), ("20", "true"))
        self.assertEqual((cevap[1]["message_thread_id"], cevap[1].get("protect_content")), ("30", None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
