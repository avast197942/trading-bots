# -*- coding: utf-8 -*-
"""Çevrimdışı testler: General/Haberler yönlendirmesi, etiket konumu, ABD 10Y.  python -m unittest testler.test_general_us10y
Telegram'a ve ağa çıkmaz."""
import ast, json, os, sys, tempfile, unittest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["MASA_HOME"] = tempfile.mkdtemp()
os.environ.update(FOREXBOT_KANAL_ID="-1001234567890", KONU_HABERLER_ID="10", KONU_ISLEM_ANALIZI_ID="20", KONU_SOHBET_ID="30")
os.environ.pop("KONU_GENERAL_KOPYA", None)
import telegram_konular as TK
import us10y as U
import ekonomik_takvim as EK

GRUP = "-1001234567890"


class Hedefler(unittest.TestCase):
    def test_rutin_analiz_islem_ve_general(self):
        h = TK.gonderim_hedefleri(GRUP, "levels", None)
        self.assertEqual(len(h), 2)
        self.assertEqual(h[0]["message_thread_id"], "20")
        self.assertEqual(h[1], {})                       # General = konusuz

    def test_haber_yalniz_haberler(self):
        h = TK.gonderim_hedefleri(GRUP, "levels", "haberler")
        self.assertEqual(h, [{"message_thread_id": "10"}])

    def test_haber_betigi_adiyla(self):
        eski = sys.argv
        sys.argv = ["masa_news.py"]
        try:
            self.assertEqual(TK.gonderim_hedefleri(GRUP, "levels", None), [{"message_thread_id": "10"}])
        finally:
            sys.argv = eski

    def test_baska_sohbet_dokunulmaz(self):
        self.assertIsNone(TK.gonderim_hedefleri("-100999", "main", None))
        self.assertIsNone(TK.gonderim_hedefleri(GRUP, "main", None))

    def test_general_kopya_kapatilabilir(self):
        os.environ["KONU_GENERAL_KOPYA"] = "0"
        try:
            self.assertEqual(len(TK.gonderim_hedefleri(GRUP, "levels", None)), 1)
        finally:
            del os.environ["KONU_GENERAL_KOPYA"]

    def test_haber_konusu_yoksa_gonderme(self):
        os.environ["KONU_HABERLER_ID"] = ""
        d = os.path.join(os.environ["MASA_HOME"], "state", "konular.json")
        eski = TK.DOSYA
        TK.DOSYA = d
        try:
            os.makedirs(os.path.dirname(d), exist_ok=True)
            json.dump({"chat": int(GRUP), "konular": {"islem_analizi": 20, "sohbet": 30}}, open(d, "w"))
            self.assertEqual(TK.gonderim_hedefleri(GRUP, "levels", "haberler"), [])
        finally:
            os.environ["KONU_HABERLER_ID"] = "10"
            TK.DOSYA = eski
            if os.path.exists(d):
                os.remove(d)


class EtiketKonumu(unittest.TestCase):
    EV = EK.parse_ff_json(open(os.path.join(KOK, "testler", "veri", "ff_thisweek_ornek.json"), "rb").read())[0]

    def setUp(self):
        self.o = EK.olaylar_al
        EK.olaylar_al = lambda *a, **k: (self.EV, "test")

    def tearDown(self):
        EK.olaylar_al = self.o

    def ek(self, s):
        from datetime import datetime
        return EK.ekle("Analiz metni", simdi=datetime.fromisoformat(s))

    def test_uc_yildiz_uste(self):
        self.assertTrue(self.ek("2026-12-09T09:00").startswith("⭐⭐⭐"))
        self.assertTrue(self.ek("2026-12-09T19:00").startswith("⏳"))
        self.assertTrue(self.ek("2026-12-09T21:00").startswith("⚠️"))

    def test_normal_ve_iki_yildiz_sonda(self):
        self.assertTrue(self.ek("2026-12-12T10:00").endswith("✅ Normal işlem günü"))
        self.assertTrue(self.ek("2026-12-08T10:00").endswith("⭐⭐ 2 yıldız veri günü"))
        self.assertTrue(self.ek("2026-12-09T23:00").startswith("Analiz metni"))   # veri açıklandı -> sonda


def yahoo(son, onceki_kapanis, gun_son="2026-12-08", gun_onceki="2026-12-07"):
    from datetime import datetime, timezone
    t = lambda g: int(datetime.fromisoformat(g + "T14:00:00+00:00").timestamp())
    return {"chart": {"result": [{"meta": {"regularMarketPrice": son, "regularMarketTime": t(gun_son)},
                                  "timestamp": [t(gun_onceki), t(gun_son)],
                                  "indicators": {"quote": [{"close": [onceki_kapanis, son]}]}}]}}


class US10Y(unittest.TestCase):
    def test_yukselen(self):
        v = U.hesapla(yahoo(4.98, 4.95))
        self.assertEqual(v["bp"], 3.0)
        s = U.satir(v)
        self.assertTrue(s.startswith("ABD 10Y: %4,98 (günlük +3 bp)"), s)
        self.assertIn("para dolara/tahvile", s)
        self.assertIn("negatif", s)

    def test_dusen(self):
        s = U.satir(U.hesapla(yahoo(4.90, 4.95)))
        self.assertIn("(günlük −5 bp)", s)
        self.assertIn("pozitif", s)

    def test_yatay(self):
        self.assertIn("yatay", U.satir(U.hesapla(yahoo(4.95, 4.95))))

    def test_veri_yok(self):
        self.assertEqual(U.satir(None), "ABD 10Y: veri yok")
        self.assertIsNone(U.hesapla({"bozuk": 1}))

    def test_ag_hatasi_uydurmaz(self):
        def kotu(url, timeout=15):
            raise OSError("ağ")
        self.assertIsNone(U.veri_al(getir=kotu, yol=os.path.join(tempfile.mkdtemp(), "y.json")))

    def test_ekle_tekrar_etmez(self):
        s = U.ekle("Analiz", veri={"getiri": 4.9, "bp": 2})
        self.assertEqual(U.ekle(s, veri={"getiri": 4.9, "bp": 2}), s)
        self.assertEqual(s.count("ABD 10Y:"), 1)


class Yamalar(unittest.TestCase):
    def test_masalib_yamasi(self):
        import yama_konular as Y
        p = os.path.join(KOK, "..", "pc-yedek", "masa", "masa_lib.py")
        s = open(p, encoding="utf-8").read()
        y, d = Y.yama_masa_lib_tam(s)
        self.assertIsNotNone(y, d)
        ast.parse(y)
        self.assertIn("_hedefler", y)
        self.assertIn("import us10y", y)
        y2, _ = Y.yama_masa_lib_tam(y)
        self.assertEqual(y2, y)

    def test_ek_yamalar(self):
        import ek_yama as E
        for ad, fn in (("ek_ortak.py", E.yama_foto), ("masa_tutarlilik.py", E.yama_tutarlilik)):
            s = open(os.path.join(KOK, "..", "pc-yedek", "masa", ad), encoding="utf-8").read()
            y, d = fn(s)
            self.assertIsNotNone(y, f"{ad}: {d}")
            compile(y, ad, "exec")
            self.assertEqual(fn(y)[0], y)

    def test_trading_report(self):
        s = open(os.path.join(KOK, "..", "xau-sentiment", "trading_report.py"), encoding="utf-8").read()
        self.assertIn("U10.ekle(text)", s)
        self.assertIn("hedefler.append({})", s)


if __name__ == "__main__":
    unittest.main()
