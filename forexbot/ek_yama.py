# -*- coding: utf-8 -*-
"""Ek gönderim yollarını yamalar (idempotent, önce yedek alır):
  masa\\ek_ortak.py        foto_gonder : zamanlanmış yoğunlaşma grafiği -> İşlem Analizi + General; SS yanıt grafiği (reply_to) değişmez
  masa\\masa_tutarlilik.py send        : 'saatlik' hedefi -> İşlem Analizi + General
  ..\\saatlik_rapor.py     telegram    : -> İşlem Analizi + General + takvim etiketi + ABD 10Y
  ..\\veri_takip.py        gonder      : -> İşlem Analizi + General + takvim etiketi + ABD 10Y
Kullanım: python ek_yama.py [--deneme] [--geri-al]"""
import glob, os, shutil, sys, time

KOK = os.path.dirname(os.path.abspath(__file__))
UST = os.path.dirname(KOK)
IZ = "_rutin_hedefler"   # yama izi


def _ekle_yardimci(s):
    return s


YARDIMCI = '''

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
'''


def yama_foto(s):
    if IZ in s:
        return s, "zaten var"
    eski_bas = '    alanlar = {"chat_id": str(chat), "caption": baslik[:1024]}\n'
    if eski_bas not in s:
        return None, "foto_gonder alanlar satırı bulunamadı"
    a = s.index(eski_bas)
    son_iz = '        M.log("foto hatasi: " + M.redact(type(e).__name__ + " " + str(e))[:150], "ek_dongu")\n        return False\n'
    b = s.find(son_iz, a)
    if b < 0:
        return None, "foto_gonder sonu bulunamadı"
    b += len(son_iz)
    yeni = '''    _hedefler = [{}]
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
            govde += f"--{sinir}\\r\\nContent-Disposition: form-data; name=\\"{k}\\"\\r\\n\\r\\n{v}\\r\\n".encode("utf-8")
        govde += f"--{sinir}\\r\\nContent-Disposition: form-data; name=\\"photo\\"; filename=\\"{os.path.basename(yol)}\\"\\r\\nContent-Type: image/png\\r\\n\\r\\n".encode()
        govde += open(yol, "rb").read() + f"\\r\\n--{sinir}--\\r\\n".encode()
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=govde,
                                         headers={"Content-Type": f"multipart/form-data; boundary={sinir}"})
            r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
            if r.get("ok") and _sonuc is False:
                _sonuc = str(r["result"]["message_id"])
        except Exception as e:
            M.log("foto hatasi: " + M.redact(type(e).__name__ + " " + str(e))[:150], "ek_dongu")
    return _sonuc
'''
    return s[:a] + yeni + s[b:] + YARDIMCI, "foto_gonder: rutin grafik İşlem Analizi + General"


def yama_saatlik(s):
    if IZ in s:
        return s, "zaten var"
    eski = '''    body = json.dumps({"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}).encode()
    get(f"https://api.telegram.org/bot{tok}/sendMessage", data=body, headers={"Content-Type": "application/json"})
'''
    if eski not in s:
        return None, "saatlik telegram gövdesi bulunamadı"
    yeni = '''    text = _analiz_ekleri(text)
    for _hedef in _rutin_hedefler(chat):
        _p = {"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}
        _p.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
        body = json.dumps(_p).encode()
        get(f"https://api.telegram.org/bot{tok}/sendMessage", data=body, headers={"Content-Type": "application/json"})
'''
    s = s.replace(eski, yeni, 1)
    # masa klasoru sys.path'e
    if "kaya\", \"masa\")" not in s and "sys.path" not in s:
        s = 'import os as _o, sys as _s\n_m = _o.path.join(_o.path.expanduser("~"), "kaya", "masa")\nif _m not in _s.path:\n    _s.path.insert(0, _m)\n' + s
    return s + YARDIMCI, "saatlik_rapor: İşlem Analizi + General + etiket + 10Y"


def yama_veri(s):
    if IZ in s:
        return s, "zaten var"
    eski = '''    data = urllib.parse.urlencode({"chat_id": cid, "text": metin[:4000], "disable_web_page_preview": "true"}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=20).read()
'''
    if eski not in s:
        return None, "veri_takip gövdesi bulunamadı"
    yeni = '''    metin = _analiz_ekleri(metin)
    for _hedef in _rutin_hedefler(cid):
        _p = {"chat_id": cid, "text": metin[:4000], "disable_web_page_preview": "true"}
        _p.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
        data = urllib.parse.urlencode(_p).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=20).read()
'''
    s = s.replace(eski, yeni, 1)
    if "sys.path" in s and "masa" not in s.split("sys.path", 1)[1][:200]:
        pass
    s = 'import os as _o, sys as _s\n_m = _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "masa")\nif _m not in _s.path:\n    _s.path.insert(0, _m)\n' + s
    return s + YARDIMCI, "veri_takip: İşlem Analizi + General + etiket + 10Y"


def yama_tutarlilik(s):
    if IZ in s:
        return s, "zaten var"
    eski = """    for i in range(0, len(text), 4000):
        body = urllib.parse.urlencode({"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"}).encode()
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body), timeout=30).read().decode())
            ok = ok and bool(r.get("ok"))
        except Exception as e:
            M.log("telegram error: " + M.redact(type(e).__name__ + " " + str(e))[:150], "tutarlilik"); ok = False
    return ok
"""
    if eski not in s:
        return None, "tutarlilik saatlik gövdesi bulunamadı"
    yeni = """    text = _analiz_ekleri(text)
    for i in range(0, len(text), 4000):
        for _hedef in _rutin_hedefler(chat):
            _p = {"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"}
            _p.update({k: v for k, v in _hedef.items() if k == "message_thread_id"})
            body = urllib.parse.urlencode(_p).encode()
            try:
                r = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body), timeout=30).read().decode())
                ok = ok and bool(r.get("ok"))
            except Exception as e:
                M.log("telegram error: " + M.redact(type(e).__name__ + " " + str(e))[:150], "tutarlilik"); ok = False
    return ok
"""
    return s.replace(eski, yeni, 1) + YARDIMCI, "tutarlilik saatlik: İşlem Analizi + General + etiket + 10Y"


DOSYALAR = [
    (os.path.join(KOK, "ek_ortak.py"), yama_foto),
    (os.path.join(UST, "saatlik_rapor.py"), yama_saatlik),
    (os.path.join(UST, "veri_takip.py"), yama_veri),
    (os.path.join(KOK, "masa_tutarlilik.py"), yama_tutarlilik),
]


def main(argv):
    deneme = "--deneme" in argv
    if "--geri-al" in argv:
        for yol, _ in DOSYALAR:
            ys = sorted(glob.glob(yol + ".yedek-ek-*"))
            if ys:
                shutil.copy2(ys[-1], yol); print("geri yüklendi:", yol)
        return 0
    hata = 0
    for yol, fn in DOSYALAR:
        if not os.path.isfile(yol):
            print(os.path.basename(yol), ": yok, atlandı"); continue
        s = open(yol, encoding="utf-8").read()
        yeni, durum = fn(s)
        print(os.path.basename(yol), ":", durum)
        if yeni is None:
            hata += 1; continue
        if yeni == s:
            continue
        try:
            compile(yeni, yol, "exec")
        except SyntaxError as e:
            print("  HATA: derlenmiyor", e); hata += 1; continue
        if not deneme:
            shutil.copy2(yol, yol + ".yedek-ek-" + time.strftime("%Y%m%d-%H%M%S"))
            with open(yol, "w", encoding="utf-8", newline="") as f:
                f.write(yeni)
    return hata


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
