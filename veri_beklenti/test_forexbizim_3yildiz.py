# -*- coding: utf-8 -*-
"""forexbizimisimiz_3yildiz testleri (ağ yok, Telegram yok)."""
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forexbizimisimiz_3yildiz as F  # noqa: E402


def olay(ad, yildiz=3, para='USD'):
    return {'ts': 1, 'saat_tsi': '16:30', 'para': para, 'ad': ad, 'yildiz': yildiz, 'onceki': '0.3%',
            'beklentiler': {'FXStreet': '0.2%'}, 'uzlasi': 'teyit yetersiz'}


class T(unittest.TestCase):
    def _calistir(self, olaylar, canli='0'):
        takvim = {'olaylar': olaylar, 'durum': {'FXStreet': {'ok': True}}}
        with mock.patch.object(F, 'tum_takvimleri_cek', return_value=takvim), \
                mock.patch.object(F, 'piyasa_anlik', return_value={}), \
                mock.patch.object(F, 'igne_seviyeleri', return_value={s: {'hata': 'x'} for s in F.SEMBOLLER}), \
                mock.patch.object(F, 'gonder', side_effect=AssertionError('gonderim yapildi')) as g, \
                mock.patch.dict(os.environ, {'FOREXBIZIM_3YILDIZ_CANLI': canli}), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            F.main(['--tarih', '2026-12-23', '--dry-run'] if canli == '0' else ['--tarih', '2026-12-23'])
        return out.getvalue(), g

    def test_3_yildiz_gunu_iki_bolum(self):
        o, g = self._calistir([olay('Core PCE Price Index m/m'), olay('ISM', 2)])
        self.assertIn('3★ VERİ BEKLENTİLERİ', o)
        self.assertIn('Core PCE Price Index m/m', o)
        self.assertNotIn('ISM', o)
        self.assertIn('MUHTEMEL LONG / SHORT İĞNE SEVİYELERİ', o)
        for s in F.SEMBOLLER:
            self.assertIn(s, o)
        self.assertIn('US10Y', o)
        self.assertIn('Yatırım tavsiyesi değildir', o)
        g.assert_not_called()

    def test_3_yildiz_yoksa_sessiz(self):
        o, g = self._calistir([olay('ISM', 2)])
        self.assertIn('3★ veri yok', o)
        self.assertNotIn('VERİ BEKLENTİLERİ', o)
        g.assert_not_called()

    def test_kaynaklar_coktuyse_gondermez(self):
        takvim = {'olaylar': [], 'durum': {'FXStreet': {'ok': False}}}
        with mock.patch.object(F, 'tum_takvimleri_cek', return_value=takvim), \
                mock.patch.object(F, 'gonder', side_effect=AssertionError('x')), \
                mock.patch('sys.stdout', new_callable=io.StringIO) as out:
            F.main(['--tarih', '2026-12-23'])
        self.assertIn('ulaşılamadı', out.getvalue())


if __name__ == '__main__':
    unittest.main()
