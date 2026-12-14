p = r"C:\Users\ad\kaya\masa\masa_news.py"
s = open(p, encoding="utf-8").read()
a = s.index("GN_BLOCK = (")
b = s.index("\n", a)
s = s[:a] + 'GN_ALLOW = ("reuters", "bloomberg", "cnbc", "wall street journal", "wsj", "financial times", "marketwatch", "yahoo finance", "coindesk", "cointelegraph", "fxstreet", "barron", "forbes", "kitco", "bbc", "associated press", "ap news", "guardian", "fortune", "business insider", "investing.com", "axios", "politico", "al jazeera", "tradingview", "fox business", "seeking alpha", "the block", "decrypt", "bitcoin magazine", "morningstar", "nasdaq", "mining.com", "anadolu", "abc news", "cbs news", "nbc news", "kiplinger", "investopedia", "ing think", "dailyfx", "fxempire", "actionforex", "the economist", "new york times", "washington post", "cnn", "ft.com", "yahoo")' + s[b:]
old = 'if any(x in (it.get("pub") or "").lower() for x in GN_BLOCK):'
assert old in s
s = s.replace(old, 'if not any(x in (it.get("pub") or "").lower() for x in GN_ALLOW):', 1)
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
