# -*- coding: utf-8 -*-
"""25.12.2026 düzeltmeleri için testler: boş gün notu, güvenli Telegram gönderimi, tatil filtresi, paralel çekim."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calistir  # noqa: E402
import kaynaklar  # noqa: E402
import telegram_gonder as tg  # noqa: E402

GUN = date(2026, 12, 25)


def _takvim(olaylar=(), ok=True):
    return {"olaylar": list(olaylar),
            "durum": {k: {"ok": ok, "sayi": 0, "hata": "" if ok else "timeout"} for k in ("ForexFactory", "FXStreet", "FXEmpire", "Myfxbook")}}


class TestBosGun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(calistir, "_klasor", return_value=self.tmp.name)
        self.p.start()
        self.gonderilen = []
        self.q = mock.patch.object(calistir, "_tg_gonder", side_effect=lambda m, c, t: self.gonderilen.append((m, t)) or 1)
        self.q.start()
        self.r = mock.patch.object(calistir, "piyasa_anlik", return_value={"DXY": {"fiyat": 106.1, "degisim_yuzde": 0.1}})
        self.r.start()

    def tearDown(self):
        for x in (self.p, self.q, self.r):
            x.stop()
        self.tmp.cleanup()

    def test_kuru_not_yazilir_gonderilmez(self):
        with mock.patch.object(calistir, "tum_takvimleri_cek", return_value=_takvim()), \
                mock.patch.dict(os.environ, {"VERI_BEKLENTI_CANLI_GONDERIM": "0"}), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            calistir.main(["--tarih", "2026-12-25"])
        self.assertIn("Bugün 2★ veya 3★ önemli ekonomik veri bulunmuyor", out.getvalue())
        self.assertIn("DXY", out.getvalue())
        self.assertIn("US10Y", out.getvalue())
        self.assertEqual(self.gonderilen, [])

    def test_canli_gunde_bir_kez(self):
        with mock.patch.object(calistir, "tum_takvimleri_cek", return_value=_takvim()), \
                mock.patch.dict(os.environ, {"VERI_BEKLENTI_CANLI_GONDERIM": "1"}), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            calistir.main(["--tarih", "2026-12-25"])
            calistir.main(["--tarih", "2026-12-25"])   # 13:30 ikinci çalışma
        self.assertEqual(len(self.gonderilen), 1)
        self.assertEqual(self.gonderilen[0][1], "20307")

    def test_kaynaklar_coktuyse_veri_yok_denmez(self):
        m = calistir.bos_gun_mesaji(GUN, _takvim(ok=False), {})
        self.assertIn("takvim kaynaklarına ulaşılamadı", m)
        self.assertNotIn("bulunmuyor", m)
        self.assertIn("veri yok", m)


class TestTatil(unittest.TestCase):
    def test_tatiller_elenir(self):
        for ad in ("Christmas", "Christmas Day", "Christmas Eve", "Bank Holiday", "Thanksgiving Day", "New Year's Day"):
            self.assertTrue(kaynaklar.tatil_mi(ad), ad)
        for ad in ("Core PCE Price Index m/m", "Tokyo CPI ex Food, Energy (YoY)", "Unemployment Rate"):
            self.assertFalse(kaynaklar.tatil_mi(ad), ad)

    def test_birlestirme_tatili_almaz(self):
        from datetime import datetime, timezone
        dt = datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc)
        ev = kaynaklar._make_event("FXEmpire", dt, "USD", "Christmas", 3)
        self.assertEqual(kaynaklar.birlestir_olaylar({"FXEmpire": [ev]}), [])


class TestTelegram(unittest.TestCase):
    def test_bolme(self):
        m = "\n".join(["satır " + str(i) + " x" * 40 for i in range(300)])
        p = tg.parcala(m)
        self.assertGreater(len(p), 1)
        self.assertTrue(all(len(x) <= 4000 for x in p))
        self.assertEqual("\n".join(p), m)
        self.assertTrue(all(len(x) <= 4000 for x in tg.parcala("a" * 9000)))

    def _http(self, kod, govde):
        return urllib.error.HTTPError("u", kod, "e", {}, io.BytesIO(json.dumps(govde).encode()))

    def test_429_sonra_basari(self):
        yanitlar = [self._http(429, {"ok": False, "error_code": 429, "description": "Too Many Requests", "parameters": {"retry_after": 1}}),
                    io.BytesIO(json.dumps({"ok": True, "result": {"message_id": 7}}).encode())]

        def fake(req, timeout=25):
            y = yanitlar.pop(0)
            if isinstance(y, Exception):
                raise y
            return y
        with mock.patch("urllib.request.urlopen", side_effect=fake):
            ids = tg.gonder("tok", "merhaba ★ <b> &", "-1", "20307", uyku=lambda s: None)
        self.assertEqual(ids, [7])

    def test_kalici_400_aciklama_ile_hata(self):
        def fake(req, timeout=25):
            raise self._http(400, {"ok": False, "error_code": 400, "description": "Bad Request: message thread not found"})
        with mock.patch("urllib.request.urlopen", side_effect=fake):
            with self.assertRaises(RuntimeError) as c:
                tg.gonder("tok", "x", "-1", "20307", uyku=lambda s: None)
        self.assertIn("message thread not found", str(c.exception))

    def test_kapali_konu_yeniden_acilir(self):
        cagrilar = []

        def fake(req, timeout=25):
            cagrilar.append(req.full_url.rsplit("/", 1)[-1])
            if cagrilar[-1] == "sendMessage" and cagrilar.count("sendMessage") == 1:
                raise self._http(400, {"ok": False, "error_code": 400, "description": "Bad Request: TOPIC_CLOSED"})
            return io.BytesIO(json.dumps({"ok": True, "result": {"message_id": 9}}).encode())
        with mock.patch("urllib.request.urlopen", side_effect=fake):
            ids = tg.gonder("tok", "x", "-1", "20307", uyku=lambda s: None, log=lambda m: None)
        self.assertEqual(ids, [9])
        self.assertIn("reopenForumTopic", cagrilar)

    def test_parse_mode_yok(self):
        gorulen = {}

        def fake(req, timeout=25):
            gorulen["data"] = req.data.decode()
            return io.BytesIO(json.dumps({"ok": True, "result": {"message_id": 1}}).encode())
        with mock.patch("urllib.request.urlopen", side_effect=fake):
            tg.gonder("tok", "a_b *c* [d] <e>", "-1", "20307")
        self.assertNotIn("parse_mode", gorulen["data"])


class TestParalelTakvim(unittest.TestCase):
    def test_yavas_kaynak_bekletmez(self):
        def yavas(g):
            time.sleep(4)
            return []
        with mock.patch.object(kaynaklar, "fetch_forexfactory", lambda g: []), \
                mock.patch.object(kaynaklar, "fetch_fxstreet", lambda g: []), \
                mock.patch.object(kaynaklar, "fetch_fxempire", yavas), \
                mock.patch.object(kaynaklar, "fetch_myfxbook", lambda g: []):
            t0 = time.time()
            r = kaynaklar.tum_takvimleri_cek(GUN, zaman_asimi=1)
            self.assertLess(time.time() - t0, 2.5)
        self.assertFalse(r["durum"]["FXEmpire"]["ok"])
        self.assertTrue(r["durum"]["FXStreet"]["ok"])


if __name__ == "__main__":
    unittest.main()
