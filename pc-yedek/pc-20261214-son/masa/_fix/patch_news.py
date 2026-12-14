import re, sys, io
p = r"C:\Users\ad\kaya\masa\masa_news.py"
s = open(p, encoding="utf-8").read()
assert "masa_net" not in s

s = s.replace("import masa_lib as M\n", "import concurrent.futures\nimport masa_lib as M\nimport masa_net as NET\n", 1)

old_fetch = '''    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (masa-news)"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=20).read())
'''
assert old_fetch in s
s = s.replace(old_fetch, '''    root = ET.fromstring(NET.get(url, 20))
''', 1)

old_outlet = '''    s = (source or "").lower()
    for key in ("cnbc", "marketwatch", "investinglive", "investing.com", "bloomberg",
                "wallstreetcn", "yahoo", "fxstreet", "coindesk"):'''
assert old_outlet in s
s = s.replace(old_outlet, '''    s = (source or "").lower()
    if s.endswith(" (google news)"):
        s = s[: -len(" (google news)")]
    for key in ("cnbc", "marketwatch", "investinglive", "investing.com", "bloomberg",
                "wallstreetcn", "yahoo", "fxstreet", "coindesk", "wsj", "wall street journal", "nasdaq",
                "bbc", "guardian", "cointelegraph", "actionforex", "oilprice", "decrypt", "reuters"):''', 1)

helpers = '''
def dup_story(a, b):
    """Stricter than same_story: used only to avoid sending the same story twice."""
    if not a or not b:
        return False
    if a == b:
        return True
    wa, wb = _content_words(a), _content_words(b)
    sh = wa & wb
    if len(sh) >= 4 and len(sh) / max(1, len(wa | wb)) >= 0.6:
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.8


GN_BLOCK = ("motley fool", "zacks", "simply wall st", "gurufocus", "investorplace", "tipranks", "marketbeat", "24/7 wall st")


def gnews_item(it):
    """Google News titles look like 'Headline - Publisher'; split the publisher off."""
    m = re.match(r"^(.*\\S)\\s+-\\s+([^-]{2,50})$", it["title"])
    if m:
        it["title"], it["pub"] = m.group(1).strip(), m.group(2).strip()
    return it


def _fetch_one(nu):
    try:
        return nu[0], fetch(nu[1]), None
    except Exception as e:
        return nu[0], None, e

'''
s = s.replace("\ndef main(argv):", helpers + "\ndef main(argv):", 1)

a = s.index('    seen = st["seen"]; new = []')
b = s.index("    new = new[:MAX_PER_RUN]\n") + len("    new = new[:MAX_PER_RUN]\n")
block = '''    seen = st["seen"]; new = []
    NET.init(M.STATE_DIR, log=lambda m: M.log(m, "news"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(_fetch_one, load_feeds()))
    known = st.setdefault("feeds_seen", [])
    for name, items, err in results:
        if isinstance(err, NET.Skipped):
            continue
        if err is not None:
            M.log(f"feed {name}: {type(err).__name__} {str(err)[:90]}", "news"); continue
        first_time = name not in known
        if first_time:
            known.append(name)
        gn = name.startswith("Google News")
        for it in items[:60]:
            if gn:
                it = gnews_item(it)
                if any(x in (it.get("pub") or "").lower() for x in GN_BLOCK):
                    continue
            srcname = f"{it['pub']} (Google News)" if it.get("pub") else name
            key = (it["link"] or it["title"])[:200]
            if key in seen:
                continue
            seen[key] = seen_rec(it.get("title") or "", srcname)
            if seed:
                continue
            if first_time and not it["dt"]:
                continue  # undated items of a feed seen for the first time: treat as backlog, do not send
            if it["dt"] and datetime.now(timezone.utc) - it["dt"] > timedelta(hours=MAX_AGE_H):
                continue
            low = " " + it["title"].lower() + " "
            if any(x in low for x in exc):
                continue
            tags = []
            for p, t in inc:
                if has(p, low):
                    tags += [x for x in t if x not in tags]
            if tags:
                it.update(tags=tags, src=srcname, source=srcname, prio=any(has(p, low) for p in pri),
                          priority=any(has(p, low) for p in pri), key=key)
                new.append(it)
    now_dt = datetime.now(timezone.utc)
    new.sort(key=lambda x: (not x["prio"], -(x["dt"] or now_dt).timestamp()))   # priority first, newest first
    cutoff_t = time.time() - 24 * 3600
    sent_norms = [v.get("norm") or "" for v in seen.values() if isinstance(v, dict) and v.get("sent") and seen_unix(v) > cutoff_t]
    uniq, uniq_norms = [], []
    for x in new:                                   # same story already sent (or earlier in this run) -> send once
        n = normalize_title(x["title"])
        if any(dup_story(n, o) for o in sent_norms) or any(dup_story(n, o) for o in uniq_norms):
            continue
        uniq.append(x); uniq_norms.append(n)
    new = uniq[:MAX_PER_RUN]
    new.sort(key=lambda x: (x["dt"] or now_dt))      # send oldest -> newest
'''
s = s[:a] + block + s[b:]

old_send = '''            if mid and mid is not True and isinstance(seen.get(x.get("key")), dict) and str(mid).isdigit():
                seen[x["key"]]["message_id"] = str(mid)
'''
assert old_send in s
s = s.replace(old_send, old_send + '''            if mid and isinstance(seen.get(x.get("key")), dict):
                seen[x["key"]]["sent"] = 1
''', 1)
s = s.replace('OFFICIAL_SOURCES = {"Federal Reserve", ', 'OFFICIAL_SOURCES = {"Federal Reserve", "Federal Reserve Speeches", ', 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
