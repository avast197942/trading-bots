"""ForexBot "bot durdu" kontrolu (GitHub Actions, ucretsiz).

PC'deki "ForexBot Heartbeat" gorevi 5 dk'da bir gizli gist'e hb.json yazar.
Bu betik hb.json'u okur:
  - ilk heartbeat hic gelmediyse (kurulu=false) hicbir sey yapmaz.
  - son saglikli sinyal ESIK_DK'dan eskiyse ve bu kesinti icin henuz uyari gitmediyse: kurucuya ozel mesaj (1 kez).
  - uyari verilmisken sinyal yeniden tazeyse: "tekrar calisiyor" mesaji (1 kez).
Uyari durumu ayni gist'teki durum.json'da tutulur. Telegram'a yalnizca --gonder ile gonderir.
Ortam: HEARTBEAT_GH_TOKEN, HEARTBEAT_GIST_ID, TELEGRAM_BOT_TOKEN, (istege bagli) UYARI_CHAT_ID (varsayilan kurucu 680205596), ESIK_DK (20).
"""
import json, os, sys, time, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

TSI = timezone(timedelta(hours=3))
KURUCU = "680205596"


def gh(method, path, token, body=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                          "User-Agent": "forexbot-heartbeat"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def gist_oku(gid, token):
    g = gh("GET", f"/gists/{gid}", token)
    out = {}
    for ad in ("hb.json", "durum.json"):
        f = g["files"].get(ad)
        try:
            out[ad] = json.loads(f["content"]) if f and f.get("content") else {}
        except Exception:
            out[ad] = {}
    return out


def gist_yaz(gid, token, ad, veri):
    gh("PATCH", f"/gists/{gid}", token, {"files": {ad: {"content": json.dumps(veri, ensure_ascii=False, indent=1)}}})


def tg_gonder(token, chat, metin):
    data = urllib.parse.urlencode({"chat_id": chat, "text": metin}).encode()
    with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data), timeout=30) as r:
        return json.loads(r.read().decode()).get("ok", False)


def tsi(ts):
    return datetime.fromtimestamp(ts, TSI).strftime("%d.%m.%Y %H:%M")


def sure(dk):
    dk = int(dk)
    return f"{dk // 60} saat {dk % 60} dk" if dk >= 60 else f"{dk} dk"


def karar(hb, durum, simdi, esik_dk):
    """Donus: (eylem, yeni_durum, metin). eylem: None | 'uyari' | 'toparlanma'."""
    if not hb or not hb.get("kurulu"):
        return None, durum, "ilk heartbeat henuz gelmedi; bekleniyor"
    son_ok = hb.get("son_ok_unix") or hb.get("ilk_unix") or 0
    if not son_ok:
        return None, durum, "heartbeat kaydi eksik; bekleniyor"
    yas_dk = (simdi - son_ok) / 60.0
    uyarida = bool(durum.get("uyari"))
    if yas_dk > esik_dk and not uyarida:
        neden = hb.get("neden") or "sinyal yok (PC kapali, internet yok veya gorev durmus)"
        kontrol = hb.get("son_kontrol_unix") or 0
        if kontrol and (simdi - kontrol) / 60.0 <= esik_dk:
            neden = hb.get("neden") or neden  # PC ayakta, heartbeat gorevi calisiyor ama bot sagliksiz
        metin = ("⚠️ ForexBot durmuş görünüyor.\n"
                 f"Son sağlıklı sinyal: {tsi(son_ok)} TSİ ({sure(yas_dk)} önce).\n"
                 f"Durum: {neden}\n"
                 "Ana bilgisayar kapalı olabilir ya da bot çalışmıyor olabilir.")
        return "uyari", {"uyari": True, "uyari_unix": int(simdi), "son_ok_unix": int(son_ok)}, metin
    if yas_dk <= esik_dk and uyarida:
        bas = durum.get("uyari_unix")
        ek = f"\nKesinti süresi: yaklaşık {sure((simdi - bas) / 60.0)}." if bas else ""
        metin = f"✅ ForexBot tekrar çalışıyor. ({tsi(simdi)} TSİ){ek}"
        return "toparlanma", {"uyari": False, "toparlanma_unix": int(simdi)}, metin
    return None, durum, f"degisiklik yok (sinyal yasi {yas_dk:.0f} dk, uyari={'var' if uyarida else 'yok'})"


def main():
    gonder = "--gonder" in sys.argv
    esik = float(os.environ.get("ESIK_DK", "20"))
    gid, tok = os.environ.get("HEARTBEAT_GIST_ID", ""), os.environ.get("HEARTBEAT_GH_TOKEN", "")
    if not gid or not tok:
        print("HEARTBEAT_GIST_ID / HEARTBEAT_GH_TOKEN yok; cikiliyor"); return 0
    try:
        g = gist_oku(gid, tok)
    except Exception as e:
        print("gist okunamadi:", type(e).__name__); return 0  # gecici hata -> yanlis uyari yok
    hb, durum = g["hb.json"], g["durum.json"]
    eylem, yeni, metin = karar(hb, durum, time.time(), esik)
    if not eylem:
        print(metin); return 0
    print(f"eylem={eylem}")
    print(metin)
    if not gonder:
        print("(kuru calisma: gonderilmedi)"); return 0
    bt = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("UYARI_CHAT_ID") or KURUCU
    if not bt:
        print("TELEGRAM_BOT_TOKEN yok"); return 1
    try:
        ok = tg_gonder(bt, chat, metin)
    except Exception as e:
        print("telegram gonderilemedi:", type(e).__name__); return 1
    if ok:
        gist_yaz(gid, tok, "durum.json", yeni)  # yalnizca gonderim basariliysa durum degisir -> sonraki kontrolde tekrar dener
        print("gonderildi, durum guncellendi")
        return 0
    print("telegram ok=false"); return 1


if __name__ == "__main__":
    sys.exit(main())
