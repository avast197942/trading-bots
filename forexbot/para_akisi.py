# -*- coding: utf-8 -*-
"""Para Akışı (Smart Money Flow) - Seçenek C (Best-Effort)"""
import json, os, time, urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

try: import masa_lib as M
except ImportError: M = None

TSI = timezone(timedelta(hours=3))
STATE_DIR = Path(os.environ.get("MASA_HOME", ".")) / "state"
CACHE_DIR = STATE_DIR / "para_akisi_cache"
CACHE_TTL = 1800

KORELASYON = {
    "net_likidite": {"XAUUSD": "duz", "US100": "duz", "EURUSD": "duz", "USDJPY": "ters", "GER40": "duz"},
    "cot_commercials": {"XAUUSD": "duz", "EURUSD": "duz", "USDJPY": "ters", "CADCHF": "duz", "AUDCAD": "duz"},
    "retail_sentiment": {"XAUUSD": "contrarian", "US100": "contrarian", "EURUSD": "contrarian", "USDJPY": "contrarian", "GER40": "contrarian"},
    "vix": {"XAUUSD": "duz", "US100": "ters", "USDJPY": "ters", "GER40": "ters"},
}

@dataclass
class ParaAkisiSkoru:
    sembol: str; skor: int; kaynaklar: Dict[str, Dict]; ozet: str
    notlar: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=lambda: datetime.now(TSI))

def _log(msg): 
    if M: 
        try: M.log(msg, "para_akisi")
        except: pass

def _load_json(yol):
    try:
        if not yol.exists(): return None
        with open(yol, "r", encoding="utf-8") as f: return json.load(f)
    except Exception as e:
        _log(f"JSON yükleme hatası {yol}: {type(e).__name__}")
        return None

def _cache_get(key):
    try:
        path = CACHE_DIR / f"{key}.json"
        if not path.exists(): return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("data") if time.time() - data.get("ts", 0) < CACHE_TTL else None
    except: return None

def _cache_set(key, data):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (CACHE_DIR / f"{key}.json").write_text(json.dumps({"ts": time.time(), "data": data}), encoding="utf-8")
    except: pass

def _http_get(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp: return resp.read().decode("utf-8")
    except Exception as e:
        _log(f"HTTP hatası {url}: {type(e).__name__}")
        return None

def _net_likidite_al():
    faiz = _load_json(STATE_DIR / "faiz.json")
    if faiz and "likidite" in faiz:
        lik = faiz["likidite"]
        walcl, tga, rrp = lik.get("walcl", {}).get("son"), lik.get("tga", {}).get("son"), lik.get("rrp", {}).get("son")
        if walcl and tga and rrp:
            net = walcl - tga - rrp
            deg = lik.get("net_degisim_5g", 0)
            return {"net_milyar": net/1e9, "degisim_5g": deg, "trend": "artiyor" if deg > 50 else "azaliyor" if deg < -50 else "yatay", "kaynak": "state"}
    return None

def _cot_al(sembol):
    cot = _load_json(STATE_DIR / "cot_son.json")
    if not cot: return None
    ESLESTIRME = {"XAUUSD": "XAU", "EURUSD": "EUR", "USDJPY": "JPY", "CADCHF": "CAD", "AUDCAD": "AUD"}
    kod = ESLESTIRME.get(sembol)
    if not kod or kod not in cot: return None
    seri = cot[kod].get("seri", [])
    if len(seri) < 2: return None
    son, onceki = seri[-1].get("net", 0), seri[-2].get("net", 0)
    trend = "artiyor" if son > onceki else "azaliyor" if son < onceki else "yatay"
    return {"net": son, "trend": trend, "kaynak": "state"}

def _retail_long_pct_cikar(data):
    """Titan FX JSON'dan retail long yüzdesini güvenli çıkarır (positionRatios / list / dict). Veri yoksa None."""
    if not isinstance(data, dict):
        return None
    pr = data.get("positionRatios")
    if isinstance(pr, (list, tuple)) and len(pr) >= 2:
        try:
            # Titan FX: positionRatios = [short_pct, long_pct] veya [long_pct, short_pct] — satır toplamı ile doğrulanır
            # xau_sentiment_blok.py ve Titan FX API: [buy/long, sell/short] -> index 0 = long (buy), index 1 = short (sell)
            val = float(pr[0])
            if 0.0 <= val <= 100.0:
                return val
        except (TypeError, ValueError):
            pass
    pos = data.get("position")
    if isinstance(pos, dict) and pos.get("long") is not None:
        try:
            return float(pos["long"])
        except (TypeError, ValueError):
            return None
    if isinstance(pos, list) and pos:
        try:
            buy_sum = sum(float(r[1]) for r in pos if isinstance(r, (list, tuple)) and len(r) >= 3)
            sell_sum = sum(float(r[2]) for r in pos if isinstance(r, (list, tuple)) and len(r) >= 3)
            tot = buy_sum + sell_sum
            if tot > 0:
                return round((buy_sum / tot) * 100.0, 2)
        except (TypeError, ValueError):
            return None
    return None

def _retail_al(sembol):
    cached = _cache_get(f"retail_{sembol}")
    if cached: return cached
    TITAN_MAP = {"XAUUSD": "XAUUSD", "EURUSD": "EURUSD", "USDJPY": "USDJPY"}
    titan = TITAN_MAP.get(sembol)
    if not titan: return None
    raw = _http_get(f"https://research.titanfx.com/api/order-position-info?symbol={titan}")
    if not raw: return None
    try:
        data = json.loads(raw)
        long_pct = _retail_long_pct_cikar(data)
        if long_pct is None:
            return None
        contrarian = "short" if long_pct >= 70 else "long" if long_pct <= 30 else "notr"
        res = {"long_pct": long_pct, "contrarian_yon": contrarian, "kaynak": "Titan FX"}
        _cache_set(f"retail_{sembol}", res)
        return res
    except Exception as e:
        _log(f"Retail parse hatası: {type(e).__name__}")
        return None

def _vix_al():
    cached = _cache_get("vix")
    if cached: return cached
    if not M: return None
    try:
        bars, live = M.yahoo("^VIX", "1d", "10d")
        if not bars or not live: return None
        deg = ((live - bars[-5]["c"]) / bars[-5]["c"]) * 100 if len(bars) >= 5 else 0
        rejim = "panik" if live >= 30 else "yüksek" if live >= 20 else "normal" if live >= 15 else "düşük"
        res = {"px": live, "degisim_5g": deg, "rejim": rejim, "kaynak": "Yahoo"}
        _cache_set("vix", res)
        return res
    except Exception as e:
        _log(f"VIX hatası: {type(e).__name__}")
        return None

def _skorla(kaynak_adi, sembol, veri):
    if not veri: return 0, f"{kaynak_adi} verisi yok", "yok"
    kor = KORELASYON.get(kaynak_adi, {}).get(sembol, "yok")
    if kor == "yok": return 0, f"{sembol} için {kaynak_adi} korelasyonu yok", "yok"
    
    if kaynak_adi == "net_likidite":
        trend, deg = veri["trend"], veri["degisim_5g"]
        if kor == "duz":
            if trend == "artiyor": return 15, f"Likidite 5g'de {deg:+.0f}B ↑ → {sembol} pozitif [korelasyon: düz]", "duz"
            if trend == "azaliyor": return -10, f"Likidite 5g'de {deg:+.0f}B ↓ → {sembol} negatif [korelasyon: düz]", "duz"
        else:
            if trend == "artiyor": return -15, f"Likidite 5g'de {deg:+.0f}B ↑ → {sembol} negatif [korelasyon: ters]", "ters"
            if trend == "azaliyor": return 10, f"Likidite 5g'de {deg:+.0f}B ↓ → {sembol} pozitif [korelasyon: ters]", "ters"
            
    elif kaynak_adi == "cot_commercials":
        trend = veri["trend"]
        if kor == "duz":
            if trend == "artiyor": return 10, f"Commercials pozisyon artırıyor → Smart Money alıyor [korelasyon: düz]", "duz"
            if trend == "azaliyor": return -8, f"Commercials pozisyon azaltıyor → Smart Money satıyor [korelasyon: düz]", "duz"
        else:
            if trend == "artiyor": return -10, f"Commercials artıyor → {sembol} negatif [korelasyon: ters]", "ters"
            if trend == "azaliyor": return 8, f"Commercials azalıyor → {sembol} pozitif [korelasyon: ters]", "ters"
            
    elif kaynak_adi == "retail_sentiment":
        if kor != "contrarian": return 0, f"{sembol} için retail contrarian yok", "yok"
        long_pct, cyon = veri["long_pct"], veri["contrarian_yon"]
        if cyon == "long": return 8, f"Perakende aşırı short (%{100-long_pct}) → contrarian LONG [korelasyon: contrarian]", "contrarian"
        if cyon == "short": return -8, f"Perakende aşırı long (%{long_pct}) → contrarian SHORT [korelasyon: contrarian]", "contrarian"
        
    elif kaynak_adi == "vix":
        px, rejim = veri["px"], veri["rejim"]
        if kor == "duz":
            if rejim == "panik": return 12, f"VIX {px:.1f} (PANİK) → {sembol} güvenli liman [korelasyon: düz]", "duz"
            if rejim == "yüksek": return 6, f"VIX {px:.1f} (yüksek) → {sembol} pozitif [korelasyon: düz]", "duz"
        else:
            if rejim == "panik": return -12, f"VIX {px:.1f} (PANİK) → {sembol} risk-off [korelasyon: ters]", "ters"
            if rejim == "yüksek": return -6, f"VIX {px:.1f} (yüksek) → {sembol} negatif [korelasyon: ters]", "ters"
            
    return 0, f"{kaynak_adi} nötr → {sembol} nötr", kor

def para_akisi_skoru(sembol):
    kaynaklar, toplam_skor, notlar = {}, 0, []
    
    for kaynak_adi, al_fn in [("net_likidite", _net_likidite_al), ("cot_commercials", lambda: _cot_al(sembol)), 
                              ("retail_sentiment", lambda: _retail_al(sembol)), ("vix", _vix_al)]:
        veri = al_fn()
        s, y, k = _skorla(kaynak_adi, sembol, veri)
        kaynaklar[kaynak_adi] = {"skor": s, "yorum": y, "korelasyon": k}
        toplam_skor += s
        if s != 0: notlar.append(y)

    if toplam_skor >= 20: ozet = f"💰 Para {sembol}'ye GÜÇLÜ giriyor"
    elif toplam_skor >= 10: ozet = f"💰 Para {sembol}'ye giriyor"
    elif toplam_skor <= -20: ozet = f"💸 Para {sembol}'den GÜÇLÜ çıkıyor"
    elif toplam_skor <= -10: ozet = f"💸 Para {sembol}'den çıkıyor"
    else: ozet = f"💰 Para {sembol}'de NÖTR"

    return ParaAkisiSkoru(sembol=sembol, skor=toplam_skor, kaynaklar=kaynaklar, ozet=ozet, notlar=notlar)

if __name__ == "__main__":
    for s in ["XAUUSD", "US100", "EURUSD"]:
        pa = para_akisi_skoru(s)
        print(f"{s}: {pa.skor:+d} | {pa.ozet}")
        for n in pa.notlar: print(f"  • {n}")
