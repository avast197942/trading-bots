# -*- coding: utf-8 -*-
"""ForexBot grubu konu kurulumu (BİR KEZ; tekrar çalıştırmak güvenli / idempotent).
Ne yapar:
  1) Grubun 'Konular' (forum) olduğunu ve botun yönetici + 'Konuları yönet' yetkisi olduğunu kontrol eder.
  2) Eksik konuları açar: 📰 Haberler, 📊 İşlem Analizi, 💬 Sohbet  (createForumTopic). Var olan kimlikler (state/konular.json
     ya da KONU_*_ID ortam değişkenleri) yeniden AÇILMAZ.
  3) Kimlikleri state/konular.json'a yazar ve ekrana basar.
  4) (varsayılan) Haberler ve İşlem Analizi konularını 'kapalı' yapar: yalnızca yöneticiler (kurucu + bot) yazabilir.
     İstemezseniz:  --acik-birak
Kullanım:
  python kurulum_konular.py --deneme        (yalnızca kontrol; hiçbir şey açmaz/yazmaz)
  python kurulum_konular.py                 (kurar)
  python kurulum_konular.py --sabitle       (+ her konuya kısa açıklama mesajı gönderip sabitler)
Elle açtıysanız: konu bağlantısındaki sayı = kimlik (t.me/c/<grup>/<KİMLİK>). Ortama KONU_HABERLER_ID / KONU_ISLEM_ANALIZI_ID /
KONU_SOHBET_ID yazın ya da:  python kurulum_konular.py --elle haberler=12 islem_analizi=14 sohbet=16
"""
import json
import os
import sys
import urllib.parse
import urllib.request

import telegram_konular as TK

ACIKLAMA = {
    "haberler": "📰 Bu konu yalnızca haber akışı içindir. Mesaj yazılmaz.",
    "islem_analizi": "📊 İşlem tavsiyeleri, sinyaller ve kurucunun SS analizleri. Bot mesajları korumalıdır (iletilemez/kaydedilemez). "
                     "Yalnızca kurucu SS atar.",
    "sohbet": "💬 Sohbet + analiz talepleri: enstrüman grafiğinin SS'ini atın, bot analiz eder (başlığa 2h / 4h / 1D yazabilirsiniz). "
              "Araştırma amaçlıdır, yatırım tavsiyesi değildir.",
}


def api(tok, method, **p):
    body = urllib.parse.urlencode({k: v for k, v in p.items() if v is not None}).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}", data=body), timeout=30)
        return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"ok": False, "description": f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "description": type(e).__name__}


def main(argv):
    deneme = "--deneme" in argv
    d = TK._load(TK.DOSYA, {})
    d.setdefault("konular", {})
    if "--elle" in argv:
        for a in argv[argv.index("--elle") + 1:]:
            if "=" in a:
                k, v = a.split("=", 1)
                if k in TK.KONULAR and v.strip().lstrip("-").isdigit():
                    d["konular"][k] = int(v)
        cfg_chat = TK.ayar()["chat"]
        d["chat"] = cfg_chat or d.get("chat")
        if not deneme:
            TK._save(TK.DOSYA, d)
        print("Elle kaydedildi:", json.dumps(d, ensure_ascii=False))
        return 0
    tok = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    cfg = TK.ayar()
    chat = cfg["chat"]
    if not tok or not chat:
        print("HATA: TELEGRAM_BOT_TOKEN ve FOREXBOT_KANAL_ID gerekli (ortamda yok)."); return 2
    me = api(tok, "getMe")
    if not me.get("ok"):
        print("HATA: getMe başarısız:", me.get("description")); return 3
    bot = me["result"]
    g = api(tok, "getChat", chat_id=chat)
    if not g.get("ok"):
        print("HATA: grup okunamadı:", g.get("description")); return 3
    g = g["result"]
    print(f"Grup: {g.get('title')} ({chat}) | Konular açık mı: {bool(g.get('is_forum'))}")
    if not g.get("is_forum"):
        print("HATA: Grupta 'Konular' (Topics) kapalı. Telegram > grup ayarları > Konular'ı açın, sonra tekrar çalıştırın."); return 4
    u = api(tok, "getChatMember", chat_id=chat, user_id=bot["id"])
    u = u.get("result") or {}
    yetki = {k: bool(u.get(k)) for k in ("can_manage_topics", "can_delete_messages", "can_pin_messages")}
    print(f"Bot @{bot.get('username')}: durum {u.get('status')} | " + ", ".join(f"{k}={v}" for k, v in yetki.items()))
    if u.get("status") != "administrator" or not yetki["can_manage_topics"]:
        print("HATA: Botu yönetici yapın ve 'Konuları yönet' yetkisini verin (silme ve sabitleme de önerilir)."); return 5
    if not yetki["can_delete_messages"]:
        print("UYARI: 'Mesaj silme' yetkisi yok: yanlış konuya atılan üye SS'leri silinemez, yalnızca not düşülür.")
    d["chat"] = chat
    if cfg["kurucu"]:
        d["kurucu"] = sorted(cfg["kurucu"])
    for ad, (isim, renk, env) in TK.KONULAR.items():
        mevcut = cfg["konular"].get(ad)
        if mevcut:
            d["konular"][ad] = mevcut
            print(f"  {isim}: zaten var (kimlik {mevcut}) - atlandı")
            continue
        if deneme:
            print(f"  {isim}: AÇILACAK (deneme: açılmadı)"); continue
        r = api(tok, "createForumTopic", chat_id=chat, name=isim, icon_color=renk)
        if not r.get("ok"):
            print(f"  {isim}: AÇILAMADI: {r.get('description')}"); continue
        tid = r["result"]["message_thread_id"]
        d["konular"][ad] = tid
        TK._save(TK.DOSYA, d)          # her konudan sonra kaydet (yarıda kesilirse tekrar açılmaz)
        print(f"  {isim}: açıldı (kimlik {tid})")
        if "--sabitle" in argv:
            m = api(tok, "sendMessage", chat_id=chat, message_thread_id=tid, text=ACIKLAMA[ad])
            if m.get("ok") and yetki["can_pin_messages"]:
                api(tok, "pinChatMessage", chat_id=chat, message_id=m["result"]["message_id"], disable_notification="true")
    if not deneme:
        TK._save(TK.DOSYA, d)
        if "--acik-birak" not in argv:
            for ad in ("haberler", "islem_analizi"):
                tid = d["konular"].get(ad)
                if tid:
                    r = api(tok, "closeForumTopic", chat_id=chat, message_thread_id=tid)
                    ok = r.get("ok") or "TOPIC_NOT_MODIFIED" in str(r.get("description"))
                    print(f"  {TK.KONULAR[ad][0]}: {'kapalı (yalnızca yöneticiler yazar)' if ok else 'kapatılamadı: ' + str(r.get('description'))}")
    print("\nKimlikler (" + TK.DOSYA + "):")
    for ad, (isim, _, env) in TK.KONULAR.items():
        print(f"  {env}={d['konular'].get(ad, '')}    # {isim}")
    print("GitHub Actions raporu için depo secret'ı: TELEGRAM_THREAD_ID=" + str(d["konular"].get("islem_analizi", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
