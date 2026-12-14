p = r"C:\Users\ad\kaya\masa\masa_news.py"
s = open(p, encoding="utf-8").read()
old = '''        mid = send(text, reply_to=u.get("message_id") or None)
        if mid:'''
assert old in s
s = s.replace(old, '''        mid = send(text, reply_to=u.get("message_id") or None)
        if not mid and u.get("message_id"):   # original message not in this chat (older routing): post standalone with the headline
            mid = send(text + ("" if not str(u.get("message_id") or "").isdigit() else f"\\n\\u2022 {u.get('title_tr') or u.get('title') or ''}"), reply_to=None)
        if mid:''', 1)
old2 = '''            ok = bool(mid) and ok
'''
assert old2 in s
s = s.replace(old2, '''            ok = bool(mid) and ok
            if not mid:
                seen.pop(x.get("key"), None)   # failed send: forget it so the next run retries (no duplicates for the ones that went out)
''', 1)
old3 = '''    if ok:
        M.save_json(sp, st)
    M.log(f"news sent='''
assert old3 in s
s = s.replace(old3, '''    M.save_json(sp, st)
    M.log(f"news sent=''', 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patch2 ok")
