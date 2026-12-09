import os as _o, sys as _s
_m = _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "masa")
if _m not in _s.path:
    _s.path.insert(0, _m)
# 3 yıldızlı veri penceresinde (verinin 15 dk öncesi - 45 dk sonrası) 5 dakikada bir Telegram'a takip mesajı gönderir.
# Haber akışı BU KANALA GÖNDERİLMEZ (haberler yalnız ana gruba, masa\masa_news.py). Pencere dışında hiçbir şey yapmadan çıkar. Grok Bot kotası ve yapay zekâ kullanmaz.
import os, sys, json, urllib.request, urllib.parse, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import piyasa_araci as p

DURUM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "veri_takip_durum.json")

def gonder(metin):
    tok = os.environ["TELEGRAM_BOT_TOKEN"]; cid = os.environ["TELEGRAM_CHAT_ID"]
    metin = _analiz_ekleri(metin)
    for _hedef in _rutin_hedefler(cid):
        _p = {"chat_id": cid, "text": metin[:4000], "disable_web_page_preview": "true"}
        _p.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
        data = urllib.parse.urlencode(_p).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=20).read()

def main(dry=False):
    simdi = dt.datetime.now(p.TSI)
    veri = p._aktif_veri(simdi)
    if not veri:
        print(f"{simdi:%H:%M} pencere dışı"); return
    try:
        durum = json.load(open(DURUM, encoding="utf-8"))
    except Exception:
        durum = {"goruldu": []}
    s = [f"⚡ 3★ VERİ TAKİBİ (5dk) | {simdi:%d.%m %H:%M} TSİ"]
    for x in veri:
        z = dt.datetime.fromisoformat(x["date"]).astimezone(p.TSI)
        fark = int((simdi - z).total_seconds() // 60)
        ne = f"{-fark} dk sonra" if fark < 0 else f"{fark} dk önce açıklandı"
        s.append(f"• {z:%H:%M} {x['country']} {x['title']} ({ne}) | beklenti {x.get('forecast') or '-'} | önceki {x.get('previous') or '-'}")
    s.append("")
    today = dt.datetime.now(dt.timezone.utc).date()
    for sem in ("XAUUSD", "US100", "EURUSD", "BTC"):
        try:
            d = p._bars(sem, "1d"); m30 = p._bars(sem, "30m"); m5 = p._bars(sem, "5m")
            y = [b for b in d if dt.datetime.fromtimestamp(b[0], dt.timezone.utc).date() < today][-1]
            son = m5[-1][4]; k5 = m5[-2]; k30 = m30[-2]
            if k30[4] > y[2]: t30 = "30dk teyit: YUKARI (dünün tepesi üstünde kapandı)"
            elif k30[4] < y[3]: t30 = "30dk teyit: AŞAĞI (dünün dibi altında kapandı)"
            else: t30 = "30dk teyit: YOK (dünkü aralıkta)"
            s.append(f"▪ {sem} {p._f(son,sem)} ({(son/y[4]-1)*100:+.2f}%) | son 5dk: {p._f(k5[3],sem)}–{p._f(k5[2],sem)} kapanış {p._f(k5[4],sem)}\n  {t30} | dün {p._f(y[3],sem)}–{p._f(y[2],sem)}")
        except Exception as e:
            s.append(f"▪ {sem}: veri alınamadı ({e})")
    s.append("\n5dk yalnızca takip içindir; işlem teyidi kapanmış 30dk mumla, kesin teyit günlük kapanışla.")
    metin = "\n".join(s)
    print(metin)
    if not dry:
        gonder(metin)

if __name__ == "__main__":
    main("--dry" in sys.argv)


def _rutin_hedefler(chat):
    """Zamanlanmis rutin analiz hedefleri: ForexBot -> Islem Analizi + General; diger -> [{}]. (telegram_konular.rutin_hedefler)"""
    try:
        import telegram_konular as _TK
        return _TK.rutin_hedefler(chat)
    except Exception:
        return [{}]


def _analiz_ekleri(metin):
    """Takvim veri gunu etiketi + ABD 10Y satiri; hata olursa metin aynen."""
    try:
        import telegram_konular as _TK
        metin = _TK.etiketle(metin)
    except Exception:
        pass
    try:
        import us10y as _U
        metin = _U.ekle(metin)
    except Exception:
        pass
    return metin
