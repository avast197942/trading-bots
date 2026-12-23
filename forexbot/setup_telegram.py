# -*- coding: utf-8 -*-
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

try: import masa_lib as M
except ImportError: M = None
from forexbot.config import settings
from forexbot.setup_skor import SetupSkor

TSI = timezone(timedelta(hours=3))
STATE_DIR = Path(os.environ.get("MASA_HOME", ".")) / "state"
GONDERILEN_FILE = STATE_DIR / "setup_gonderilen.json"

def log(msg): 
    if M: M.log(M.redact(msg), "setup_telegram")

def _fmt_fiyat(x, sembol):
    if x is None: return "veri yok"
    if sembol in ("XAUUSD", "US100", "GER40"): return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    elif sembol in ("USDJPY",): return f"{x:,.3f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{x:,.5f}".replace(",", "X").replace(".", ",").replace("X", ".")


_VIX_CACHE = {"ts": 0.0, "px": None}

def vix_canli_al(ttl=900):
    """Canlı ^VIX değerini Yahoo Finance'ten çeker (15 dk önbellek). Hata olursa None (uydurma yok)."""
    now = time.time()
    if _VIX_CACHE["px"] is not None and (now - _VIX_CACHE["ts"]) < ttl:
        return _VIX_CACHE["px"]
    try:
        req = urllib.request.Request(
            "https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX?interval=1d&range=5d",
            headers={"User-Agent": "Mozilla/5.0 forexbot-vix/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8"))
        res = d["chart"]["result"][0]
        px = res.get("meta", {}).get("regularMarketPrice")
        if px is None:
            closes = [c for c in (res.get("indicators", {}).get("quote", [{}])[0].get("close") or []) if c is not None]
            px = closes[-1] if closes else None
        if px is not None:
            _VIX_CACHE["px"] = float(px)
            _VIX_CACHE["ts"] = now
            return float(px)
    except Exception:
        pass
    return None

def vix_uyari_satiri(vix_px=None):
    """VIX rejim uyarısı üretir: >=25 panik, 20-25 artan oynaklık, <20 veya None ise boş."""
    v = vix_canli_al() if vix_px is None else vix_px
    if v is None:
        return ""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return ""
    if v >= 25.0:
        return f"🚨 YÜKSEK OYNAKLIK / PANİK REJİMİ (VIX {v:.1f}) — Teknik kurulumlarda stop riski yüksek, temkinli ol."
    if v >= 20.0:
        return f"⚠️ ARTAN OYNAKLIK (VIX {v:.1f}) — Kademeli/temkinli yaklaşım."
    return ""

def format_setup_mesaj(skor, simdi, vix_px=None):
    yon_emoji, yon_tr = ("🟢", "LONG") if skor.yon == "long" else ("🔴", "SHORT")
    f = lambda x: _fmt_fiyat(x, skor.sembol)
    atr = skor.tf_1d.get("atr", 0)
    giris_lo, giris_hi = (skor.giris - 0.1 * atr if atr else skor.giris), (skor.giris + 0.1 * atr if atr else skor.giris)
    
    vix_banner = vix_uyari_satiri(vix_px)
    ust = (vix_banner + "\n\n") if vix_banner else ""
    mesaj = f"""{ust}🎯 {skor.sembol} — {yon_emoji} {yon_tr} SETUP (skor {skor.skor_session}/100)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📍 Giriş: {f(giris_lo)} – {f(giris_hi)}
🛑 SL: {f(skor.sl)}"""
    if skor.igne_bolgeleri.get("asagi" if skor.yon == "long" else "yukari"):
        mesaj += f" (iğne altı: {f(skor.igne_bolgeleri['asagi' if skor.yon == 'long' else 'yukari'][0])})"
    mesaj += f"\n🎯 TP1: {f(skor.tp1)}"
    if skor.tp2: mesaj += f" | TP2: {f(skor.tp2)}"
    mesaj += f"\n📊 R:R = {skor.rr:.1f}:1"
    if skor.premium_discount: mesaj += f"\n💎 Bölge: {skor.premium_discount}"
    
    mesaj += "\n\n🔍 <b>Teyitler:</b>"
    tf1 = skor.tf_1d
    if tf1:
        detay_1d = []
        if (tf1.get("ema20") or tf1.get("e20")) and skor.giris > (tf1.get("ema20") or tf1.get("e20")): detay_1d.append("EMA20 üstü")
        elif tf1.get("ema20") or tf1.get("e20"): detay_1d.append("EMA20 altı")
        if tf1.get("rsi"): detay_1d.append(f"RSI {tf1['rsi']:.0f}")
        structure = tf1.get("structure", "")
        if "BOS" in structure or "CHoCH" in structure: detay_1d.append("BOS/CHoCH")
        if detay_1d: mesaj += f"\n  ✅ 1D: {', '.join(detay_1d)}"
    
    if skor.haftalik_dd:
        if skor.yon == "long" and skor.haftalik_dd.get("destek"): mesaj += f"\n  ✅ Haftalık: {f(skor.haftalik_dd['destek'])} güçlü destek"
        elif skor.yon == "short" and skor.haftalik_dd.get("direnç"): mesaj += f"\n  ✅ Haftalık: {f(skor.haftalik_dd['direnç'])} güçlü direnç"
    
    if skor.igne_bolgeleri:
        mesaj += "\n\n⚠️ <b>İğne riski:</b>"
        if skor.igne_bolgeleri.get("yukari"): mesaj += f" {f(skor.igne_bolgeleri['yukari'][0])} (yukarı PDH likidite)"
        if skor.igne_bolgeleri.get("asagi"): mesaj += f" {f(skor.igne_bolgeleri['asagi'][0])} (aşağı PDL likidite)"
    
    for _s in (getattr(skor, "ek_satirlar", None) or []):
        mesaj += "\n" + _s
    for _s in (getattr(skor, "ek2_satirlar", None) or []):
        mesaj += "\n" + _s
    if skor.dxy_durum and skor.dxy_durum != "yok": mesaj += f"\n💡 <b>DXY:</b> {skor.dxy_teyit}"
    if skor.veri_uyari:
        if skor.veri_gunu == "riskli": mesaj += f"\n\n⚠️ {skor.veri_uyari} — <b>RİSKLİ İŞLEM</b>"
        elif skor.veri_gunu == "guvenli": mesaj += f"\n\n✅ {skor.veri_uyari} — <b>GÜVENLİ İŞLEM</b>"
    
    try:
        import us10y  # masa us10y.py: canlı Yahoo ^TNX, başarısızsa "veri yok"
        us10y_satir = us10y.satir()
    except Exception:
        us10y_satir = "ABD 10Y: veri yok"
    mesaj += f"""\n🏦 {us10y_satir}"""
    mesaj += f"\n\n⏰ {simdi:%d.%m.%Y %H:%M} TSİ\n⚠️ Yatırım tavsiyesi değildir."
    return mesaj

def gonderilen_yukle():
    if not GONDERILEN_FILE.exists(): return {}
    try: return json.loads(GONDERILEN_FILE.read_text(encoding="utf-8"))
    except: return {}

def gonderilen_kaydet(data):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    GONDERILEN_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

def _tg_api(method, payload):
    try:
        token = settings.telegram_bot_token
        if not token:
            log("TELEGRAM_BOT_TOKEN tanımlı değil")
            return {"ok": False}
        url = f"https://api.telegram.org/bot{token}/{method}"
        req = urllib.request.Request(url, data=urllib.parse.urlencode(payload).encode("utf-8"), headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=30) as resp: return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        log(f"Telegram API hatası ({method}): {type(e).__name__}")
        return {"ok": False, "error": str(e)}

def _edit_message(message_id, text):
    chat_id = int(settings.forexbot_kanal_id or os.environ.get("TELEGRAM_CHAT_ID", 0))
    return _tg_api("editMessageText", {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}).get("ok", False)

def _send_message(text, thread_id):
    chat_id = int(settings.forexbot_kanal_id or os.environ.get("TELEGRAM_CHAT_ID", 0))
    result = _tg_api("sendMessage", {"chat_id": chat_id, "message_thread_id": thread_id, "text": text, "parse_mode": "HTML"})
    return result["result"]["message_id"] if result.get("ok") else None

def gonder_setup(skor, simdi):
    setup_chat_id = settings.setup_chat_id
    if not setup_chat_id:
        log("SETUP_CHAT_ID tanımlı değil"); return False
    
    gonderilen = gonderilen_yukle()
    simdi_ts = simdi.timestamp()
    onceki = gonderilen.get(skor.sembol)
    
    if onceki:
        onceki_ts = onceki.get("ts", 0)
        onceki_mid = onceki.get("message_id")
        fark_saat = (simdi_ts - onceki_ts) / 3600
        
        if fark_saat < 4 and onceki.get("yon") == skor.yon:
            log(f"{skor.sembol} {skor.yon} {fark_saat:.1f} saat önce gönderilmiş, tekrar yok (4 saat)"); return False
        if False and fark_saat < settings.setup_tekrar_engel_saat:
            log(f"{skor.sembol} zaten {fark_saat:.1f} saat önce gönderilmiş"); return False
        
        if False and fark_saat < settings.setup_guncelleme_saat and onceki_mid:
            mesaj = format_setup_mesaj(skor, simdi) + f"\n\n🔄 <i>Güncelleme ({fark_saat:.1f} saat sonra)</i>"
            if _edit_message(onceki_mid, mesaj):
                log(f"{skor.sembol} setup güncellendi (mid: {onceki_mid})")
                gonderilen[skor.sembol]["ts"] = simdi_ts
                gonderilen[skor.sembol]["skor"] = skor.skor_session
                gonderilen_kaydet(gonderilen)
                return True
    
    message_id = _send_message(format_setup_mesaj(skor, simdi), int(setup_chat_id))
    if message_id:
        gonderilen[skor.sembol] = {"ts": simdi_ts, "message_id": message_id, "yon": skor.yon, "skor": skor.skor_session, "giris": skor.giris, "sl": skor.sl, "tp1": skor.tp1, "tp2": skor.tp2}
        gonderilen_kaydet(gonderilen)
        log(f"{skor.sembol} setup gönderildi (mid: {message_id})")
        return True
    return False
