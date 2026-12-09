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
    return yeni2, d1 + " | " + d2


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
