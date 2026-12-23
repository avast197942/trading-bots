# -*- coding: utf-8 -*-
"""Birim testleri: çok kaynaklı birleştirme, DXY/Ons/US10Y/Nasdaq etki motoru, raporlama ve dry-run kilidi."""
import json
import os
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kaynaklar import (
    _make_event,
    birlestir_olaylar,
    parse_forexfactory_json,
    parse_fxempire,
    parse_fxstreet,
)
from etki_motoru import kategori_bul, olay_senaryosu, sonuc_kanaati
from rapor import rapor_olustur


class TestVeriBeklenti(unittest.TestCase):
    def test_cok_kaynak_birlestirme_ve_uzlasi(self):
        dt = datetime(2026, 12, 23, 13, 30, tzinfo=timezone.utc)
        e_ff = _make_event("ForexFactory", dt, "USD", "Core PCE Price Index m/m", 3, "0.2%", "0.2%")
        e_fxs = _make_event("FXStreet", dt, "USD", "Core Personal Consumption Expenditures - Price Index (MoM)", 3, "0.2%", "0.2%")
        e_fxe = _make_event("FXEmpire", dt, "united-states", "Core PCE Price Index MoM", 3, "0.2%", "0.2%")

        birlesik = birlestir_olaylar({"ForexFactory": [e_ff], "FXStreet": [e_fxs], "FXEmpire": [e_fxe]})
        self.assertEqual(len(birlesik), 1)
        ev = birlesik[0]
        self.assertEqual(ev["yildiz"], 3)
        self.assertEqual(ev["beklenti_kaynak_sayisi"], 3)
        self.assertIn("3 kaynak hemfikir", ev["uzlasi"])
        self.assertEqual(ev["saat_tsi"], "16:30")

    def test_kaynak_ayrismasi(self):
        dt = datetime(2026, 12, 23, 13, 30, tzinfo=timezone.utc)
        e1 = _make_event("ForexFactory", dt, "USD", "Final GDP q/q", 3, "4.3%", "3.8%")
        e2 = _make_event("FXEmpire", dt, "USD", "GDP Growth Rate QoQ", 3, "4.1%", "3.8%")
        # Aynı başlık formatıyla ayrışma testi
        e3 = _make_event("FXStreet", dt, "USD", "Gross Domestic Product (QoQ)", 3, "4.1%", "3.8%")
        birlesik = birlestir_olaylar({"ForexFactory": [e1], "FXStreet": [e3]})
        self.assertEqual(len(birlesik), 1)
        self.assertIn("ayrışma", birlesik[0]["uzlasi"])

    def test_etki_motoru_enflasyon_ve_nasdaq(self):
        olay = {"para": "USD", "ad": "Core PCE Price Index m/m", "yildiz": 3, "saat_tsi": "16:30"}
        self.assertEqual(kategori_bul(olay), "enflasyon")
        sen = olay_senaryosu(olay)
        self.assertIn("DXY", sen["ustu"])
        self.assertIn("Ons Altın", sen["ustu"])
        self.assertIn("Nasdaq", sen["ustu"])
        self.assertIn("US10Y", sen["ustu"])

    def test_etki_motoru_ters_istihdam(self):
        olay = {"para": "USD", "ad": "Initial Jobless Claims", "yildiz": 2, "saat_tsi": "16:30"}
        self.assertEqual(kategori_bul(olay), "ters_istihdam")
        sen = olay_senaryosu(olay)
        self.assertIn("DXY ve US10Y'de düşüş", sen["ustu"])
        self.assertIn("Nasdaq", sen["ustu"])

    def test_rapor_tum_zorunlu_alanlar(self):
        dt = datetime(2026, 12, 23, 13, 30, tzinfo=timezone.utc)
        olaylar = birlestir_olaylar({
            "ForexFactory": [_make_event("ForexFactory", dt, "USD", "Core PCE Price Index m/m", 3, "0.2%", "0.2%")],
            "FXStreet": [_make_event("FXStreet", dt, "USD", "Core Personal Consumption Expenditures - Price Index (MoM)", 3, "0.2%", "0.2%")],
        })
        takvim = {"olaylar": olaylar, "durum": {"ForexFactory": {"ok": True}, "FXStreet": {"ok": True}}}
        piyasa = {
            "DXY": {"fiyat": 106.34, "degisim_yuzde": 0.05, "degisim_fark": 0.05},
            "XAUUSD": {"fiyat": 3617.8, "degisim_yuzde": -1.63, "degisim_fark": -60.1},
            "US10Y": {"fiyat": 5.01, "degisim_yuzde": 2.37, "degisim_fark": 0.116},
            "US100": {"fiyat": 27528.0, "degisim_yuzde": 1.2, "degisim_fark": 320.0},
        }
        mesajlar = rapor_olustur(date(2026, 12, 23), takvim, piyasa)
        self.assertEqual(len(mesajlar), 1)
        m = mesajlar[0]
        for aranan in ("DXY", "US10Y", "Ons Altın", "Nasdaq", "SONUÇ KANAATİ", "Yatırım tavsiyesi değildir"):
            self.assertIn(aranan, m)

    def test_eksik_piyasa_veri_yok(self):
        dt = datetime(2026, 12, 23, 13, 30, tzinfo=timezone.utc)
        olaylar = birlestir_olaylar({
            "ForexFactory": [_make_event("ForexFactory", dt, "USD", "Core PCE Price Index m/m", 3, "0.2%", "0.2%")],
        })
        takvim = {"olaylar": olaylar, "durum": {"ForexFactory": {"ok": True}}}
        piyasa = {"DXY": None, "XAUUSD": None, "US10Y": None, "US100": None}
        mesajlar = rapor_olustur(date(2026, 12, 23), takvim, piyasa)
        self.assertIn("US10Y: veri yok", mesajlar[0])
        self.assertIn("Nasdaq (US100): veri yok", mesajlar[0])

    def test_bos_gun_sessiz(self):
        mesajlar = rapor_olustur(date(2026, 12, 25), {"olaylar": [], "durum": {}}, {})
        self.assertEqual(mesajlar, [])


class TestEkKaynaklar(unittest.TestCase):
    def test_kalshi_medyan(self):
        from ek_kaynaklar import kalshi_esik_medyan
        mk = lambda x, b, s: {"floor_strike": x, "strike_type": "greater", "yes_bid_dollars": b, "yes_ask_dollars": s}
        m = [mk(0.0, 0.99, 1.0), mk(0.1, 0.98, 0.99), mk(0.2, 0.48, 0.49), mk(0.3, 0.01, 0.02), mk(0.4, 0.0, 0.01)]
        med = kalshi_esik_medyan(m)
        self.assertIsNotNone(med)
        self.assertAlmostEqual(med, 0.2, delta=0.01)

    def test_polymarket_dagilim(self):
        from ek_kaynaklar import poly_dagilim
        mk = lambda t, p: {"groupItemTitle": t, "outcomes": '["Yes","No"]', "outcomePrices": json.dumps([str(p), str(1 - p)])}
        d = poly_dagilim([mk("0.1%", 0.008), mk("0.2%", 0.54), mk("0.3%", 0.45), mk("0.4%", 0.0045)])
        self.assertEqual(d["en_olasi"], 0.2)
        self.assertEqual(d["medyan"], 0.2)

    def test_cleveland_donem_secimi(self):
        import ek_kaynaklar as E
        ay = [
            {"chart": {"subcaption": "2025-10"}, "dataset": [{"seriesname": "CPI Inflation", "data": [{"value": "0.1"}]}]},
            {"chart": {"subcaption": "2026-11"}, "dataset": [{"seriesname": "CPI Inflation", "data": [{"value": "0.1"}]},
                                                             {"seriesname": "Actual CPI Inflation", "data": [{"value": "-0.08"}]}]},
            {"chart": {"subcaption": "2026-12"}, "dataset": [{"seriesname": "CPI Inflation", "data": [{"value": "0.05"}]}]},
        ]
        eski = E._get
        E._get = lambda url, timeout=25, retries=2: json.dumps(ay)
        try:
            c = E.cleveland()
        finally:
            E._get = eski
        self.assertEqual(c["cpi_mom"]["donem"], "2026-12")

    def test_olay_turu(self):
        from ek_analiz import olay_turu
        self.assertEqual(olay_turu({"para": "USD", "ad": "Core PCE Price Index m/m"})[0], "core_pce_mom")
        self.assertEqual(olay_turu({"para": "USD", "ad": "Core Personal Consumption Expenditures - Price Index (YoY)"})[0], "core_pce_yoy")
        self.assertIsNone(olay_turu({"para": "USD", "ad": "Personal Consumption Expenditures Prices (QoQ)"}))
        self.assertIsNone(olay_turu({"para": "CAD", "ad": "GDP m/m"}))
        self.assertEqual(olay_turu({"para": "USD", "ad": "Final GDP q/q"})[0], "gdp")

    def test_farkli_aci_blogu_ve_gdp_kiyas_yok(self):
        from rapor import rapor_olustur
        dt = datetime(2026, 12, 23, 13, 30, tzinfo=timezone.utc)
        olaylar = birlestir_olaylar({
            "ForexFactory": [_make_event("ForexFactory", dt, "USD", "Core PCE Price Index m/m", 3, "0.2%", "0.3%"),
                             _make_event("ForexFactory", dt, "USD", "Final GDP q/q", 3, "4.3%", "4.3%")],
        })
        takvim = {"olaylar": olaylar, "durum": {"ForexFactory": {"ok": True}}}
        piyasa = {"DXY": None, "XAUUSD": None, "US10Y": None, "US100": None}
        ek = {"veri": {
            "Cleveland Fed": {"core_pce_mom": {"donem": "2026-11", "deger": 0.25}},
            "Atlanta Fed GDPNow": {"deger": 1.5, "donem": "2026:Q4", "guncelleme": "December 17, 2026"},
            "Kalshi": {"core_pce_mom": {"medyan": 0.2}, "gdp": {"medyan": 1.82},
                       "fed": {"indirim": 0.01, "sabit": 0.15, "artirim": 0.84, "tarih": "27.01.2027"}},
            "Polymarket": {},
        }, "durum": {"Cleveland Fed": {"ok": True}, "Atlanta Fed GDPNow": {"ok": True}, "Kalshi": {"ok": True},
                     "Polymarket": {"ok": False, "hata": "x"}}}
        m = "\n".join(rapor_olustur(date(2026, 12, 23), takvim, piyasa, ek=ek))
        self.assertIn("FARKLI AÇI", m)
        self.assertIn("Cleveland Fed modeli %0,25", m)
        self.assertIn("AYRIŞMA: Cleveland Fed konsensüsün üstünde", m)
        self.assertIn("17 Aralık 2026", m)
        self.assertIn("Polymarket (veri yok)", m)
        self.assertNotIn("Kalshi konsensüsün altında", m)
        self.assertIn("faiz artırımı olasılığını", m)
        self.assertIn("Yatırım tavsiyesi değildir", m)




class TestSurprizOzet(unittest.TestCase):
    def test_surpriz_yonleri(self):
        from surpriz_ozet import surpriz_hesapla, surpriz_mesaji_olustur
        o = {"para": "USD", "ad": "Core PCE Price Index m/m", "yildiz": 3, "saat_tsi": "16:30",
             "onceki": "0.3%", "gerceklesen": "0.4%", "beklentiler": {"ForexFactory": "0.2%", "FXStreet": "0.2%"}}
        s = surpriz_hesapla(o)
        self.assertEqual(s["yon"], "ustu")
        tepki = {
            "DXY": {"fiyat": 106.8, "degisim_yuzde": 0.45, "fark": 0.48, "pencere": "veri sonrası"},
            "XAUUSD": {"fiyat": 3590.0, "degisim_yuzde": -0.75, "fark": -27.0, "pencere": "veri sonrası"},
            "US10Y": {"fiyat": 5.08, "degisim_yuzde": 1.4, "fark": 0.07, "pencere": "veri sonrası"},
            "US100": {"fiyat": 27300.0, "degisim_yuzde": -0.82, "fark": -225.0, "pencere": "veri sonrası"},
        }
        m = surpriz_mesaji_olustur(o, s, tepki)
        for aranan in ("VERİ AÇIKLANDI", "Beklentinin ÜZERİNDE", "DXY", "US10Y", "Ons Altın", "Nasdaq", "Yatırım tavsiyesi değildir"):
            self.assertIn(aranan, m)

    def test_surpriz_paralel_ve_eksik_beklenti(self):
        from surpriz_ozet import surpriz_hesapla
        o_par = {"para": "USD", "ad": "GDP q/q", "yildiz": 3, "saat_tsi": "16:30",
                 "gerceklesen": "4.3%", "beklentiler": {"ForexFactory": "4.3%"}}
        self.assertEqual(surpriz_hesapla(o_par)["yon"], "paralel")
        o_yok = {"para": "USD", "ad": "GDP q/q", "yildiz": 3, "saat_tsi": "16:30",
                 "gerceklesen": "4.3%", "beklentiler": {}}
        self.assertEqual(surpriz_hesapla(o_yok)["yon"], "beklenti_yok")

if __name__ == "__main__":
    unittest.main()
