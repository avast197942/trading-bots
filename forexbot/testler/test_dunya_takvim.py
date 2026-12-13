# -*- coding: utf-8 -*-
"""Çevrimdışı testler (Telegram'a ve internete hiçbir şey gitmez):  python -m unittest testler.test_dunya_takvim -v  (forexbot klasöründe)
Veri: testler/veri/dt_*.json|xml = 13.12.2026'da canlı kaynaklardan alınmış gerçek örnekler (kısaltılmış)."""
import json, os, sys, tempfile, unittest
from datetime import date, datetime

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
EV = tempfile.mkdtemp()
os.environ["MASA_HOME"] = EV
os.environ.pop("KONU_DUNYA_TAKVIM_ID", None)
import dunya_takvim as D
import dunya_takvim_pdf as P

VERI = os.path.join(KOK, "testler", "veri")
oku = lambda ad, mod="rb": open(os.path.join(VERI, ad), mod).read()


def kaynaklar():
    return {"ff": D.parse_ff_json(oku("dt_ff.json")), "fxstreet": D.parse_fxs(oku("dt_fxs.json")),
            "fxempire": D.parse_fxe(oku("dt_fxe.json")), "myfxbook": D.parse_mfx(oku("dt_mfx.xml")),
            "nasdaq": D.parse_nasdaq(oku("dt_nasdaq_20261215.json"), date(2026, 12, 15))}


def bul(ol, para, ad):
    return next(o for o in ol if o["para"] == para and o["ad"] == ad)


class Kaynak(unittest.TestCase):
    def test_hepsi_okunur(self):
        for k, v in kaynaklar().items():
            self.assertTrue(v, k)
            self.assertTrue(all(e["para"] or k in ("nasdaq", "myfxbook", "fxempire") for e in v), k)

    def test_sayi(self):
        self.assertEqual(D.sayi("-0.4%"), -0.4)
        self.assertEqual(D.sayi("190K"), 190)          # çarpan uygulanmaz: '190' ile aynı
        self.assertEqual(D.sayi("¥2769B"), 2769)
        self.assertEqual(D.sayi("<1.50%"), 1.5)
        self.assertIsNone(D.sayi(""))

    def test_nasdaq_saat_ve_gun(self):
        ev = [e for e in kaynaklar()["nasdaq"] if e["para"] == "USD" and e["ad"] == "PPI" and e["tahmin"]]
        self.assertTrue(ev)
        self.assertEqual(datetime.fromtimestamp(ev[0]["t"], D.TSI).strftime("%d.%m %H:%M"), "15.12 16:30")   # 08:30 ET


class Eslesme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ol = D.analiz(D.eslestir(kaynaklar()), {})

    def test_ad_benzerligi(self):
        a = D._ev("ff", 0, "USD", "CPI m/m")
        self.assertGreaterEqual(D.benzerlik(a, D._ev("fxstreet", 0, "USD", "Consumer Price Index (MoM)")), D.ESIK)
        self.assertEqual(D.benzerlik(a, D._ev("fxstreet", 0, "USD", "Consumer Price Index (YoY)")), 0)
        self.assertEqual(D.benzerlik(a, D._ev("fxstreet", 0, "USD", "Core Consumer Price Index (MoM)")), 0)
        self.assertEqual(D.benzerlik(a, D._ev("fxstreet", 3600, "USD", "Consumer Price Index (MoM)")), 0)

    def test_ppi_3_kaynak_teyitli(self):
        o = bul(self.ol, "USD", "PPI m/m")
        self.assertEqual(o["yildiz"], 3)
        self.assertGreaterEqual(len(o["tahminler"]), 3)
        self.assertTrue(o["teyitli"])
        self.assertEqual(o["enstrumanlar"], list(D.ENSTRUMANLAR))

    def test_teyit_yetersiz_metni(self):
        tek = [o for o in self.ol if o["kategori"] != "konusma" and 0 < len(o["tahminler"]) < o["gerek"]]
        self.assertTrue(tek)
        self.assertIn("teyit yetersiz", D._teyit_metni(tek[0]))

    def test_tum_dunya(self):
        paralar = {o["para"] for o in self.ol}
        self.assertTrue({"USD", "EUR", "GBP", "CNY", "JPY"} <= paralar, paralar)
        self.assertTrue(all(o["yildiz"] in (2, 3) for o in self.ol))

    def test_uydurma_yok(self):
        for o in self.ol:
            for k, v in o["tahminler"].items():
                self.assertIn(k, o["kaynaklar"])
            if not o["tahminler"]:
                self.assertIsNone(o["beklenti"])


def ornek(para="USD", ad="CPI m/m", bkl=0.3, onc="0.2%", kat="enflasyon", ters=False):
    return {"para": para, "ad": ad, "beklenti": bkl, "beklenti_metin": f"{bkl}%", "onceki": onc, "ters": ters, "kategori": kat,
            "enstrumanlar": list(D.DOGRUDAN.get(para, ())), "tahminler": {"ff": f"{bkl}%"}, "gerek": 3, "uyum": None, "yildiz": 3,
            "t": 0, "gun_boyu": False, "gercek": "", "id": "x", "teyitli": False}


class Senaryo(unittest.TestCase):
    def test_usd_sicak_enflasyon(self):
        y = {s: D.yon("USD", s, 1, "enflasyon") for s in D.ENSTRUMANLAR}
        self.assertEqual(y, {"XAUUSD": -1, "EURUSD": -1, "USDJPY": 1, "US100": -1})
        self.assertEqual(D.yon("USD", "US100", 1, "buyume"), 0)
        self.assertEqual(D.yon("EUR", "EURUSD", 1, "buyume"), 1)
        self.assertEqual(D.yon("JPY", "USDJPY", 1, "faiz"), -1)

    def test_ters_veri(self):
        o = ornek(ad="Unemployment Rate", bkl=4.0, onc="4.0%", kat="istihdam", ters=True)
        self.assertEqual(D.lehine(o, 4.3, 4.0), -1)      # işsizlik beklentiden yüksek -> USD aleyhine
        self.assertEqual(D.yon("USD", "XAUUSD", -1, "istihdam"), 1)

    def test_sabit_senaryosu(self):
        o = ornek(bkl=0.3, onc="0.2%")                   # beklenti önceki değerden yüksek: sabit kalmak = aleyhine
        sc = {a: g for a, n, g in D.senaryolar(o)}
        self.assertEqual(sc["Önceki ile aynı (sabit 0,2%)"], -1)
        self.assertEqual(sc["Beklentiye uygun"], 0)

    def test_ajan_oylari(self):
        st = tempfile.mkdtemp()
        now = int(D._sim())
        json.dump({"epoch": now, "skor": {"XAUUSD": {"skor": 2}}}, open(os.path.join(st, "akis_emtia.json"), "w"))
        json.dump({"epoch": now, "egilim": {"XAUUSD": {"yon": -1}}}, open(os.path.join(st, "akis_baglam.json"), "w"))
        json.dump({"epoch": now, "us10y_24s_bp": -5.0}, open(os.path.join(st, "faiz.json"), "w"))
        json.dump({"epoch": now - 99999, "ek": {"rejim": "RISK-OFF"}}, open(os.path.join(st, "akis_endeks.json"), "w"))   # bayat
        oy = D.ajan_oylari("XAUUSD", 1, D.ajan_durumu(st))
        self.assertEqual([o for _, o, _ in oy], [1, -1, 1, None])
        self.assertEqual(D.ajan_karari(oy)[0], "destekli")

    def test_karar_dosyasi(self):
        o = D.analiz([dict(ornek(), t=D._sim() + 3600)], {})
        k = D.karar_yaz(o, state_dir=tempfile.mkdtemp())
        self.assertIn("XAUUSD", k["sembol_ozet"])
        self.assertEqual(k["sembol_ozet"]["XAUUSD"]["senaryo"]["Beklentiden yüksek"], -1)


class Telegram(unittest.TestCase):
    def test_parcala(self):
        p = D.parcala("\n\n".join(("satır " * 30).strip() for _ in range(200)))
        self.assertGreater(len(p), 1)
        self.assertTrue(all(len(x) <= 4096 for x in p))

    def test_konu_kur(self):
        yol = os.path.join(D.STATE, "konular.json")
        os.makedirs(D.STATE, exist_ok=True)
        json.dump({"chat": -100123, "konular": {"haberler": 10, "islem_analizi": 20}}, open(yol, "w"))
        cagri = []

        def api(m, dosya=None, **p):
            cagri.append((m, p))
            return {"ok": True, "result": {"message_thread_id": 77, "message_id": 5}}
        os.environ["FOREXBOT_KANAL_ID"] = "-100123"
        try:
            self.assertEqual(D.konu_kur(api), 77)
            self.assertEqual(D.konu_kur(api), 77)     # ikinci kez AÇILMAZ
        finally:
            os.environ.pop("FOREXBOT_KANAL_ID")
        adlar = [m for m, _ in cagri]
        self.assertEqual(adlar.count("createForumTopic"), 1)
        self.assertIn("closeForumTopic", adlar)
        d = json.load(open(yol))
        self.assertEqual(d["konular"], {"haberler": 10, "islem_analizi": 20, "dunya_takvim": 77})
        os.remove(yol)

    def test_dry_run_gondermez(self):
        ko = kaynaklar()
        getir = {k: (lambda b, s, v=v: v) for k, v in ko.items()}
        cagri = []
        P_eski = (P.fxssi, P.titan)
        P.fxssi = lambda s: {"kaynak": "FXSSI", "fiyat": 100.0, "long": [(99.0, 99.2, 40)], "short": [(101.0, 101.3, 30)],
                             "zaman": datetime(2026, 12, 11, 22, tzinfo=D.timezone.utc), "gecikme": 39}
        P.titan = lambda s: (_ for _ in ()).throw(RuntimeError("yok"))
        try:
            r = D.calistir("gunluk", dry=True, simdi=datetime(2026, 12, 15, 8, 35, tzinfo=D.TSI).timestamp(), getir=getir,
                           api_fn=lambda *a, **k: cagri.append(a))
        finally:
            P.fxssi, P.titan = P_eski
        self.assertFalse(cagri)
        metin = "\n".join(p for _, tip, p in r["giden"] if tip == "metin")
        self.assertIn("DÜNYA EKONOMİK TAKVİM", metin)
        self.assertIn("PPI m/m", metin)
        self.assertTrue(any(tip == "pdf" for _, tip, _ in r["giden"]))


class Pdf(unittest.TestCase):
    def test_zonlar_gercek_veri(self):
        j = json.loads(oku("dt_fxssi_xau.json"))
        f = float(j["price"])
        alt = D_alt = [(float(l["price"]), float(l.get("pl") or 0) + float(l.get("os") or 0)) for l in j["levels"]]
        z = P.zonlar(alt, f, True)
        self.assertTrue(z)
        self.assertTrue(all(hi < f for lo, hi, _ in z))

    def test_pdf_iki_cizici(self):
        o = [{"para": "USD", "ad": "CPI m/m", "t": 0, "enstrumanlar": ["XAUUSD", "US100"]}]
        getir = {"fxssi": lambda s: {"kaynak": "FXSSI", "fiyat": 100.0, "long": [(99.0, 99.2, 40)], "short": [],
                                     "zaman": datetime(2026, 12, 11, 22, tzinfo=D.timezone.utc), "gecikme": 39}}
        for basit in (False, True):
            ad, veri = P.uret(o, 0, getir=getir, zorla_basit=basit)
            self.assertTrue(veri.startswith(b"%PDF"))
            self.assertTrue(ad.endswith(".pdf"))
        M, sira = P.model(o, 0, getir=getir)
        tab = [m for m in M if m[0] == "tablo"]
        self.assertEqual(tab[0][2][0][2], "veri yok")      # short zon yok -> 'veri yok', uydurma yok


if __name__ == "__main__":
    unittest.main()
