# -*- coding: utf-8 -*-
"""Setup Tarayıcı /kontrol: Setup Tarayıcı konusunda (14965) bir setup mesajı alıntılanıp /kontrol yazılınca
(veya '/kontrol XAUUSD') o enstrüman için CANLI veriyle yeni tam analiz yapar ve alıntıya yanıt olarak yazar.
Saat sınırı / 4 saat tekrar engeli / eşik YOK: her zaman güncel analiz döner.
Dinleyici: mevcut ForexBot dinleyicisi (grafik_ss_telegram.py, TELEGRAM_BOT_TOKEN) -> setup_kontrol_kanca.py.
Bu dosya AYRI süreçte, izole setup_tarayici klasöründen çalışır (masa\\forexbot.py ile paket çakışması olmasın)."""
import json, os, re, sys, time, urllib.parse, urllib.request

ISO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASA = os.environ.get("MASA_HOME") or os.path.join(os.path.expanduser("~"), "kaya", "masa")
os.environ["MASA_HOME"] = MASA
if ISO not in sys.path: sys.path.insert(0, ISO)
import forexbot  # izole paket
if MASA not in sys.path: sys.path.append(MASA)

KONU = 14965
KURUCU = 680205596
SEMBOLLER = ("USDJPY", "XAUUSD", "EURUSD", "CADCHF", "AUDCAD", "US100", "GER40")
TAKMA = {"GOLD": "XAUUSD", "ALTIN": "XAUUSD", "XAU": "XAUUSD", "NAS100": "US100", "NASDAQ": "US100", "NDX": "US100", "USTEC": "US100",
         "DAX": "GER40", "GER30": "GER40", "DE40": "GER40", "DAX40": "GER40"}
KOMUT = re.compile(r"^/kontrol(?:@\w+)?(?:\s+(.*))?$", re.I | re.S)

def _norm(s):
    s = re.sub(r"[^A-Z0-9]", "", (s or "").upper())
    s = TAKMA.get(s, s)
    return s if s in SEMBOLLER else None

def sembol_bul(metin, alinti):
    """-> (komut_mu, sembol|None)"""
    m = KOMUT.match((metin or "").strip())
    if not m: return False, None
    arg = (m.group(1) or "").strip()
    if arg:
        for tok in re.split(r"[\s,/]+", arg):
            s = _norm(tok)
            if s: return True, s
        return True, None
    for tok in re.findall(r"[A-Za-z0-9/]+", alinti or ""):
        s = _norm(tok)
        if s: return True, s
    return True, None

def _log(msg):
    try:
        import masa_lib as M
        M.log(M.redact(str(msg)), "setup_kontrol")
    except Exception:
        pass

def _us10y():
    try:
        import us10y
        return us10y.satir()
    except Exception:
        return "ABD 10Y: veri yok"

def analiz_metni(sembol):
    """Canlı veriyle tam Setup Tarayıcı analizi (eşik/tekrar engeli uygulanmaz)."""
    import masa_lib as M
    import forexbot.setup_tarayici as S
    from forexbot.setup_skor import hesapla_skor, _tf_skor
    from forexbot.setup_telegram import format_setup_mesaj, _fmt_fiyat
    simdi = M.now()
    try:
        from forexbot.setup_telegram import vix_uyari_satiri
        _vb = vix_uyari_satiri()
    except Exception:
        _vb = ""
    bas = ((_vb + "\n\n") if _vb else "") + f"🔎 <b>/kontrol — {sembol} yeniden analiz</b> ({simdi:%d.%m.%Y %H:%M} TSİ)"
    try:
        dxy = S.dxy_durumu_al(); takvim = S.takvim_olaylari_al()
        r = S.tara_sembol(sembol, takvim, dxy)
    except Exception as e:
        _log(f"{sembol} veri hatası {type(e).__name__}"); r = None
    if not r or not r.get("tf_1d"):
        return bas + f"\n{sembol}: veri yok (canlı veri alınamadı). Biraz sonra tekrar deneyin.\n🏦 {_us10y()}\n⚠️ Yatırım tavsiyesi değildir."
    tf1, tf2, tf3 = r["tf_1d"], r.get("tf_2h") or {}, r.get("tf_30dk") or {}
    try:
        k = hesapla_skor(sembol, tf1, tf2, tf3, r.get("haftalik"), simdi, dxy, takvim, r.get("smt"), r.get("gostergeler"))
    except Exception as e:
        _log(f"{sembol} skor hatası {type(e).__name__}"); k = None
    if k:
        return bas + "\n✅ Setup koşulları şu an sağlanıyor.\n\n" + format_setup_mesaj(k, simdi)
    # Setup yok: yine de güncel tam analiz göster
    f = lambda x: _fmt_fiyat(x, sembol) if x is not None else "veri yok"
    p1 = _tf_skor(tf1); p2 = _tf_skor(tf2) if tf2 else None; p3 = _tf_skor(tf3) if tf3 else None
    yon = "long" if p1 > 0 else "short" if p1 < 0 else None
    L = [bas, "⚪ Şu an setup koşulları sağlanmıyor (eşik/filtre). Güncel analiz:",
         f"💲 Fiyat: {f(tf1.get('last'))}",
         f"📊 Yön puanı: 1D {p1:+d} | 2H {'veri yok' if p2 is None else format(p2, '+d')} | 30dk {'veri yok' if p3 is None else format(p3, '+d')}"]
    e20, e50, e200 = tf1.get("ema20"), tf1.get("ema50"), tf1.get("ema200")
    L.append(f"📈 EMA20/50/200: {f(e20)} / {f(e50)} / {f(e200) if e200 else 'veri yok'} | RSI " + (f"{tf1['rsi']:.0f}" if tf1.get("rsi") is not None else "veri yok"))
    L.append(f"🕯️ PA: bugün {tf1.get('candle_today') or 'veri yok'} | dün {tf1.get('candle') or 'veri yok'} | yapı {tf1.get('structure') or 'veri yok'}" + (f" | {tf1['struct_event']}" if tf1.get("struct_event") else ""))
    if yon:
        try:
            from forexbot.setup_ek import ek_teyitler
            _, sat, _ = ek_teyitler(sembol, yon, tf1, r.get("smt"))
            L += sat
        except Exception:
            L.append("📐 Ek teknik teyit: veri yok")
        try:
            from forexbot.setup_ek2 import ek_gostergeler
            _, sat2, _ = ek_gostergeler(sembol, yon, tf1, r.get("gostergeler"))
            L += sat2
        except Exception:
            L.append("📚 Ek göstergeler: veri yok")
    else:
        L.append("Yön puanı 0: ek teyitler yön olmadığı için değerlendirilmedi.")
    if dxy and dxy.get("px"):
        L.append(f"💡 DXY: {dxy['px']:.2f} ({dxy.get('chg', 0):+.2f}%, {dxy.get('state', '')})")
    L.append(f"🏦 {_us10y()}")
    L.append("⚠️ Yatırım tavsiyesi değildir.")
    return "\n".join(L)

def _token():
    t = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if t: return t
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as kk:
                return str(winreg.QueryValueEx(kk, "TELEGRAM_BOT_TOKEN")[0]).strip()
        except Exception:
            return ""
    return ""

def gonder(chat, metin, yanit_mid, konu=KONU):
    tok = _token()
    if not tok: return False
    p = {"chat_id": chat, "message_thread_id": konu, "text": metin[:4000], "parse_mode": "HTML"}
    if yanit_mid: p.update(reply_to_message_id=yanit_mid, allow_sending_without_reply="true")
    try:
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=urllib.parse.urlencode(p).encode())
        return bool(json.loads(urllib.request.urlopen(req, timeout=30).read().decode()).get("ok"))
    except Exception as e:
        _log(f"gönderim hatası {type(e).__name__}"); return False

def isle_istek(istek, dry=False):
    metin = istek.get("metin") or ""
    komut, sembol = sembol_bul(metin, istek.get("alinti") or "")
    if not komut: return None
    if not sembol:
        cevap = ("🔎 /kontrol: enstrüman anlaşılamadı. Bir setup mesajını alıntılayıp /kontrol yazın ya da "
                 "'/kontrol XAUUSD' gibi yazın. Enstrümanlar: " + ", ".join(SEMBOLLER))
    else:
        try:
            cevap = analiz_metni(sembol)
        except Exception as e:
            _log(f"analiz hatası {type(e).__name__}")
            cevap = f"🔎 /kontrol — {sembol}: analiz yapılamadı ({type(e).__name__}).\n🏦 {_us10y()}"
    if dry:
        return cevap
    ok = gonder(istek.get("chat"), cevap, istek.get("mid"))
    _log(f"/kontrol {sembol or '?'} yanıt {'gönderildi' if ok else 'GÖNDERİLEMEDİ'}")
    return cevap

if __name__ == "__main__":
    yol = sys.argv[1]
    dry = "--dry-run" in sys.argv
    with open(yol, encoding="utf-8") as fh:
        istek = json.load(fh)
    c = isle_istek(istek, dry=dry)
    if dry:
        sys.stdout.write(c or "")
