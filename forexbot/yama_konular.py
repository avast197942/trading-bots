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


def yama_masa_lib(s):
    if IZ in s:
        return s, "zaten var"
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
    return s[:j] + TG_EK.format(ind=p.group(1)) + s[j:], "tg_send: konu parametresi + thread/protect eklendi"


HEDEF = {"grafik_ss_telegram.py": yama_dinleyici, "islem_kontrol_telegram.py": yama_dinleyici, "masa_lib.py": yama_masa_lib}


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
