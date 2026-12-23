# -*- coding: utf-8 -*-
"""Birim testleri: çok kaynaklı birleştirme, DXY/Ons/US10Y/Nasdaq etki motoru, raporlama ve dry-run kilidi."""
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


if __name__ == "__main__":
    unittest.main()
