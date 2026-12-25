# -*- coding: utf-8 -*-
"""2★-3★ Veri Beklentileri Botu — Ana Çalıştırıcı.

Varsayılan mod: DRY-RUN (VERI_BEKLENTI_CANLI_GONDERIM=0).
Canlı Telegram gönderimi yalnızca Mehmet onayı ile VERI_BEKLENTI_CANLI_GONDERIM=1 yapıldığında açılır.
Token asla ekrana veya günlüğe yazdırılmaz.
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime

from kaynaklar import TSI, piyasa_anlik, tum_takvimleri_cek
from rapor import rapor_olustur
from ek_kaynaklar import ek_kaynaklari_cek

VARSAYILAN_KANAL = "-1004294339593"
VARSAYILAN_KONU = "20307"


def _klasor():
    return os.path.dirname(os.path.abspath(__file__))


def _state_dosya(ad):
    d = os.path.join(_klasor(), "state")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, ad)


def _token_al():
    t = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if t:
        return t
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, "TELEGRAM_BOT_TOKEN")[0]).strip()
    except Exception:
        return ""


def _tg_gonder(metin, chat_id, thread_id):
    """Ortak güvenli gönderim: düz metin, bölme, geçici hatalarda yeniden deneme."""
    from telegram_gonder import gonder
    ids = gonder(_token_al(), metin, chat_id, thread_id)
    return ids[-1] if ids else None


def _durum_oku():
    p = _state_dosya("gonderim_durumu.json")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _durum_yaz(veri):
    p = _state_dosya("gonderim_durumu.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def _olay_imzasi(hedef_gun, olaylar):
    ozet = [
        (o["saat_tsi"], o["para"], o["yildiz"], o["ad"], sorted(o["beklentiler"].items()))
        for o in olaylar
    ]
    ham = json.dumps({"gun": hedef_gun.isoformat(), "olaylar": ozet}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(ham.encode("utf-8")).hexdigest()[:16]


def kaynak_testi(hedef_gun):
    takvim = tum_takvimleri_cek(hedef_gun)
    piyasa = piyasa_anlik()
    print(f"=== KAYNAK TESTİ ({hedef_gun.isoformat()} TSİ) ===")
    for k, v in takvim["durum"].items():
        dur = f"OK ({v['sayi']} olay)" if v["ok"] else f"HATA ({v['hata']})"
        print(f"  Takvim {k}: {dur}")
    print(f"  Birleştirilmiş 2★/3★ toplam: {len(takvim['olaylar'])}")
    ek = ek_kaynaklari_cek()
    for k, v in ek["durum"].items():
        print(f"  Ek kaynak {k}: " + ("OK" if v["ok"] else f"HATA ({v['hata']})"))
    for k, v in piyasa.items():
        if v:
            print(f"  Piyasa {k}: {v['fiyat']} ({v['sembol']})")
        else:
            print(f"  Piyasa {k}: veri yok")
    return 0


def _bos_gun_oku():
    try:
        with open(_state_dosya("bos_gun_notu.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def bos_gun_mesaji(hedef_gun, takvim, piyasa):
    durum = takvim.get("durum") or {}
    canli_k = [k for k, v in durum.items() if v.get("ok")]
    hatali = [k for k, v in durum.items() if not v.get("ok")]
    from rapor import _fmt_piyasa_satir
    L = [f"📊 2★-3★ VERİ BEKLENTİLERİ — {hedef_gun.strftime('%d.%m.%Y')} (TSİ)", ""]
    if not canli_k:
        L.append("Bugün takvim kaynaklarına ulaşılamadı; veri olup olmadığı doğrulanamadı. Sonraki çalışmada yeniden denenecek.")
    else:
        L.append("Bugün 2★ veya 3★ önemli ekonomik veri bulunmuyor (tatil/sakin gün).")
        L.append("Bot aktif, sonraki veri gününde otomatik rapor paylaşılacak.")
    L += ["", "📈 Canlı Piyasa Görünümü:",
          "• " + _fmt_piyasa_satir("DXY", piyasa.get("DXY"), basamak=2) + " | " + _fmt_piyasa_satir("US10Y", piyasa.get("US10Y"), birim="%"),
          "• " + _fmt_piyasa_satir("Ons Altın", piyasa.get("XAUUSD"), basamak=1) + " | " + _fmt_piyasa_satir("Nasdaq (US100)", piyasa.get("US100"), basamak=0),
          f"🔎 Kaynaklar ({len(canli_k)}/{len(durum)} canlı): " + (", ".join(canli_k) if canli_k else "veri yok")
          + (f" (erişilemeyen: {', '.join(hatali)})" if hatali else ""),
          "⚠️ Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır."]
    return "\n".join(L)


def bos_gun_notu(hedef_gun, takvim, canli):
    """Veri olmayan günde günde en fazla bir kez durum notu (kendi tekrar kaydı: state/bos_gun_notu.json)."""
    durum = takvim.get("durum") or {}
    if not any(v.get("ok") for v in durum.values()):
        # Hiçbir kaynak yanıt vermediyse 'veri yok' demek yanıltıcı olur; not yine de durumu söyler.
        pass
    kayit = _bos_gun_oku()
    gun = hedef_gun.isoformat()
    if canli and kayit.get("son_gun") == gun:
        print(f"[{gun}] 2★/3★ veri yok; bugünün durum notu zaten gönderildi, atlanıyor.")
        return 0
    mesaj = bos_gun_mesaji(hedef_gun, takvim, piyasa_anlik())
    if not canli:
        print(f"[DRY-RUN] Canlı gönderim KAPALI (VERI_BEKLENTI_CANLI_GONDERIM=0). Veri olmayan gün durum notu:")
        print(mesaj)
        return 0
    chat_id = os.environ.get("FOREXBOT_KANAL_ID", VARSAYILAN_KANAL).strip()
    thread_id = os.environ.get("VERI_BEKLENTI_KONU_ID", VARSAYILAN_KONU).strip()
    mid = _tg_gonder(mesaj, chat_id, thread_id)
    kayit["son_gun"] = gun
    kayit["son_mesaj_id"] = mid
    kayit["gonderim_tsi"] = datetime.now(TSI).isoformat(timespec="seconds")
    p = _state_dosya("bos_gun_notu.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(kayit, f, ensure_ascii=False, indent=2)
    os.replace(p + ".tmp", p)
    print(f"[CANLI] Veri olmayan gün durum notu gönderildi (konu={thread_id}, mid={mid}).")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="2★-3★ Veri Beklentileri Botu")
    parser.add_argument("--dry-run", action="store_true", help="Telegram'a göndermeden çalıştır")
    parser.add_argument("--kaynak-test", action="store_true", help="Tüm kaynakları canlı test et")
    parser.add_argument("--tarih", default="", help="Hedef tarih YYYY-MM-DD (varsayılan bugün TSİ)")
    parser.add_argument("--zorla", action="store_true", help="Tekrar engelini yoksay (sadece dry-run veya özel test)")
    args = parser.parse_args(argv)

    hedef_gun = date.fromisoformat(args.tarih) if args.tarih else datetime.now(TSI).date()

    if args.kaynak_test:
        return kaynak_testi(hedef_gun)

    canli_env = os.environ.get("VERI_BEKLENTI_CANLI_GONDERIM", "0").strip() == "1"
    canli = canli_env and not args.dry_run

    takvim = tum_takvimleri_cek(hedef_gun)
    olaylar = takvim["olaylar"]
    if not olaylar:
        return bos_gun_notu(hedef_gun, takvim, canli)

    imza = _olay_imzasi(hedef_gun, olaylar)
    durum = _durum_oku()
    if canli and not args.zorla and durum.get("son_gun") == hedef_gun.isoformat() and durum.get("son_imza") == imza:
        print(f"[{hedef_gun.isoformat()}] Aynı veri seti bugün zaten gönderildi (imza={imza}), atlanıyor.")
        return 0

    piyasa = piyasa_anlik()
    try:
        ek = ek_kaynaklari_cek()
    except Exception:
        ek = {"veri": {}, "durum": {}}
    mesajlar = rapor_olustur(hedef_gun, takvim, piyasa, ek=ek)
    if not mesajlar:
        print(f"[{hedef_gun.isoformat()}] Rapor boş, çıkılıyor.")
        return 0

    son_rapor_yolu = _state_dosya("son_rapor.txt")
    with open(son_rapor_yolu, "w", encoding="utf-8") as f:
        f.write("\n\n--- MESAJ BÖLÜMÜ ---\n\n".join(mesajlar))

    if not canli:
        print(f"[DRY-RUN] Canlı gönderim KAPALI (VERI_BEKLENTI_CANLI_GONDERIM=0). Mesaj sayısı: {len(mesajlar)}")
        for i, m in enumerate(mesajlar, 1):
            print(f"\n===== MESAJ {i}/{len(mesajlar)} ({len(m)} krk) =====")
            print(m)
        return 0

    chat_id = os.environ.get("FOREXBOT_KANAL_ID", VARSAYILAN_KANAL).strip()
    thread_id = os.environ.get("VERI_BEKLENTI_KONU_ID", VARSAYILAN_KONU).strip()
    msg_ids = []
    for m in mesajlar:
        mid = _tg_gonder(m, chat_id, thread_id)
        msg_ids.append(mid)

    _durum_yaz({
        "son_gun": hedef_gun.isoformat(),
        "son_imza": imza,
        "son_mesaj_ids": msg_ids,
        "gonderim_tsi": datetime.now(TSI).isoformat(timespec="seconds"),
    })
    print(f"[CANLI] {len(msg_ids)} mesaj gönderildi (konu={thread_id}, ids={msg_ids}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
