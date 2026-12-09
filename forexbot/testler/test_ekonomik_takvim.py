# -*- coding: utf-8 -*-
"""Çevrimdışı testler: python -m unittest testler.test_ekonomik_takvim -v  (forexbot klasöründe). Ağa/Telegram'a çıkmaz."""
import json, os, sys, tempfile, time, unittest
from datetime import datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.environ["MASA_HOME"] = tempfile.mkdtemp()
os.environ.pop("EKO_TAKVIM_KAPALI", None)
import ekonomik_takvim as EK

VERI = os.path.join(KOK, "testler", "veri")
RAW_JSON = open(os.path.join(VERI, "ff_thisweek_ornek.json"), "rb").read()
RAW_XML = open(os.path.join(VERI, "ff_thisweek_ornek.xml"), "rb").read()
RAW_FXM = open(os.path.join(VERI, "fxm_usd_ornek.json"), "rb").read()
EV, KAPSAM = EK.parse_ff_json(RAW_JSON)


def t(s):      # İstanbul saati
    return datetime.fromisoformat(s).replace(tzinfo=EK.TSI).timestamp()


def et(s, **kw):
    return EK.etiket_olaylardan(EV, t(s), **kw)


class Etiket(unittest.TestCase):
    # örnek hafta: 9 Aralık 2026 FOMC (USD) 22:00 İstanbul; 10 Aralık CPI 16:30; 8 Aralık yalnız orta etkili
    def test_uc_yildiz_gun(self):
        r = et("2026-12-09T09:00")
        self.assertTrue(r.startswith("⭐⭐⭐ 3 yıldız veri günü:"), r)
        self.assertIn("22:00", r)

    def test_dort_saat_penceresi(self):
        self.assertTrue(et("2026-12-09T18:30").startswith("⏳ Veri penceresi (4 saat):"))
        self.assertTrue(et("2026-12-09T18:00").startswith("⏳ Veri penceresi (4 saat):"))   # tam 4 saat

    def test_iki_saat_oncesi(self):
        self.assertTrue(et("2026-12-09T20:00").startswith("⚠️ Veri saati öncesi (2 saat):"))
        self.assertTrue(et("2026-12-09T21:59").startswith("⚠️ Veri saati öncesi (2 saat):"))

    def test_veri_aciklandi(self):
        # 22:30 basın toplantısı da yüksek etkili: 22:10'da sıradaki olay 20 dk sonra
        self.assertTrue(et("2026-12-09T22:10").startswith("⚠️"))
        r = et("2026-12-09T23:00")
        self.assertTrue(r.startswith("✅ Veri açıklandı (22:30):"), r)

    def test_ertesi_gun_pencere_gece_yarisini_asar(self):
        self.assertTrue(et("2026-12-10T14:45").startswith("⚠️"))      # CPI 16:30
        self.assertTrue(et("2026-12-10T12:30").startswith("⏳"))

    def test_iki_yildiz(self):
        self.assertEqual(et("2026-12-08T10:00"), "⭐⭐ 2 yıldız veri günü")

    def test_normal_gun(self):
        self.assertEqual(et("2026-12-12T10:00"), "✅ Normal işlem günü")      # cumartesi

    def test_para_filtresi(self):
        # yalnız EUR: FOMC günü artık veri günü değil
        r = EK.etiket_olaylardan(EV, t("2026-12-09T09:00"), ("EUR",))
        self.assertFalse(r.startswith("⭐⭐⭐"), r)

    def test_ayni_saat_olaylari_kisa_yazilir(self):
        r = et("2026-12-09T09:00")
        self.assertIn("+", r)
        self.assertLess(len(r), 140)


class Kaynaklar(unittest.TestCase):
    def yol(self):
        return os.path.join(tempfile.mkdtemp(), "onb.json")

    def test_json_kapsam(self):
        self.assertLess(KAPSAM[0], t("2026-12-09T09:00") < KAPSAM[1] and KAPSAM[1])
        self.assertTrue(KAPSAM[0] <= t("2026-12-12T12:00") < KAPSAM[1])
        self.assertFalse(t("2026-12-14T12:00") < KAPSAM[1])

    def test_xml_ayni_olaylar(self):
        ev, _ = EK.parse_ff_xml(RAW_XML)
        hi = lambda L: sorted((round(e["t"]), e["baslik"]) for e in L if e["etki"] == "High" and e["para"] == "USD")
        self.assertEqual(hi(ev), hi(EV))

    def test_fxm_yedegi(self):
        ev, k = EK.parse_fxm(RAW_FXM)
        self.assertIsNone(k)
        self.assertGreater(len(ev), 0)
        self.assertTrue(all(e["para"] == "USD" for e in ev))

    def test_yedege_dusme_ve_onbellek(self):
        yol, cagri = self.yol(), []

        def getir(url, timeout=20):
            cagri.append(url)
            if url == EK.FF_JSON:
                raise OSError("429")
            if url == EK.FF_XML:
                return RAW_XML
            raise AssertionError(url)
        ev, kay = EK.olaylar_al(t("2026-12-09T09:00"), yol=yol, getir=getir)
        self.assertEqual(kay, "ff_xml")
        n = len(cagri)
        ev2, _ = EK.olaylar_al(t("2026-12-09T09:05"), yol=yol, getir=getir)      # taze önbellek: ağ yok
        self.assertEqual(len(cagri), n)
        self.assertEqual(len(ev2), len(ev))

    def test_hepsi_basarisiz_takvim_alinamadi(self):
        def getir(url, timeout=20):
            raise OSError("ağ yok")
        yol = self.yol()
        ev, _ = EK.olaylar_al(t("2026-12-09T09:00"), yol=yol, getir=getir)
        self.assertIsNone(ev)
        o = EK.olaylar_al
        EK.olaylar_al = lambda *a, **k: (None, None)
        try:
            self.assertIn("Takvim alınamadı", EK.etiket(t("2026-12-09T09:00")))
        finally:
            EK.olaylar_al = o

    def test_basarisiz_cekimden_sonra_10dk_tekrar_denemez(self):
        yol, n = self.yol(), []

        def getir(url, timeout=20):
            n.append(url); raise OSError("x")
        EK.olaylar_al(t("2026-12-09T09:00"), yol=yol, getir=getir)
        k = len(n)
        EK.olaylar_al(t("2026-12-09T09:01"), yol=yol, getir=getir)
        self.assertEqual(len(n), k)

    def test_eski_onbellek_24_saate_kadar_kabul(self):
        yol = self.yol()
        json.dump({"cekildi": time.time() - 5 * 3600, "denendi": 0, "kaynak": "ff_json", "olaylar": EV, "kapsam": KAPSAM}, open(yol, "w"))

        def getir(url, timeout=20):
            raise OSError("x")
        ev, kay = EK.olaylar_al(t("2026-12-09T09:00"), yol=yol, getir=getir)
        self.assertEqual(kay, "ff_json")

    def test_bayat_hafta_kapsami_disinda_olay_uydurmaz(self):
        yol = self.yol()
        json.dump({"cekildi": time.time(), "denendi": 0, "kaynak": "ff_json", "olaylar": EV, "kapsam": KAPSAM}, open(yol, "w"))

        def getir(url, timeout=20):
            raise OSError("x")
        ev, _ = EK.olaylar_al(t("2026-12-15T09:00"), yol=yol, getir=getir)    # başka hafta
        self.assertIsNone(ev)


class Ekle(unittest.TestCase):
    def test_ekle_ve_tekrar_eklemez(self):
        o = EK.olaylar_al
        EK.olaylar_al = lambda *a, **k: (EV, "test")
        try:
            s = EK.ekle("Rapor metni", simdi=datetime.fromisoformat("2026-12-09T09:00"))
            self.assertTrue(s.startswith("⭐⭐⭐ 3 yıldız veri günü:"), s)
            self.assertTrue(s.endswith("Rapor metni"))
            self.assertEqual(EK.ekle(s, simdi=datetime.fromisoformat("2026-12-09T09:00")), s)
        finally:
            EK.olaylar_al = o

    def test_kapali(self):
        os.environ["EKO_TAKVIM_KAPALI"] = "1"
        try:
            self.assertEqual(EK.ekle("x"), "x")
        finally:
            del os.environ["EKO_TAKVIM_KAPALI"]

    def test_hata_metni_bozmaz(self):
        self.assertEqual(EK.ekle(None), None)


class Baglanti(unittest.TestCase):
    def test_dinleyici_gonder_sarmali(self):
        import telegram_konular as TK
        o = EK.olaylar_al
        EK.olaylar_al = lambda *a, **k: (None, None)      # "takvim alınamadı" etiketi de bir etikettir
        gidenler = []

        class Bot:
            def api(self, method, timeout=30, **p):
                return {"ok": True}

            def gonder(self, chat, metin, reply_to=None):
                gidenler.append(metin)
        try:
            TK.sar(Bot)
            Bot().gonder(1, "Kısa not")                       # çok kısa servis notu: etiketsiz
            Bot().gonder(1, "Analiz " * 30, 5)
            Bot().gonder(1, "Analiz " * 30)
        finally:
            EK.olaylar_al = o
        self.assertEqual(gidenler[0], "Kısa not")
        self.assertTrue(all("(veri günü bilinmiyor)" in g for g in gidenler[1:]))
        self.assertEqual(gidenler[1].count("📅"), 1)

    def test_masa_lib_yamasi(self):
        import ast, yama_konular as Y
        s = open(os.path.join(KOK, "masa_lib.py"), encoding="utf-8").read()
        yeni, d = Y.yama_takvim_tg(s)
        self.assertIsNotNone(yeni, d)
        ast.parse(yeni)
        self.assertEqual(yeni.count("import ekonomik_takvim"), 1)
        self.assertEqual(Y.yama_takvim_tg(yeni)[0], yeni)            # tekrar çalıştırınca değişmez
        self.assertLess(yeni.index("import ekonomik_takvim"), yeni.index("if note and NOTE"))

    def test_trading_report_baglantisi(self):
        s = open(os.path.join(KOK, "..", "xau-sentiment", "trading_report.py"), encoding="utf-8").read()
        self.assertIn("EK.ekle(text)", s)
        self.assertIn("EK.ekle(cap)", s)


if __name__ == "__main__":
    unittest.main()
