# -*- coding: utf-8 -*-
"""Setup Tarayıcı /kontrol kancası (ForexBot dinleyicisi grafik_ss_telegram.py için).
Yalnızca Setup Tarayıcı konusu (14965) içindeki /kontrol mesajlarını yakalar; diğer her şey aynen eski akışa gider.
Analiz ayrı süreçte (izole setup_tarayici klasörü) yapılır; dinleyici beklemez. Hata olursa dinleyici etkilenmez."""
import json, os, re, subprocess, threading, time

KONU = 14965
SETUP = os.path.join(os.path.expanduser("~"), "kaya", "setup_tarayici")
_KOMUT = re.compile(r"^/kontrol(?:@\w+)?(\s|$)", re.I)

def _konu(msg):
    return msg.get("message_thread_id") if msg.get("is_topic_message") else None

def _calistir(istek):
    try:
        d = os.path.join(SETUP, "state"); os.makedirs(d, exist_ok=True)
        yol = os.path.join(d, f"kontrol_istek_{int(time.time() * 1000)}.json")
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(istek, f, ensure_ascii=False)
        uv = os.path.join(os.path.expanduser("~"), ".local", "bin", "uv.exe")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", MASA_HOME=os.path.join(os.path.expanduser("~"), "kaya", "masa"))
        subprocess.run([uv, "run", "--python", "3.11", "--no-project", "--with", "tzdata", "--with", "truststore", "--with", "certifi",
                        "python", os.path.join(SETUP, "forexbot", "setup_kontrol.py"), yol],
                       cwd=SETUP, env=env, timeout=600, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try: os.remove(yol)
        except Exception: pass
    except Exception:
        pass

def yakala(bot, msg):
    """-> True ise mesaj işlendi (eski akış çalışmaz)."""
    try:
        if _konu(msg) != KONU:
            return False
        metin = (msg.get("text") or msg.get("caption") or "").strip()
        if not _KOMUT.match(metin):
            return False
        if (msg.get("chat") or {}).get("id") != -1004294339593:
            return False
        uid = (msg.get("from") or {}).get("id")
        try:
            yetkili = bool(bot.yetkili(uid)) or ((msg.get("sender_chat") or {}).get("id") == -1004294339593)
        except Exception:
            yetkili = uid == 680205596
        if not yetkili:
            return True
        rp = msg.get("reply_to_message") or {}
        istek = {"metin": metin, "alinti": (rp.get("text") or rp.get("caption") or ""), "chat": msg["chat"]["id"], "mid": msg.get("message_id")}
        threading.Thread(target=_calistir, args=(istek,), daemon=True).start()
        return True
    except Exception:
        return False

def kur(cls):
    if getattr(cls, "_setup_kontrol_kurulu", False):
        return cls
    org = cls.isle
    def isle(self, msg, *a, **kw):
        if not kw.get("test_foto") and yakala(self, msg):
            return None
        return org(self, msg, *a, **kw)
    cls.isle = isle
    cls._setup_kontrol_kurulu = True
    return cls
