# -*- coding: utf-8 -*-
"""Ek botlar ortak yardimcilari (27.11.2026): takip listesi, canli fiyat, masa iğne bolgeleri, yogunlasma, Telegram foto.
Takip listesi PC yapilandirmasindan okunur: akis_birlestirici.SYMS + EXTRA_SRC (dosya ast ile okunur, calistirilmaz).
ForexBot grubu (-1004294339593) disinda bir yere foto gondermez; token asla yazdirilmaz. Emir YOK."""
import ast, json, os, time, uuid, urllib.request
import masa_lib as M
import masa_ind as I
import yogunlasma_lib as Y

KANAL = -1004294339593
YDIR = os.path.join(M.STATE_DIR, "yogunlasma")
_VARSAYILAN = ("XAUUSD", "XAGUSD", "US100", "EURUSD", "GBPUSD", "USDJPY", "BTC", "ETH")


def takip_listesi():
    """-> (semboller, ek_kaynak) akis_birlestirici.py'den (calistirmadan)."""
    try:
        agac = ast.parse(open(os.path.join(M.HOME, "akis_birlestirici.py"), encoding="utf-8").read())
        syms, extra = None, {}
        for n in agac.body:
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                if n.targets[0].id == "SYMS":
                    syms = tuple(ast.literal_eval(n.value))
                elif n.targets[0].id == "EXTRA_SRC":
                    extra = ast.literal_eval(n.value)
        if syms:
            return syms, extra
    except Exception:
        pass
    return _VARSAYILAN, {"XAGUSD": ("yahoo", "SI=F"), "GBPUSD": ("yahoo", "GBPUSD=X"), "USDJPY": ("yahoo", "JPY=X"), "ETH": ("bars", "ETH")}


def gunluk(sym, extra=None):
    """-> (gunluk mumlar, canli fiyat) masa kaynaklariyla (masa_lib.SRC / akis EXTRA_SRC)."""
    if sym in M.SRC:
        return M.bars(sym, "1d")
    src, key = (extra or takip_listesi()[1]).get(sym, ("yahoo", sym))
    return M.bars(key, "1d") if src == "bars" else M.yahoo(key, "1d", "2y")


def masa_bolgeleri(d, sym, last):
    a = I.atr(d[:-1])
    return I.zones(d, sym, last, a, False), a


def yogun(sym, d=None, last=None, extra=None):
    """-> (yogunlasma sonucu, son fiyat). Hata olursa sonuc yine doner (durum/uyari ile)."""
    if d is None:
        d, last = gunluk(sym, extra)
    last = float(last) if last else d[-1]["c"]
    try:
        z, _ = masa_bolgeleri(d, sym, last)
    except Exception:
        z = None
    return Y.yogunlasma(sym, YDIR, zones=z), last


def foto_gonder(yol, baslik, reply_to=None, chat=KANAL, token=None, dry=None):
    """sendPhoto (multipart). Yalniz ForexBot grubu ya da verilen sohbet (SS botunun yanit verdigi sohbet).
    -> message_id | True (dry) | False."""
    dry = (os.environ.get("MASA_DRYRUN") == "1") if dry is None else dry
    if dry:
        print(f"----- DRY-RUN FOTO (chat {chat}, {yol}) -----\n{baslik}\n-----", flush=True)
        return True
    tok = (token or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not tok or not os.path.exists(yol):
        return False
    sinir = uuid.uuid4().hex
    _hedefler = [{}]
    if not reply_to:   # zamanlanmis rutin grafik -> Islem Analizi + General; SS yanit grafigi (reply_to) ayni konuda kalir
        _hedefler = _rutin_hedefler(chat)
        baslik = _analiz_ekleri(baslik)
    _sonuc = False
    for _hedef in _hedefler:
        alanlar = {"chat_id": str(chat), "caption": baslik[:1024]}
        alanlar.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
        if reply_to:
            alanlar["reply_to_message_id"] = str(reply_to); alanlar["allow_sending_without_reply"] = "true"
        govde = b""
        for k, v in alanlar.items():
            govde += f"--{sinir}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
        govde += f"--{sinir}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{os.path.basename(yol)}\"\r\nContent-Type: image/png\r\n\r\n".encode()
        govde += open(yol, "rb").read() + f"\r\n--{sinir}--\r\n".encode()
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=govde,
                                         headers={"Content-Type": f"multipart/form-data; boundary={sinir}"})
            r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
            if r.get("ok") and _sonuc is False:
                _sonuc = str(r["result"]["message_id"])
        except Exception as e:
            M.log("foto hatasi: " + M.redact(type(e).__name__ + " " + str(e))[:150], "ek_dongu")
    return _sonuc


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
