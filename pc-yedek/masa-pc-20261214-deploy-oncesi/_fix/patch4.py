p = r"C:\Users\ad\kaya\masa\masa_net.py"
s = open(p, encoding="utf-8").read()
old = '''    last = None
    for i in range(2):
        try:
            return _plain_get(url, timeout)
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404, 410):
                break
            time.sleep(1)'''
assert old in s
new = '''    last = None
    gate = _GATE if host in _SERIAL_HOSTS else None
    for i in range(3):
        try:
            if gate:
                with gate:           # one request at a time + short gap (Google News rate-limits bursts)
                    time.sleep(1.5)
                    return _plain_get(url, timeout)
            return _plain_get(url, timeout)
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404, 410):
                break
            time.sleep(4 if e.code == 429 else 1)'''
s = s.replace(old, new, 1)
s = s.replace("_LOCK = threading.Lock()", "_LOCK = threading.Lock()\n_GATE = threading.Lock()\n_SERIAL_HOSTS = {\"news.google.com\"}", 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
