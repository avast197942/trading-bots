# -*- coding: utf-8 -*-
"""anlik_veri_izle.py birim testleri (ağ yok, Telegram yok)."""
import os
import sys
import tempfile
import time
import unittest
from datetime import date, datetime
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import anlik_veri_izle as av  # noqa: E402

GUN = date(2026, 12, 23)
T1630 = datetime(2026, 12, 23, 16, 30, tzinfo=av.TSI).timestamp()


def olay(ad, ts=T1630, saat="16:30", yildiz=3, ger="", bek="0.2%", onc="0.3%", para="USD"):
    return {"ts": ts, "saat_tsi": saat, "para": para, "ad": ad, "yildiz": yildiz, "onceki": onc,
            "gerceklesen": ger, "beklentiler": {"FXStreet": bek}, "majormu": para in ("USD", "EUR")}


class Saat:
    def __init__(self, t):
        self.t = t

    def simdi(self):
        return self.t

    def uyu(self, s):
        self.t += s


class TestPencere(unittest.TestCase):
    def test_tetik_1dk_once_ve_erken(self):
        o = [olay("Core PCE Price Index m/m")]
        self.assertFalse(av.izleme_gerekli(T1630 - 200, o))
        self.assertTrue(av.izleme_gerekli(T1630 - 120, o))   # 1 dk'lık görev T-2 dk'da yakalar
        self.assertTrue(av.izleme_gerekli(T1630 - 60, o))
        self.assertTrue(av.izleme_gerekli(T1630 + 30, o))
        self.assertTrue(av.izleme_gerekli(T1630 + 400, [olay("x", ger="0.2%")]))   # bildirilmemişse kısa kontrol
        self.assertFalse(av.izleme_gerekli(T1630 + 1900, o))
        self.assertTrue(av.izleme_gerekli(T1630 + 400, o))    # geç gerçekleşen için son şans


class TestParalel(unittest.TestCase):
    def test_yavas_kaynak_hizlilari_bekletmez(self):
        def hizli(g):
            return []

        def yavas(g):
            time.sleep(5)
            return []

        t0 = time.time()
        r = av.hizli_takvim(GUN, kaynaklar=[("A", hizli), ("B", yavas), ("C", hizli)], zaman_asimi=1)
        sure = time.time() - t0
        self.assertLess(sure, 2.5)
        self.assertEqual(r["durum"]["B"], "zaman aşımı")
        self.assertEqual(r["durum"]["A"], "ok")

    def test_hata_veren_kaynak(self):
        def patlak(g):
            raise TimeoutError("x")
        r = av.hizli_takvim(GUN, kaynaklar=[("A", patlak)], zaman_asimi=2)
        self.assertTrue(r["durum"]["A"].startswith("hata"))


class TestBicim(unittest.TestCase):
    def test_mesaj(self):
        g = [olay("Core PCE Price Index m/m", ger="0.2%"),
             olay("Durable Goods Orders", ger="-1.6%", bek="-0.6%", onc="0.2%")]
        m = av.anlik_mesaj(g, {"DXY": None, "US10Y": None, "XAUUSD": None, "US100": None},
                           datetime.fromtimestamp(T1630 + 40, av.TSI))
        self.assertIn("⚡ ANLIK VERİ — 2 veri (★★★) | 16:30 TSİ", m)
        self.assertIn("• Gerçekleşen: 0.2% | Beklenen: 0.2% | Önceki: 0.3%", m)
        self.assertIn("➖ PARALEL", m)
        self.assertIn("🔻 Beklentinin ALTINDA", m)
        self.assertIn("DXY: veri yok", m)
        self.assertIn("US10Y", m)
        self.assertIn("Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır.", m)
        self.assertIn("0 dk 40 sn sonra", m)

    def test_tek_veri_ustu(self):
        m = av.anlik_mesaj([olay("Personal Spending", ger="0.4%", bek="0.3%")], {}, datetime.fromtimestamp(T1630 + 20, av.TSI))
        self.assertIn("⚡ ANLIK VERİ — USD Personal Spending (★★★) | 16:30 TSİ", m)
        self.assertIn("🔺 Beklentinin ÜZERİNDE", m)

    def test_cad_yuvarlama_paralel(self):
        o = olay("GDP m/m", ger="0.2%", para="CAD")
        o["beklentiler"] = {"FXStreet": "0.2%", "Myfxbook": "0.1%"}
        self.assertEqual(av.surpriz_hesapla(o)["yon"], "paralel")

    def test_tekrar_ayiklama(self):
        g = [olay("Final GDP q/q", ger="4.3%", bek="4.3%", onc="4.3%"),
             olay("Gross Domestic Product Annualized", ger="4.3%", bek="4.3%", onc="4.3%", yildiz=2),
             olay("Final GDP Price Index q/q", ger="2.0%", bek="1.9%", onc="1.9%", yildiz=2)]
        adlar = [o["ad"] for o in av.tekrarlari_ayikla(g)]
        self.assertEqual(len(adlar), 2)
        self.assertIn("Final GDP Price Index q/q", adlar)


class TestDongu(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(av, "_klasor", return_value=self.tmp.name)
        self.p.start()
        self.yayinlar = []
        self.q = mock.patch.object(av, "_yayinla", side_effect=lambda m, c, e: self.yayinlar.append((e, m)))
        self.q.start()

    def tearDown(self):
        self.p.stop()
        self.q.stop()
        self.tmp.cleanup()

    def _takvim(self, saat, gelis):
        def fn(gun):
            simdi = saat.simdi()
            return {"olaylar": [olay(ad, ger=(g if simdi >= T1630 + gelis else "")) for ad, g in
                                [("Core PCE Price Index m/m", "0.2%"), ("Durable Goods Orders", "-1.6%")]],
                    "durum": {}, "ham": {}}
        return fn

    def test_aciklaninca_hemen_yayin_ve_tekrar_yok(self):
        s = Saat(T1630 - 130)
        r = av.izle(GUN, False, simdi_fn=s.simdi, uyu=s.uyu, takvim_fn=self._takvim(s, 25),
                    tepki_fn=lambda T: {}, log=lambda m: None)
        self.assertEqual(r["yayin"], 1)
        self.assertLessEqual(s.t - T1630, 60)          # açıklamadan en geç 1 dk sonra
        self.assertGreaterEqual(s.t, T1630 + 25)
        self.assertEqual(len([y for y in self.yayinlar if y[0].startswith("anlık")]), 1)
        self.assertIn("2 veri", self.yayinlar[0][1])
        # ikinci tetik: aynı veri tekrar yayınlanmaz
        s2 = Saat(T1630 + 120)
        r2 = av.izle(GUN, False, simdi_fn=s2.simdi, uyu=s2.uyu, takvim_fn=self._takvim(s2, 25),
                     tepki_fn=lambda T: {}, log=lambda m: None)
        self.assertEqual(r2["yayin"], 0)
        self.assertEqual(len(self.yayinlar), 1)

    def test_izleme_T_eksi_60_oncesi_yoklamaz(self):
        s = Saat(T1630 - 140)
        cagri = []
        tk = self._takvim(s, 30)

        def fn(gun):
            cagri.append(s.simdi())
            return tk(gun)
        av.izle(GUN, False, simdi_fn=s.simdi, uyu=s.uyu, takvim_fn=fn, tepki_fn=lambda T: {}, log=lambda m: None)
        self.assertTrue(cagri)

    def test_gecikme_notu_bir_kez_sonra_gec_gelen_yayin(self):
        s = Saat(T1630 - 60)
        r = av.izle(GUN, False, simdi_fn=s.simdi, uyu=s.uyu, takvim_fn=self._takvim(s, 10 ** 6),
                    tepki_fn=lambda T: {}, log=lambda m: None)
        self.assertEqual(r["not"], 1)
        self.assertEqual(r["yayin"], 0)
        self.assertGreaterEqual(s.t, T1630 + 300)
        # sonraki tetik: not tekrarlanmaz
        s2 = Saat(T1630 + 400)
        r2 = av.izle(GUN, False, simdi_fn=s2.simdi, uyu=s2.uyu, takvim_fn=self._takvim(s2, 10 ** 6),
                     tepki_fn=lambda T: {}, log=lambda m: None)
        self.assertEqual(r2["not"], 0)
        # geç gelen gerçekleşen yayınlanır
        s3 = Saat(T1630 + 700)
        r3 = av.izle(GUN, False, simdi_fn=s3.simdi, uyu=s3.uyu, takvim_fn=self._takvim(s3, 650),
                     tepki_fn=lambda T: {}, log=lambda m: None)
        self.assertEqual(r3["yayin"], 1)

    def test_kilit_tek_ornek(self):
        k = av.kilit_al()
        self.assertIsNotNone(k)
        self.assertIsNone(av.kilit_al())
        av.kilit_birak(k)
        k2 = av.kilit_al()
        self.assertIsNotNone(k2)
        av.kilit_birak(k2)


if __name__ == "__main__":
    unittest.main()
