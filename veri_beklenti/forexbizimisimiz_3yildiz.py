# -*- coding: utf-8 -*-
"""FoReX Bizim İşimiz kanalı — yalnız 3★ veri günlerinde 13:00 TSİ paylaşımı (25.12.2026, Mehmet talimatı).

Kural: Bu kanala (-1002497758371) başka hiçbir otomatik gönderim yapılmaz (masa_lib.tg_send 'main' kapalı).
Bu betik hafta içi 13:00 TSİ'de çalışır:
  - Bugün (TSİ) 3★ ekonomik veri yoksa hiçbir şey göndermez.
  - Varsa iki bölüm paylaşır: (1) bugünün 3★ veri beklentileri (çok kaynaklı), (2) 7 enstrüman için muhtemel
    long/short iğne seviyeleri (mevcut masa iğne kuralı: masa_ind.analyze, veri günü modu).
Günde en fazla bir kez gönderir (state/forexbizim_3yildiz.json). Rakam uydurmaz; eksikse 'veri yok'.
Varsayılan kuru çalışma; canlı için FOREXBIZIM_3YILDIZ_CANLI=1 (başlatıcı .cmd içinde)."""
import argparse
import json
import os
import sys
from datetime import date, datetime

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BURASI)

from kaynaklar import TSI, piyasa_anlik, tum_takvimleri_cek  # noqa: E402
from rapor import _fmt_piyasa_satir  # noqa: E402
from etki_motoru import olay_senaryosu  # noqa: E402
from surpriz_ozet import _konsensus_deger  # noqa: E402
from telegram_gonder import gonder  # noqa: E402

KANAL = "-1002497758371"   # FoReX Bizim İşimiz
SEMBOLLER = ("USDJPY", "XAUUSD", "EURUSD", "CADCHF", "AUDCAD", "US100", "GER40")
YAHOO = {"USDJPY": "JPY=X", "XAUUSD": "GC=F", "EURUSD": "EURUSD=X", "CADCHF": "CADCHF=X",
         "AUDCAD": "AUDCAD=X", "US100": "NQ=F", "GER40": "^GDAXI"}


def _state(ad):
    d = os.path.join(BURASI, "state")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, ad)


def _masa_modulleri():
    """masa_lib / masa_ind: PC'de kaya\\masa, kutuda forexbot klasörü."""
    adaylar = [os.environ.get('MASA_HOME', ''), os.path.join(os.path.expanduser('~'), 'kaya', 'masa'),
               os.path.join(os.path.dirname(BURASI), 'forexbot'), os.path.join(os.path.dirname(BURASI), 'masa')]
    for p in adaylar:
        if p and os.path.exists(os.path.join(p, 'masa_ind.py')) and os.path.exists(os.path.join(p, 'masa_lib.py')):
            if p not in sys.path:
                sys.path.insert(0, p)
            break
    import masa_lib as M
    import masa_ind as I
    return M, I


def uc_yildiz_olaylar(takvim):
    return [o for o in (takvim.get("olaylar") or []) if o.get("yildiz") == 3]


def beklenti_bolumu(gun, takvim, piyasa):
    olaylar = sorted(uc_yildiz_olaylar(takvim), key=lambda o: (o['ts'], o['para'], o['ad']))
    durum = takvim.get('durum') or {}
    canli_k = [k for k, v in durum.items() if v.get('ok')]
    kisa = {'ForexFactory': 'FF', 'FXStreet': 'FXS', 'FXEmpire': 'FXE', 'Myfxbook': 'MFX'}
    L = [f'📊 3★ VERİ BEKLENTİLERİ — {gun:%d.%m.%Y} (TSİ)', '',
         '📈 Canlı Piyasa Görünümü:',
         '• ' + _fmt_piyasa_satir('DXY', piyasa.get('DXY'), basamak=2) + ' | ' + _fmt_piyasa_satir('US10Y', piyasa.get('US10Y'), birim='%'),
         '• ' + _fmt_piyasa_satir('Ons Altın', piyasa.get('XAUUSD'), basamak=1) + ' | ' + _fmt_piyasa_satir('Nasdaq (US100)', piyasa.get('US100'), basamak=0),
         f'🔎 Kaynaklar ({len(canli_k)}/{len(durum)} canlı): ' + (', '.join(canli_k) if canli_k else 'veri yok'), '',
         '🗓️ Bugünün 3★ Verileri ve Piyasa Beklentileri:']
    for o in olaylar:
        L.append(f"• {o['saat_tsi']} TSİ | ★★★ | {o['para']} — {o['ad']}")
        parca = [f"{kisa.get(k, k)}: {v}" for k, v in o['beklentiler'].items()]
        onc = o.get('onceki') or 'veri yok'
        L.append('  Beklenti: ' + (' | '.join(parca) if parca else 'veri yok') + f' | Önceki: {onc}')
        if o.get('uzlasi'):
            L.append(f"  Teyit: {o['uzlasi']}")
        try:
            sen = olay_senaryosu(o)
            if sen.get('ustu'):
                u = sen['ustu']
                L.append('  ↳ ' + (u if u.startswith('Beklenti') else 'Beklenti üstü → ' + u))
            if sen.get('alti'):
                al = sen['alti']
                L.append('  ↳ ' + (al if al.startswith('Beklenti') else 'Beklenti altı → ' + al))
        except Exception:
            pass
    return L


def fiyat_bicim(x, sym, M):
    if x is None:
        return 'veri yok'
    if sym in ('USDJPY',):
        return f'{x:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    if sym in ('CADCHF', 'AUDCAD'):
        return f'{x:.4f}'.replace('.', ',')
    return M.fmt(x, sym)


def igne_seviyeleri():
    """Her enstrüman için mevcut masa iğne kuralıyla long/short bölgeleri. Hata -> veri yok."""
    out = {}
    try:
        M, I = _masa_modulleri()
    except Exception as e:
        return {s: {'hata': type(e).__name__} for s in SEMBOLLER}
    for s in SEMBOLLER:
        try:
            if s in getattr(M, 'SRC', {}):
                bars, live = M.bars(s, '1d')
            else:
                bars, live = M.yahoo(YAHOO[s], '1d', '2y')
            if not bars or len(bars) < 60:
                out[s] = {'hata': 'yetersiz veri'}
                continue
            r = I.analyze(s, bars, True, live, None)
            if 'error' in r:
                out[s] = {'hata': r['error']}
                continue
            out[s] = {'last': r.get('last'), 'zones': r.get('zones') or {}, 'fmt': (lambda x, sym=s: fiyat_bicim(x, sym, M))}
        except Exception as e:
            out[s] = {'hata': type(e).__name__}
    return out


def igne_bolumu(igneler):
    L = ['', '📍 MUHTEMEL LONG / SHORT İĞNE SEVİYELERİ (bugün):']
    for s in SEMBOLLER:
        d = igneler.get(s) or {'hata': 'veri yok'}
        if 'hata' in d:
            L.append(f'• {s}: veri yok')
            continue
        f = d['fmt']
        z = d['zones']

        def part(side):
            zz = z.get(side)
            if not zz or not zz.get('zone'):
                return 'veri yok'
            t = f"{f(zz['zone'][0])}–{f(zz['zone'][1])}"
            if zz.get('sl') is not None:
                t += f" (SL {f(zz['sl'])})"
            return t
        son = f(d['last']) if d.get('last') is not None else 'veri yok'
        L.append(f'• {s} (son {son}): Long {part("long")} | Short {part("short")}')
    return L


def mesaj_olustur(gun, takvim, piyasa, igneler):
    L = beklenti_bolumu(gun, takvim, piyasa) + igne_bolumu(igneler)
    L += ['', '⚠️ Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır.']
    return '\n'.join(L)


def _token():
    for ad in ('MAIN_TELEGRAM_BOT_TOKEN', 'TELEGRAM_BOT_TOKEN'):
        t = (os.environ.get(ad) or '').strip()
        if t:
            return t
    try:
        import winreg
        for ad in ('MAIN_TELEGRAM_BOT_TOKEN', 'TELEGRAM_BOT_TOKEN'):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
                    t = str(winreg.QueryValueEx(k, ad)[0]).strip()
                    if t:
                        return t
            except Exception:
                continue
    except Exception:
        pass
    return ''


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--tarih', default='')
    ap.add_argument('--zorla', action='store_true')
    a = ap.parse_args(argv)
    gun = date.fromisoformat(a.tarih) if a.tarih else datetime.now(TSI).date()
    canli = os.environ.get('FOREXBIZIM_3YILDIZ_CANLI', '0').strip() == '1' and not a.dry_run
    takvim = tum_takvimleri_cek(gun)
    durum = takvim.get('durum') or {}
    if not any(v.get('ok') for v in durum.values()):
        print(f'[{gun}] takvim kaynaklarına ulaşılamadı; gönderim yok.')
        return 0
    uc = uc_yildiz_olaylar(takvim)
    if not uc:
        print(f'[{gun}] 3★ veri yok; FoReX Bizim İşimiz kanalına gönderim yok.')
        return 0
    kayit = {}
    try:
        with open(_state('forexbizim_3yildiz.json'), encoding='utf-8') as f:
            kayit = json.load(f)
    except Exception:
        kayit = {}
    if canli and not a.zorla and kayit.get('son_gun') == gun.isoformat():
        print(f'[{gun}] bugün zaten gönderildi, atlanıyor.')
        return 0
    mesaj = mesaj_olustur(gun, takvim, piyasa_anlik(), igne_seviyeleri())
    if not canli:
        print(f'[DRY-RUN] FoReX Bizim İşimiz 3★ paylaşımı (canlı kapalı). 3★ veri sayısı: {len(uc)}')
        print(mesaj)
        return 0
    ids = gonder(_token(), mesaj, os.environ.get('FOREXBIZIM_KANAL_ID', KANAL).strip(), None)
    kayit['son_gun'] = gun.isoformat()
    kayit['mesaj_ids'] = ids
    kayit['gonderim_tsi'] = datetime.now(TSI).isoformat(timespec='seconds')
    p = _state('forexbizim_3yildiz.json')
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(kayit, f, ensure_ascii=False, indent=1)
    os.replace(p + '.tmp', p)
    print(f'[CANLI] FoReX Bizim İşimiz kanalına gönderildi (ids={ids}).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
