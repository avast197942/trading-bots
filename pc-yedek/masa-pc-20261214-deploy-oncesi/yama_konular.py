# -*- coding: utf-8 -*-
"""Konu (forum topic) kancalarını YEREL dosyalara uygular - idempotent, önce yedek alır. Analiz kodu değişmez.
  grafik_ss_telegram.py, islem_kontrol_telegram.py : 'class Bot' sonrasına tek blok: telegram_konular.sar(Bot)
  masa_lib.py (tg_send)                            : konu=None parametresi + message_thread_id/protect_content ekleme
Kullanım (masa klasöründe):
  python yama_konular.py --deneme      (ne yapacağını gösterir, yazmaz)
  python yama_konular.py               (uygular; yedek: yedek-konular-<zaman>\\)
  python yama_konular.py --geri-al     (en son yedeği geri yükler)
"""
import ast
import glob
import os
import re
import shutil
import sys
import time

KOK = os.path.dirname(os.path.abspath(__file__))
IZ = "telegram_konular"
HOOK = '''

try:   # konu (forum topic) yönlendirmesi - telegram_konular.py; konu ayarı yoksa hiçbir şey değişmez
    import telegram_konular as _TK
    _TK.sar(Bot)
except Exception:
    pass
'''
TG_EK = '''{ind}try:   # konu (forum topic): message_thread_id / protect_content - telegram_konular.py
{ind}    import telegram_konular as _TK
{ind}    payload.update(_TK.gonderim_param(chat, which, konu))
{ind}except Exception:
{ind}    pass
'''


def yama_dinleyici(s):
    if IZ in s:
        return s, "zaten var"
    for capa in ("\n\ndef kilit():", "\n\ndef main(", '\n\nif __name__ == "__main__":'):
        i = s.find(capa)
        if i > 0 and s.find("class Bot") >= 0 and s.find("class Bot") < i:
            return s[:i] + HOOK.rstrip("\n") + "\n" + s[i:], "kanca eklendi (" + capa.strip()[:12] + " öncesi)"
    return None, "ÇAPA BULUNAMADI (class Bot / def kilit / def main)"


KAYIT_EK = '''{ind}try:   # giden mesaj kaydı (Haberler konusu 47 saat sonra silinir) - telegram_konular.kaydet
{ind}    import telegram_konular as _TK2
{ind}    _TK2.kaydet(chat, r, payload)
{ind}except Exception:
{ind}    pass
'''


def yama_masa_lib(s):
    ek_kayit = ""
    if IZ in s and "_TK2.kaydet" in s:
        return s, "zaten var"
    if IZ in s:   # eski yama (konu var, kayıt kancası yok): yalnızca kayıt kancasını ekle
        m = re.search(r"^([ \t]+)ok = ok and bool\(r\.get\(\"ok\"\)\)\n", s, re.M)
        if not m:
            return None, "tg_send içinde 'ok = ok and bool(r.get(\"ok\"))' bulunamadı"
        return s[:m.end()] + KAYIT_EK.format(ind=m.group(1)) + s[m.end():], "tg_send: giden mesaj kaydı kancası eklendi"
    m = re.search(r"def tg_send\(([^)]*)\):", s)
    if not m:
        return None, "tg_send bulunamadı"
    imza = m.group(1)
    if "konu" not in imza:
        s = s[:m.start(1)] + imza.rstrip() + ", konu=None" + s[m.end(1):]
    gov = s[m.start():]
    p = re.search(r'^([ \t]+)payload = \{"chat_id": chat\b[^\n]*\n', gov, re.M)
    if not p:
        return None, "tg_send içinde 'payload = {\"chat_id\": chat' satırı bulunamadı"
    # payload sözlüğü birden çok satıra yayılabilir: kapanan '}' satırına kadar ilerle
    bas = m.start() + p.start()
    j = bas + len(p.group(0))
    blok = p.group(0)
    while blok.count("{") > blok.count("}"):
        nl = s.find("\n", j)
        blok += s[j:nl + 1]
        j = nl + 1
    yeni = s[:j] + TG_EK.format(ind=p.group(1)) + s[j:]
    m2 = re.search(r"^([ \t]+)ok = ok and bool\(r\.get\(\"ok\"\)\)\n", yeni, re.M)
    if m2:
        yeni = yeni[:m2.end()] + KAYIT_EK.format(ind=m2.group(1)) + yeni[m2.end():]
    return yeni, "tg_send: konu parametresi + thread/protect + giden mesaj kaydı eklendi"


TAKVIM_EK = """{ind}try:   # ekonomik takvim veri günü etiketi (ekonomik_takvim.py); haber konusuna eklenmez
{ind}    if konu != "haberler":
{ind}        import ekonomik_takvim as _EK
{ind}        text = _EK.ekle(text)
{ind}except Exception:
{ind}    pass
"""


def yama_takvim_tg(s):
    if "import ekonomik_takvim" in s:
        return s, "takvim kancası zaten var"
    m = re.search(r"^([ \t]+)if note and NOTE\b[^\n]*\n", s, re.M)
    if not m:
        return None, "tg_send içinde 'if note and NOTE' satırı bulunamadı"
    return s[:m.start()] + TAKVIM_EK.format(ind=m.group(1)) + s[m.start():], "tg_send: ekonomik takvim etiketi eklendi"


def yama_masa_lib_tam(s):
    yeni, d1 = yama_masa_lib(s)
    if yeni is None:
        return None, d1
    yeni2, d2 = yama_takvim_tg(yeni)
    if yeni2 is None:
        return None, d2
    yeni3, d3 = yama_hedefler(yeni2)
    if yeni3 is None:
        return None, d3
    yeni4, d4 = yama_us10y_tg(yeni3)
    if yeni4 is None:
        return None, d4
    return yeni4, d1 + " | " + d2 + " | " + d3 + " | " + d4


HEDEF_ESKI = """{ind}payload = {{"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"}}
{ind}try:   # konu (forum topic): message_thread_id / protect_content - telegram_konular.py
{ind}    import telegram_konular as _TK
{ind}    payload.update(_TK.gonderim_param(chat, which, konu))
{ind}except Exception:
{ind}    pass
"""
HEDEF_YENI = """{ind}_hedefler = [{{}}]
{ind}import os as _os, sys as _sys
{ind}_betik = _os.path.basename(_sys.argv[0] if _sys.argv else "").lower()
{ind}_haber_mi = konu == "haberler" or (not konu and any(x in _betik for x in ("haber", "news")))
{ind}try:   # konu (forum topic) hedefleri: haber -> yalniz Haberler; rutin analiz -> Islem Analizi + General - telegram_konular.py
{ind}    import telegram_konular as _TK
{ind}    _h = _TK.gonderim_hedefleri(chat, which, konu)
{ind}    if _h is not None:
{ind}        _hedefler = _h
{ind}    _haber_mi = _haber_mi or (not konu and _TK._haber_betigi())
{ind}except Exception:
{ind}    pass
{ind}if _haber_mi and not any(h.get("message_thread_id") for h in _hedefler):
{ind}    _hedefler = []          # haber, Haberler konusuna yonlendirilemiyor -> General'e dusmesin, gonderme
{ind}for _hedef in _hedefler:
{ind}    payload = {{"chat_id": chat, "text": text[i:i + 4000], "disable_web_page_preview": "true"}}
{ind}    payload.update(_hedef)
"""


def _girinti(s, pos):
    bas = s.rfind("\n", 0, pos) + 1
    return s[bas:pos] if s[bas:pos].strip() == "" else " " * 8


def yama_hedefler(s):
    """tg_send gonderim dongusunu hedef listesine cevirir (govde bir seviye iceri alinir)."""
    if "_hedefler" in s:
        return s, "hedef listesi zaten var"
    m = re.search(r'^([ \t]+)payload = \{"chat_id": chat, "text": text\[i:i \+ 4000\][^\n]*\n', s, re.M)
    if not m:
        return None, "tg_send icinde payload satiri bulunamadi"
    ind = m.group(1)
    # eski konu blogu
    eski = HEDEF_ESKI.format(ind=ind)
    if eski not in s:
        return None, "eski konu blogu bulunamadi (beklenen bicim degismis)"
    bas = s.index(eski)
    son = bas + len(eski)
    # dongu govdesinin sonu: 'except Exception as e:' blogu dahil, sonraki 'if ok and mid' satirina kadar
    bitis_m = re.compile(r"^" + ind[:-4] + r"if ok and mid is not None:", re.M).search(s, son)
    if not bitis_m:
        return None, "dongu sonu bulunamadi"
    govde = s[son:bitis_m.start()]
    yeni_govde = "".join(("    " + ln if ln.strip() else ln) for ln in govde.splitlines(True))
    return s[:bas] + HEDEF_YENI.format(ind=ind) + yeni_govde + s[bitis_m.start():], "tg_send: hedef listesi (haber->Haberler, analiz->Islem Analizi+General) eklendi"


US10Y_EK = """{ind}try:   # ABD 10Y tahvil satiri (us10y.py) - her analizde; haber konusuna eklenmez
{ind}    import os as _os10, sys as _sys10
{ind}    _b10 = _os10.path.basename(_sys10.argv[0] if _sys10.argv else "").lower()
{ind}    if konu != "haberler" and not (not konu and any(x in _b10 for x in ("haber", "news"))):
{ind}        import us10y as _U10
{ind}        text = _U10.ekle(text)
{ind}except Exception:
{ind}    pass
"""


def yama_us10y_tg(s):
    if "import us10y" in s:
        return s, "10Y kancasi zaten var"
    m = re.search(r"^([ \t]+)if note and NOTE\b[^\n]*\n", s, re.M)
    if not m:
        return None, "tg_send icinde 'if note and NOTE' satiri bulunamadi"
    # takvim kancasinin ardina (varsa) ekle: once takvim etiketi, sonra 10Y satiri
    t = re.search(r"^([ \t]+)try:   # ekonomik takvim veri g.n. etiketi.*?^\1    pass\n", s, re.M | re.S)
    pos = t.end() if t else m.start()
    ind = m.group(1)
    return s[:pos] + US10Y_EK.format(ind=ind) + s[pos:], "tg_send: ABD 10Y satiri eklendi"


def yama_haber(s):
    if 'konu="haberler"' in s:
        return s, "zaten var"
    yeni, n = re.subn(r'(M\.tg_send\([^\n]*?"levels")', r'\1, konu="haberler"', s)
    if n == 0:
        return None, 'M.tg_send(..., "levels") çağrısı bulunamadı'
    return yeni, f'haber gönderimleri Haberler konusuna yönlendirildi ({n} çağrı)'


HEDEF = {"grafik_ss_telegram.py": yama_dinleyici, "islem_kontrol_telegram.py": yama_dinleyici, "masa_lib.py": yama_masa_lib_tam, "masa_news.py": yama_haber}


def main(argv):
    deneme = "--deneme" in argv
    if "--geri-al" in argv:
        ys = sorted(glob.glob(os.path.join(KOK, "yedek-konular-*")))
        if not ys:
            print("yedek yok"); return 1
        for f in glob.glob(os.path.join(ys[-1], "*.py")):
            shutil.copy2(f, os.path.join(KOK, os.path.basename(f)))
            print("geri yüklendi:", os.path.basename(f))
        return 0
    if not os.path.isfile(os.path.join(KOK, "telegram_konular.py")):
        print("HATA: telegram_konular.py bu klasörde yok; önce indirin."); return 2
    yedek = os.path.join(KOK, "yedek-konular-" + time.strftime("%Y%m%d-%H%M%S"))
    hata, yazildi = 0, False
    for ad, fn in HEDEF.items():
        yol = os.path.join(KOK, ad)
        if not os.path.isfile(yol):
            print(f"{ad}: yok, atlandı"); continue
        s = open(yol, encoding="utf-8").read()
        yeni, durum = fn(s)
        print(f"{ad}: {durum}")
        if yeni is None:
            hata += 1; continue
        if yeni == s:
            continue
        try:
            ast.parse(yeni)
        except SyntaxError as e:
            print(f"  HATA: yamalı dosya derlenmiyor ({e}); dokunulmadı"); hata += 1; continue
        if deneme:
            continue
        os.makedirs(yedek, exist_ok=True)
        shutil.copy2(yol, os.path.join(yedek, ad))
        with open(yol, "w", encoding="utf-8", newline="") as f:
            f.write(yeni)
        yazildi = True
    if yazildi:
        print("yedek:", yedek)
    return 1 if hata else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
