# -*- coding: utf-8 -*-
"""Basit unit testler — setup_skor mantığı (masa_ind bağımlılığı olmadan)."""
import unittest
from datetime import datetime, timezone, timedelta
from forexbot.setup_skor import _dxy_teyit, _session_carpan, _tf_skor, SetupSkor

TSI = timezone(timedelta(hours=3))

class TestSetupSkor(unittest.TestCase):
    def test_dxy_teyit_ters_long(self):
        dxy = {"px": 100, "chg": -0.3, "strong_down": True}
        bonus, durum, msg = _dxy_teyit("XAUUSD", "long", dxy)
        self.assertEqual(bonus, 10)
        self.assertEqual(durum, "teyit")

    def test_dxy_teyit_duz_short(self):
        # USDJPY "düz" ilişkili: short için DXY'nin düşmesi teyittir (DXY yükselirse çelişki)
        dxy = {"px": 100, "chg": -0.4, "strong_down": True}
        bonus, durum, _ = _dxy_teyit("USDJPY", "short", dxy)
        self.assertGreaterEqual(bonus, 5)
        self.assertEqual(durum, "teyit")

    def test_session_carpan_london(self):
        simdi = datetime(2026, 12, 14, 12, 0, tzinfo=TSI)  # Pazar değil, öğle
        self.assertGreaterEqual(_session_carpan("XAUUSD", simdi), 1.3)

    def test_tf_skor_pozitif(self):
        tf = {"last": 100, "e20": 95, "e50": 90, "rsi": 60, "macd_hist": 0.5, "structure": "yükselen"}
        self.assertGreater(_tf_skor(tf), 0)

    def test_tf_skor_negatif(self):
        tf = {"last": 90, "e20": 95, "e50": 100, "rsi": 40, "macd_hist": -0.5, "structure": "düşen"}
        self.assertLess(_tf_skor(tf), 0)



class TestRetailVeVix(unittest.TestCase):
    def test_retail_titan_list_ve_ratios(self):
        from forexbot.para_akisi import _retail_long_pct_cikar
        # Titan FX gerçek yanıt formatı: position bir liste, positionRatios [long, short]
        self.assertEqual(_retail_long_pct_cikar({"position": [[100, 3, 1]], "positionRatios": [44.6, 55.4]}), 44.6)
        self.assertEqual(_retail_long_pct_cikar({"position": [[100, 3.0, 1.0]]}), 75.0)
        self.assertEqual(_retail_long_pct_cikar({"position": {"long": 62.5}}), 62.5)
        self.assertIsNone(_retail_long_pct_cikar({}))
        self.assertIsNone(_retail_long_pct_cikar("bozuk"))

    def test_vix_uyari_esikleri(self):
        from forexbot.setup_telegram import vix_uyari_satiri
        self.assertIn("PANİK", vix_uyari_satiri(27.5))
        self.assertIn("ARTAN OYNAKLIK", vix_uyari_satiri(21.8))
        self.assertEqual(vix_uyari_satiri(17.2), "")
        self.assertEqual(vix_uyari_satiri(None), "")

if __name__ == "__main__":
    unittest.main()
