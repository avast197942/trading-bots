# -*- coding: utf-8 -*-
"""Sinyal Karnesi — Setup Tarayıcı TP/SL Başarı Takibi ve Haftalık Özet.

Ne yapar (ücretsiz, sıfır Grok kotası, standart kütüphane, rakam uydurmaz):
  1) Setup Tarayıcı'nın ürettiği sinyalleri (sinyal_defteri.jsonl, yoksa setup_log.jsonl /
     setup_bulunan_kapali.jsonl) okur; aynı sembol+yön için 4 saat içindeki tekrarları tekilleştirir.
  2) Her sinyalin zaman damgasından itibaren canlı Yahoo Finance OHLC mumlarını (1h, yedek 1d)
     çekerek TP1 veya SL'ye hangisinin önce değdiğini kronolojik kontrol eder:
       - TP_HIT     : TP1 hedefine ulaştı (+R)
       - SL_HIT     : Stop-loss seviyesine değdi (-1.0R)
       - ACIK       : Henüz TP/SL görülmedi ve süre dolmadı
       - SURE_DOLDU : 5 işlem günü (~7 takvim günü) içinde TP/SL görülmedi
       - VERI_YOK   : Yahoo mum verisi alınamadı (fiyat uydurulmaz)
  3) Başarı oranı (%), TP/SL sayısı, ortalama R, sembol ve yön (LONG/SHORT) kırılımını hesaplar.
  4) Kısa Türkçe haftalık karne raporu üretir (varsayılan DRY-RUN: KARNE_CANLI_GONDERIM=0).
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

TSI = timezone(timedelta(hours=3))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

VARSAYILAN_KANAL = "-1004294339593"
VARSAYILAN_KONU = "14965"

YAHOO_SEMBOLLER = {
    "XAUUSD": "GC=F",
    "EURUSD": "EURUSD=X",
    "USDJPY": "JPY=X",
    "US100": "NQ=F",
    "GER40": "^GDAXI",
    "CADCHF": "CADCHF=X",
    "AUDCAD": "AUDCAD=X",
}


def _parse_ts(ts_str):
    s = str(ts_str or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TSI)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def defter_oku(yollar, gun=7, simdi=None):
    """JSONL defter dosyalarından son N gün içindeki sinyalleri okur ve 4 saatlik pencereyle tekilleştirir."""
    simdi = simdi or datetime.now(timezone.utc)
    kesim = simdi - timedelta(days=gun)
    ham = []
    for yol in yollar:
        p = Path(yol)
        if not p.exists():
            continue
        for satir in p.read_text(encoding="utf-8", errors="replace").splitlines():
            satir = satir.strip()
            if not satir:
                continue
            try:
                rec = json.loads(satir)
            except Exception:
                continue
            dt = _parse_ts(rec.get("ts"))
            if dt is None or dt < kesim:
                continue
            sembol = str(rec.get("sembol") or "").upper().strip()
            yon = str(rec.get("yon") or "").lower().strip()
            if not sembol or yon not in ("long", "short"):
                continue
            try:
                giris = float(rec["giris"])
                sl = float(rec["sl"])
                tp1 = float(rec["tp1"])
            except (KeyError, TypeError, ValueError):
                continue
            rr = rec.get("rr")
            if rr is None:
                risk = abs(giris - sl)
                rr = (abs(tp1 - giris) / risk) if risk > 0 else 1.0
            else:
                rr = float(rr)
            ham.append({
                "id": rec.get("id") or f"{sembol}_{yon}_{int(dt.timestamp())}",
                "dt": dt,
                "ts": int(dt.timestamp()),
                "sembol": sembol,
                "yon": yon,
                "giris": giris,
                "sl": sl,
                "tp1": tp1,
                "tp2": float(rec["tp2"]) if rec.get("tp2") is not None else None,
                "rr": rr,
                "skor": rec.get("skor_session") or rec.get("skor"),
                "vix": rec.get("vix"),
            })

    ham.sort(key=lambda x: x["ts"])
    tekil = []
    son_gorulen = {}
    for s in ham:
        k = (s["sembol"], s["yon"])
        if k in son_gorulen and (s["ts"] - son_gorulen[k]) < 4 * 3600:
            continue
        son_gorulen[k] = s["ts"]
        tekil.append(s)
    return tekil


def yahoo_mum_cek(sembol, bas_ts, bit_ts):
    """Yahoo Finance'ten belirtilen zaman aralığı için OHLC mumlarını çeker (1h, yedek 1d)."""
    ticker = YAHOO_SEMBOLLER.get(sembol, sembol)
    for interval in ("1h", "1d"):
        url = (
            f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}"
            f"?period1={int(bas_ts)}&period2={int(bit_ts)}&interval={interval}"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            res = data["chart"]["result"][0]
            ts_list = res.get("timestamp") or []
            q = (res.get("indicators", {}).get("quote") or [{}])[0]
            highs, lows, closes = q.get("high") or [], q.get("low") or [], q.get("close") or []
            barlar = []
            for t, h, l, c in zip(ts_list, highs, lows, closes):
                if h is None or l is None or c is None:
                    continue
                barlar.append({"t": int(t), "h": float(h), "l": float(l), "c": float(c)})
            if barlar:
                return barlar
        except Exception:
            continue
    return None


def sinyal_degerlendir(sinyal, barlar, simdi=None, vade_gun=7):
    """Tek bir sinyali OHLC mumlarına göre kronolojik değerlendirir.
    Aynı mumda hem SL hem TP görülürse muhafazakar yaklaşımla SL_HIT sayılır."""
    simdi = simdi or datetime.now(timezone.utc)
    if barlar is None:
        return {"durum": "VERI_YOK", "r": None, "kapanis_ts": None}

    vade_ts = sinyal["ts"] + vade_gun * 86400
    yon = sinyal["yon"]
    sl = sinyal["sl"]
    tp1 = sinyal["tp1"]

    for b in barlar:
        if b["t"] < sinyal["ts"]:
            continue
        if b["t"] > vade_ts:
            break
        if yon == "long":
            sl_hit = b["l"] <= sl
            tp_hit = b["h"] >= tp1
        else:
            sl_hit = b["h"] >= sl
            tp_hit = b["l"] <= tp1

        if sl_hit:
            return {"durum": "SL_HIT", "r": -1.0, "kapanis_ts": b["t"]}
        if tp_hit:
            return {"durum": "TP_HIT", "r": round(float(sinyal["rr"]), 2), "kapanis_ts": b["t"]}

    if int(simdi.timestamp()) >= vade_ts:
        return {"durum": "SURE_DOLDU", "r": 0.0, "kapanis_ts": vade_ts}
    return {"durum": "ACIK", "r": None, "kapanis_ts": None}


def karne_hesapla(sinyaller, mum_saglayici=yahoo_mum_cek, simdi=None, vade_gun=7):
    """Tüm sinyalleri değerlendirir, toplam/sembol/yön bazlı başarı istatistiklerini hesaplar."""
    simdi = simdi or datetime.now(timezone.utc)
    simdi_ts = int(simdi.timestamp())
    sonuclar = []

    sembol_aralik = {}
    for s in sinyaller:
        sem = s["sembol"]
        if sem not in sembol_aralik or s["ts"] < sembol_aralik[sem]:
            sembol_aralik[sem] = s["ts"]

    mum_onbellek = {}
    for sem, bas_ts in sembol_aralik.items():
        mum_onbellek[sem] = mum_saglayici(sem, bas_ts - 3600, simdi_ts + 3600)

    for s in sinyaller:
        ev = sinyal_degerlendir(s, mum_onbellek.get(s["sembol"]), simdi=simdi, vade_gun=vade_gun)
        sonuclar.append({**s, **ev})

    sayac = defaultdict(int)
    r_list = []
    sembol_ozet = defaultdict(lambda: {"tp": 0, "sl": 0, "acik": 0, "sure": 0, "veri_yok": 0, "r": []})
    yon_ozet = defaultdict(lambda: {"tp": 0, "sl": 0, "acik": 0, "sure": 0, "veri_yok": 0, "r": []})

    for x in sonuclar:
        d = x["durum"]
        sayac[d] += 1
        sem = x["sembol"]
        yon = x["yon"]
        for hedef in (sembol_ozet[sem], yon_ozet[yon]):
            if d == "TP_HIT":
                hedef["tp"] += 1
                hedef["r"].append(x["r"])
            elif d == "SL_HIT":
                hedef["sl"] += 1
                hedef["r"].append(x["r"])
            elif d == "ACIK":
                hedef["acik"] += 1
            elif d == "SURE_DOLDU":
                hedef["sure"] += 1
            else:
                hedef["veri_yok"] += 1
        if d in ("TP_HIT", "SL_HIT") and x["r"] is not None:
            r_list.append(x["r"])

    kapali = sayac["TP_HIT"] + sayac["SL_HIT"]
    basari = (sayac["TP_HIT"] / kapali * 100.0) if kapali > 0 else None
    ort_r = (sum(r_list) / len(r_list)) if r_list else None
    toplam_r = sum(r_list) if r_list else None

    return {
        "toplam": len(sonuclar),
        "kapali": kapali,
        "tp": sayac["TP_HIT"],
        "sl": sayac["SL_HIT"],
        "acik": sayac["ACIK"],
        "sure_doldu": sayac["SURE_DOLDU"],
        "veri_yok": sayac["VERI_YOK"],
        "basari_yuzde": basari,
        "ort_r": ort_r,
        "toplam_r": toplam_r,
        "semboller": dict(sembol_ozet),
        "yonler": dict(yon_ozet),
        "detay": sonuclar,
    }


def karne_raporu_olustur(karne, gun=7, simdi=None):
    simdi = (simdi or datetime.now(timezone.utc)).astimezone(TSI)
    bas = simdi - timedelta(days=gun)
    baslik = f"📊 HAFTALIK SİNYAL KARNESİ ({bas:%d.%m} – {simdi:%d.%m.%Y} TSİ)"

    if karne["toplam"] == 0:
        return "\n".join([
            baslik,
            "",
            f"• Son {gun} günde kayıtlı sinyal bulunamadı (veri yok).",
            "⚠️ Yatırım tavsiyesi değildir, bilgilendirme amaçlıdır.",
        ])

    basari_s = f"%{karne['basari_yuzde']:.1f}" if karne["basari_yuzde"] is not None else "veri yok"
    ort_r_s = f"{karne['ort_r']:+.2f}R" if karne["ort_r"] is not None else "veri yok"
    top_r_s = f"{karne['toplam_r']:+.2f}R" if karne["toplam_r"] is not None else "veri yok"

    satirlar = [
        baslik,
        "",
        f"• Toplam sinyal: {karne['toplam']} | Kapanan: {karne['kapali']} (✅ TP: {karne['tp']} | ❌ SL: {karne['sl']})",
        f"• Açık: {karne['acik']} | Süre dolan: {karne['sure_doldu']}"
        + (f" | Veri yok: {karne['veri_yok']}" if karne["veri_yok"] else ""),
        f"• Başarı oranı (kapanan): {basari_s} | Ort. R: {ort_r_s} | Toplam: {top_r_s}",
        "",
        "🧭 Yön Kırılımı:",
    ]
    for yon_k, etiket in (("long", "🟢 LONG"), ("short", "🔴 SHORT")):
        y = karne["yonler"].get(yon_k)
        if not y:
            continue
        kap = y["tp"] + y["sl"]
        wr = f"%{y['tp']/kap*100:.0f}" if kap else "veri yok"
        satirlar.append(f"• {etiket}: TP {y['tp']} / SL {y['sl']} (Başarı: {wr}, Açık: {y['acik']})")

    satirlar.append("")
    satirlar.append("📌 Sembol Kırılımı:")
    for sem, s in sorted(karne["semboller"].items()):
        kap = s["tp"] + s["sl"]
        wr = f"%{s['tp']/kap*100:.0f}" if kap else "açık"
        r_top = f"{sum(s['r']):+.1f}R" if s["r"] else "-"
        satirlar.append(f"• {sem}: TP {s['tp']} / SL {s['sl']} ({wr}, {r_top}) | Açık: {s['acik']}")

    satirlar.append("")
    satirlar.append("⚠️ Yatırım tavsiyesi değildir, performans izleme amaçlıdır.")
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


def varsayilan_defter_yollari():
    masa_home = Path(os.environ.get("MASA_HOME") or Path(__file__).resolve().parents[1])
    return [
        masa_home / "state" / "sinyal_defteri.jsonl",
        masa_home / "state" / "setup_log.jsonl",
        masa_home / "logs" / "setup_bulunan_kapali.jsonl",
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Haftalık Sinyal Karnesi (TP/SL Takibi)")
    parser.add_argument("--dry-run", action="store_true", help="Telegram'a göndermeden çalıştır")
    parser.add_argument("--gun", type=int, default=7, help="Kaç günlük sinyaller değerlendirilsin (varsayılan 7)")
    parser.add_argument("--defter", action="append", default=[], help="Özel JSONL defter dosyası yolu")
    args = parser.parse_args(argv)

    yollar = args.defter if args.defter else varsayilan_defter_yollari()
    sinyaller = defter_oku(yollar, gun=args.gun)
    karne = karne_hesapla(sinyaller)
    rapor = karne_raporu_olustur(karne, gun=args.gun)

    canli = (os.environ.get("KARNE_CANLI_GONDERIM", "0").strip() == "1") and not args.dry_run
    if not canli:
        print(f"[DRY-RUN KARNE] Canlı gönderim KAPALI (KARNE_CANLI_GONDERIM=0).\n\n{rapor}")
        return 0

    chat_id = os.environ.get("FOREXBOT_KANAL_ID", VARSAYILAN_KANAL).strip()
    thread_id = os.environ.get("KARNE_TOPIC_ID", VARSAYILAN_KONU).strip()
    mid = _tg_gonder(rapor, chat_id, thread_id)
    print(f"[CANLI KARNE] Gönderildi (konu={thread_id}, mid={mid}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
