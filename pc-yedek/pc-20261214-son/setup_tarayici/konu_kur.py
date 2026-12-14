# -*- coding: utf-8 -*-
# "Setup Tarayici" konusu: state/konular.json icinde 'setup_tarayici' varsa onu kullanir, yoksa bir kez acar. Token yazdirilmaz.
import json, os, sys, urllib.parse, urllib.request
MASA = r"C:\Users\ad\kaya\masa"
KF = os.path.join(MASA, "state", "konular.json")
CHAT = "-1004294339593"
def token():
    t = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not t:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                t = str(winreg.QueryValueEx(k, "TELEGRAM_BOT_TOKEN")[0]).strip()
        except Exception: t = ""
    return t
def api(method, **p):
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (token(), method), data=urllib.parse.urlencode(p).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try: return json.loads(e.read().decode())
        except Exception: return {"ok": False, "description": "HTTP %s" % e.code}
    except Exception as e: return {"ok": False, "description": type(e).__name__}
def load():
    try: return json.load(open(KF, encoding="utf-8"))
    except Exception: return {}
d = load()
print("TOKEN var:", bool(token()), "| konular.json anahtarlari:", sorted((d.get("konular") or {}).keys()))
tid = (d.get("konular") or {}).get("setup_tarayici")
if tid:
    print("KONU zaten var, kimlik:", tid)
else:
    if "--kur" in sys.argv:
        r = api("createForumTopic", chat_id=CHAT, name="🎯 Setup Tarayıcı")
        if not r.get("ok"):
            print("KONU ACILAMADI:", r.get("description")); sys.exit(1)
        tid = int(r["result"]["message_thread_id"])
        d = load()
        d.setdefault("konular", {})["setup_tarayici"] = tid
        d.setdefault("chat", CHAT)
        tmp = KF + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, KF)
        c = api("closeForumTopic", chat_id=CHAT, message_thread_id=tid)
        print("KONU ACILDI, kimlik:", tid, "| kapatildi:", bool(c.get("ok")))
    else:
        print("KONU yok (kurulmadi)")

