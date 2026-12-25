# -*- coding: utf-8 -*-
"""veri_beklenti ortak Telegram gönderimi (25.12.2026).

- Düz metin gönderir (parse_mode yok) -> özel karakterler 400 Bad Request üretmez.
- 4096 karakter sınırına karşı mesajı satırlardan güvenle böler.
- Geçici hatalarda (429, 5xx, ağ/zaman aşımı) bekleyip yeniden dener; 429'da Telegram'ın retry_after değerine uyar.
- Kalıcı hatalarda (400/403 vb.) Telegram'ın açıklamasını günlüğe yazar (token asla yazılmaz).
- Kapalı forum konusu: yönetici olan bot kapalı konuya yazabilir; yine de "TOPIC_CLOSED" gelirse konu bir kez
  yeniden açılıp gönderim tekrar denenir (bot can_manage_topics yetkisine sahip)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

LIMIT = 4000


def parcala(metin, limit=LIMIT):
    metin = metin or ""
    if len(metin) <= limit:
        return [metin]
    parcalar, mevcut = [], ""
    for satir in metin.split("\n"):
        while len(satir) > limit:
            if mevcut:
                parcalar.append(mevcut)
                mevcut = ""
            parcalar.append(satir[:limit])
            satir = satir[limit:]
        aday = satir if not mevcut else mevcut + "\n" + satir
        if len(aday) > limit:
            parcalar.append(mevcut)
            mevcut = satir
        else:
            mevcut = aday
    if mevcut:
        parcalar.append(mevcut)
    return parcalar


def _cagir(tok, yontem, params, timeout=25):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{tok}/{yontem}",
        data=urllib.parse.urlencode(params).encode("utf-8"),
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "error_code": e.code, "description": f"HTTP {e.code}"}


def _tek_gonder(tok, params, deneme=4, uyku=time.sleep, log=print):
    konu_acildi = False
    son = ""
    for i in range(deneme):
        try:
            d = _cagir(tok, "sendMessage", params)
        except Exception as e:  # ağ / zaman aşımı
            son = f"{type(e).__name__}"
            uyku(2 * (i + 1))
            continue
        if d.get("ok"):
            return d["result"].get("message_id")
        kod = d.get("error_code")
        aciklama = str(d.get("description", ""))
        son = f"{kod}: {aciklama}"
        if kod == 429:
            bekle = (d.get("parameters") or {}).get("retry_after", 3)
            uyku(min(int(bekle) + 1, 60))
            continue
        if kod and int(kod) >= 500:
            uyku(2 * (i + 1))
            continue
        if "TOPIC_CLOSED" in aciklama.upper() and not konu_acildi and params.get("message_thread_id"):
            konu_acildi = True
            r = _cagir(tok, "reopenForumTopic", {"chat_id": params["chat_id"], "message_thread_id": params["message_thread_id"]})
            log(f"[Telegram] konu kapalıydı, yeniden açma: {'OK' if r.get('ok') else r.get('description')}")
            if r.get("ok"):
                continue
        break
    raise RuntimeError(f"Telegram gönderimi başarısız ({son})")


def gonder(tok, metin, chat_id, thread_id, uyku=time.sleep, log=print):
    """Mesajı (gerekirse bölerek) gönderir; mesaj kimliklerini döndürür."""
    if not tok:
        raise RuntimeError("TELEGRAM_BOT_TOKEN bulunamadı.")
    ids = []
    for p in parcala(metin):
        params = {"chat_id": str(chat_id), "text": p, "disable_web_page_preview": "true"}
        if thread_id:
            params["message_thread_id"] = str(thread_id)
        ids.append(_tek_gonder(tok, params, uyku=uyku, log=log))
    return ids
