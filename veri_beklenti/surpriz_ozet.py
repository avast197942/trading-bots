# -*- coding: utf-8 -*-
"""Veri Sonrası Anlık 'Sürpriz' Özeti — 2★ ve 3★ ekonomik veriler açıklandığında ilk tepki raporu.

Ne yapar (ücretsiz, sıfır Grok kotası, rakam uydurmaz):
  1) 4 canlı takvim kaynağından (ForexFactory, FXStreet, FXEmpire, Myfxbook) günün 2★/3★ verilerini çeker.
  2) Henüz bildirilmemiş, 'gerçekleşen' (actual) değeri düşmüş verileri yakalar.
  3) Gerçekleşen vs konsensüs beklentiyi karşılaştırıp sürpriz yönünü belirler
     (beklenti üstü / beklenti altı / beklentiye paralel / beklenti yok).
  4) Canlı Yahoo Finance 5dk/günlük verisiyle DXY, Ons Altın (XAUUSD), US10Y ve Nasdaq (US100)
     ilk piyasa tepkisini hesaplar (veri alınamazsa 'veri yok').
  5) Kısa, yatırım tavsiyesi içermeyen Türkçe özeti 20307 konusuna göndermeye hazırlar.

Varsayılan mod: DRY-RUN (VERI_BEKLENTI_CANLI_GONDERIM=0). Canlı gönderim Mehmet onayıyla açılır.
"""
import argparse
import json
import os
import re
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

from etki_motoru import kategori_bul, olay_senaryosu
from kaynaklar import TSI, _http_get, _sayisal_deger, piyasa_anlik, tum_takvimleri_cek

VARSAYILAN_KANAL = "-1004294339593"
VARSAYILAN_KONU = "20307"


def _klasor():
    return os.path.dirname(os.path.abspath(__file__))


def _state_dosya(ad):
    d = os.path.join(_klasor(), "state")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, ad)


def _gonderilen_oku():
    p = _state_dosya("surpriz_gonderilen.json")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _gonderilen_yaz(veri):
    p = _state_dosya("surpriz_gonderilen.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def _olay_anahtari(hedef_gun, olay):
    norm = re.sub(r"[^a-z0-9]+", "_", olay.get("ad", "").lower()).strip("_")[:48]
    return f"{hedef_gun.isoformat()}|{olay.get('para','')}|{olay.get('saat_tsi','')}|{norm}"


def _konsensus_deger(olay):
    vals = []
    txts = []
    for txt in (olay.get("beklentiler") or {}).values():
        v = _sayisal_deger(txt)
        if v is not None:
            vals.append(v)
            txts.append(txt)
    if not vals:
        return None, "veri yok"
    med = statistics.median(vals)
    # Metin gösterimi için en yakın kaynak metnini seç
    en_yakin = min(txts, key=lambda t: abs((_sayisal_deger(t) or 0) - med))
    return med, en_yakin


def surpriz_hesapla(olay):
    """Gerçekleşen vs beklenti karşılaştırması yapar."""
    ger_txt = (olay.get("gerceklesen") or "").strip()
    if not ger_txt:
        return None
    ger_val = _sayisal_deger(ger_txt)
    bek_val, bek_txt = _konsensus_deger(olay)
    if ger_val is None or bek_val is None:
        return {
            "gerceklesen_txt": ger_txt,
            "beklenti_txt": bek_txt,
            "fark": None,
            "yon": "beklenti_yok",
            "etiket": "Gerçekleşen açıklandı (karşılaştırma için beklenti verisi yok)",
        }
    fark = ger_val - bek_val
    tol = max(0.01, abs(bek_val) * 0.01)
    if abs(fark) <= tol:
        yon = "paralel"
        etiket = "➖ Beklentiye paralel"
    elif fark > 0:
        yon = "ustu"
        etiket = f"🔺 Beklentinin ÜZERİNDE ({fark:+.2f})"
    else:
        yon = "alti"
        etiket = f"🔻 Beklentinin ALTINDA ({fark:+.2f})"
    return {
        "gerceklesen_txt": ger_txt,
        "beklenti_txt": bek_txt,
        "fark": fark,
        "yon": yon,
        "etiket": etiket,
    }


def _yahoo_tepki(sembol, olay_ts):
    """Olay anına göre 5dk barlarla ilk tepkiyi, olmazsa günlük canlı değişimi döner."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sembol)}?interval=5m&range=1d"
        raw = _http_get(url, timeout=12, retries=1)
        data = json.loads(raw)
        res = data["chart"]["result"][0]
        ts_list = res.get("timestamp") or []
        closes = (res.get("indicators", {}).get("quote", [{}])[0].get("close") or [])
        barlar = [(t, float(c)) for t, c in zip(ts_list, closes) if c is not None]
        if barlar:
            son_t, son_c = barlar[-1]
            # Olaydan hemen önceki son barı bul (en az 1 dk öncesi)
            once = [c for t, c in barlar if t <= olay_ts - 60]
            ref = once[-1] if once else barlar[0][1]
            deg = ((son_c - ref) / ref * 100.0) if ref else None
            return {"fiyat": son_c, "ref": ref, "degisim_yuzde": deg, "fark": son_c - ref, "pencere": "veri sonrası"}
    except Exception:
        pass
    return None


def piyasa_ilk_tepki(olay_ts):
    """DXY, Ons Altın, US10Y ve Nasdaq için veri sonrası ilk tepkiyi (yoksa canlı günlük) döner."""
    anlik = piyasa_anlik()
    hedefler = {"DXY": "DX-Y.NYB", "XAUUSD": "GC=F", "US10Y": "^TNX", "US100": "^NDX"}
    out = {}
    for ad, sem in hedefler.items():
        t = _yahoo_tepki(sem, olay_ts)
        if t:
            out[ad] = t
        elif anlik.get(ad):
            a = anlik[ad]
            out[ad] = {"fiyat": a["fiyat"], "ref": a.get("onceki"), "degisim_yuzde": a.get("degisim_yuzde"), "fark": a.get("degisim_fark"), "pencere": "günlük"}
        else:
            out[ad] = None
    return out


def _fmt_tepki(ad, info, basamak=2, bp_mode=False):
    if not info:
        return f"{ad}: veri yok"
    f = info["fiyat"]
    f_str = f"%{f:.2f}" if bp_mode else f"{f:,.{basamak}f}"
    if bp_mode and info.get("fark") is not None:
        return f"{ad}: {f_str} ({info['fark'] * 100.0:+.0f} bp, {info['pencere']})"
    if info.get("degisim_yuzde") is not None:
        return f"{ad}: {f_str} ({info['degisim_yuzde']:+.2f}%, {info['pencere']})"
    return f"{ad}: {f_str}"


def surpriz_mesaji_olustur(olay, surpriz, tepki):
    """Tek bir açıklanan 2★/3★ veri için kısa sürpriz & ilk tepki mesajı."""
    yildiz = "★★★" if olay.get("yildiz") == 3 else "★★"
    sen = olay_senaryosu(olay)
    yorum = ""
    if surpriz["yon"] == "ustu":
        yorum = sen["ustu"]
    elif surpriz["yon"] == "alti":
        yorum = sen["alti"]
    elif surpriz["yon"] == "paralel":
        yorum = "Veri beklentiye paralel geldi; ilk oynaklık sonrası mevcut trend ve tahvil getirileri belirleyici olabilir."
    else:
        yorum = "Karşılaştırma için beklenti verisi yok; piyasa fiyatlaması US10Y ve DXY üzerinden izlenebilir."

    satirlar = [
        f"⚡ VERİ AÇIKLANDI — {yildiz} {olay['para']} {olay['ad']} ({olay['saat_tsi']} TSİ)",
        f"• Beklenti: {surpriz['beklenti_txt']} | Gerçekleşen: {surpriz['gerceklesen_txt']} | Önceki: {olay.get('onceki', 'veri yok')}",
        f"• Sürpriz: {surpriz['etiket']}",
        "",
        "📈 Piyasa İlk Tepkisi:",
        "• " + _fmt_tepki("DXY", tepki.get("DXY"), basamak=2) + " | " + _fmt_tepki("US10Y", tepki.get("US10Y"), bp_mode=True),
        "• " + _fmt_tepki("Ons Altın", tepki.get("XAUUSD"), basamak=1) + " | " + _fmt_tepki("Nasdaq (US100)", tepki.get("US100"), basamak=0),
        "",
        f"🧭 Kısa Değerlendirme: {yorum}",
        "⚠️ Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır.",
    ]
    return "\n".join(satirlar)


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
    tok = _token_al()
    if not tok:
        raise RuntimeError("TELEGRAM_BOT_TOKEN bulunamadı.")
    params = {"chat_id": str(chat_id), "text": metin[:4000], "disable_web_page_preview": "true"}
    if thread_id:
        params["message_thread_id"] = str(thread_id)
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{tok}/sendMessage",
        data=urllib.parse.urlencode(params).encode("utf-8"),
    )
    with urllib.request.urlopen(req, timeout=25) as r:
        d = json.loads(r.read().decode("utf-8"))
    if not d.get("ok"):
        raise RuntimeError(f"Telegram hatası: {d.get('description', 'bilinmiyor')}")
    return d["result"].get("message_id")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Veri Sonrası Anlık Sürpriz Özeti")
    parser.add_argument("--dry-run", action="store_true", help="Telegram'a göndermeden çalıştır")
    parser.add_argument("--tarih", default="", help="Hedef tarih YYYY-MM-DD (varsayılan bugün TSİ)")
    parser.add_argument("--zorla", action="store_true", help="Daha önce bildirilenleri de göster (yalnızca dry-run)")
    args = parser.parse_args(argv)

    hedef_gun = date.fromisoformat(args.tarih) if args.tarih else datetime.now(TSI).date()
    canli = (os.environ.get("VERI_BEKLENTI_CANLI_GONDERIM", "0").strip() == "1") and not args.dry_run

    takvim = tum_takvimleri_cek(hedef_gun)
    olaylar = [o for o in takvim["olaylar"] if o.get("gerceklesen") and (o["yildiz"] == 3 or o["majormu"])]
    if not olaylar:
        print(f"[{hedef_gun.isoformat()}] Yeni açıklanmış 2★/3★ majör veri yok, sessiz çıkılıyor.")
        return 0

    gonderilen = _gonderilen_oku()
    yeni = []
    for o in olaylar:
        key = _olay_anahtari(hedef_gun, o)
        if not args.zorla and key in gonderilen:
            continue
        s = surpriz_hesapla(o)
        if s:
            yeni.append((key, o, s))

    if not yeni:
        print(f"[{hedef_gun.isoformat()}] Yeni açıklanan bildirilmemiş veri yok.")
        return 0

    chat_id = os.environ.get("FOREXBOT_KANAL_ID", VARSAYILAN_KANAL).strip()
    thread_id = os.environ.get("VERI_BEKLENTI_KONU_ID", VARSAYILAN_KONU).strip()

    for key, o, s in yeni[:5]:
        tepki = piyasa_ilk_tepki(o["ts"])
        mesaj = surpriz_mesaji_olustur(o, s, tepki)
        if not canli:
            print(f"\n[DRY-RUN SÜRPRİZ] ({key})\n{mesaj}")
        else:
            mid = _tg_gonder(mesaj, chat_id, thread_id)
            gonderilen[key] = {"mid": mid, "ts": datetime.now(TSI).isoformat(timespec="seconds")}
            print(f"[CANLI SÜRPRİZ] Gönderildi mid={mid} ({key})")

    if canli:
        _gonderilen_yaz(gonderilen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
