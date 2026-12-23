# -*- coding: utf-8 -*-
"""Birim testleri: sinyal defteri okuma, 4 saat tekilleştirme, TP/SL/ACIK/SURE_DOLDU ve rapor."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from sinyal_karne.sinyal_karne import defter_oku, karne_hesapla, karne_raporu_olustur, sinyal_degerlendir
except ImportError:
    from sinyal_karne import defter_oku, karne_hesapla, karne_raporu_olustur, sinyal_degerlendir


class TestSinyalKarne(unittest.TestCase):
    def test_tp_sl_acik_sure_doldu_ve_veri_yok(self):
        t0 = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
        ts0 = int(t0.timestamp())
        simdi = t0 + timedelta(days=3)

        s_tp = {"ts": ts0, "sembol": "XAUUSD", "yon": "long", "giris": 3600.0, "sl": 3580.0, "tp1": 3640.0, "rr": 2.0}
        bars_tp = [{"t": ts0 + 3600, "h": 3645.0, "l": 3595.0, "c": 3642.0}]
        r = sinyal_degerlendir(s_tp, bars_tp, simdi=simdi)
        self.assertEqual(r["durum"], "TP_HIT")
        self.assertEqual(r["r"], 2.0)

        s_sl = {"ts": ts0, "sembol": "EURUSD", "yon": "short", "giris": 1.0500, "sl": 1.0550, "tp1": 1.0400, "rr": 2.0}
        bars_sl = [{"t": ts0 + 3600, "h": 1.0560, "l": 1.0490, "c": 1.0555}]
        r2 = sinyal_degerlendir(s_sl, bars_sl, simdi=simdi)
        self.assertEqual(r2["durum"], "SL_HIT")
        self.assertEqual(r2["r"], -1.0)

        bars_acik = [{"t": ts0 + 3600, "h": 3610.0, "l": 3595.0, "c": 3605.0}]
        self.assertEqual(sinyal_degerlendir(s_tp, bars_acik, simdi=simdi)["durum"], "ACIK")
        self.assertEqual(sinyal_degerlendir(s_tp, bars_acik, simdi=t0 + timedelta(days=9))["durum"], "SURE_DOLDU")
        self.assertEqual(sinyal_degerlendir(s_tp, None, simdi=simdi)["durum"], "VERI_YOK")

    def test_defter_tekillestirme_ve_karne_raporu(self):
        simdi = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
        t1 = simdi - timedelta(days=2)
        t2 = t1 + timedelta(hours=1)
        t3 = simdi - timedelta(days=1)

        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "sinyal_defteri.jsonl")
            rows = [
                {"ts": t1.isoformat(), "sembol": "XAUUSD", "yon": "long", "giris": 3600, "sl": 3580, "tp1": 3640, "rr": 2.0},
                {"ts": t2.isoformat(), "sembol": "XAUUSD", "yon": "long", "giris": 3605, "sl": 3585, "tp1": 3645, "rr": 2.0},
                {"ts": t3.isoformat(), "sembol": "EURUSD", "yon": "short", "giris": 1.0500, "sl": 1.0550, "tp1": 1.0400, "rr": 2.0},
            ]
            with open(p, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")

            sinyaller = defter_oku([p], gun=7, simdi=simdi)
            self.assertEqual(len(sinyaller), 2)

            def sahte_mum(sem, bas, bit):
                if sem == "XAUUSD":
                    return [{"t": int(t1.timestamp()) + 3600, "h": 3650.0, "l": 3595.0, "c": 3645.0}]
                return [{"t": int(t3.timestamp()) + 3600, "h": 1.0560, "l": 1.0480, "c": 1.0555}]

            k = karne_hesapla(sinyaller, mum_saglayici=sahte_mum, simdi=simdi)
            self.assertEqual(k["tp"], 1)
            self.assertEqual(k["sl"], 1)
            self.assertAlmostEqual(k["basari_yuzde"], 50.0)
            self.assertAlmostEqual(k["ort_r"], 0.5)
            rap = karne_raporu_olustur(k, gun=7, simdi=simdi)
            for aranan in ("HAFTALIK SİNYAL KARNESİ", "%50.0", "+0.50R", "XAUUSD", "EURUSD", "Yatırım tavsiyesi değildir"):
                self.assertIn(aranan, rap)


if __name__ == "__main__":
    unittest.main()
