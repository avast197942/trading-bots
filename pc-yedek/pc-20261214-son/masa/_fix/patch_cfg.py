import io
d = r"C:\Users\ad\kaya\masa\\"
f = open(d + "feeds.txt", encoding="utf-8").read()
assert "Google News Gold" not in f
f = f.replace("FXStreet | https://www.fxstreet.com/rss\n", "# FXStreet: reset by SNI/DPI filter in Turkiye even via DoH (checked 2026-11-18); kept, masa_net probes it every 3h and skips it quietly while blocked.\nFXStreet | https://www.fxstreet.com/rss\n", 1)
f = f.rstrip("\n") + """

# ---- Added 2026-11-18 (each checked from this PC with items returned) ----
Federal Reserve Speeches | https://www.federalreserve.gov/feeds/speeches.xml
BBC Business | http://feeds.bbci.co.uk/news/business/rss.xml
Yahoo Finance Multi | https://feeds.finance.yahoo.com/rss/2.0/headline?s=GC=F,^IXIC,BTC-USD,EURUSD=X&region=US&lang=en-US
Nasdaq.com Markets | https://www.nasdaq.com/feed/rssoutbound?category=Markets
WSJ Markets | https://feeds.content.dowjones.io/public/rss/RSSMarketsMain
Bloomberg Markets | https://feeds.bloomberg.com/markets/news.rss
ActionForex | https://www.actionforex.com/feed/
Cointelegraph | https://cointelegraph.com/rss
Oilprice | https://oilprice.com/rss/main
Google News Gold | https://news.google.com/rss/search?q=gold+price+OR+XAUUSD+when:1d&hl=en-US&gl=US&ceid=US:en
Google News Fed ECB | https://news.google.com/rss/search?q=Fed+OR+FOMC+OR+Powell+OR+ECB+OR+Lagarde+when:1d&hl=en-US&gl=US&ceid=US:en
Google News Macro | https://news.google.com/rss/search?q=CPI+OR+NFP+OR+payrolls+OR+%22Treasury+yields%22+when:1d&hl=en-US&gl=US&ceid=US:en
Google News EURUSD | https://news.google.com/rss/search?q=EURUSD+OR+%22euro+dollar%22+OR+%22US+dollar%22+when:1d&hl=en-US&gl=US&ceid=US:en
Google News Nasdaq | https://news.google.com/rss/search?q=Nasdaq+OR+%22S%26P+500%22+OR+%22Wall+Street%22+when:1d&hl=en-US&gl=US&ceid=US:en
Google News Bitcoin | https://news.google.com/rss/search?q=bitcoin+when:1d&hl=en-US&gl=US&ceid=US:en
"""
open(d + "feeds.txt", "w", encoding="utf-8", newline="\n").write(f)

k = open(d + "keywords.txt", encoding="utf-8").read()
assert "dollar index" not in k
inc = """
# ----- Added 2026-11-18: dollar / macro / equities / crypto / energy -----
dollar index | EURUSD,XAU
us dollar | EURUSD,XAU
u.s. dollar | EURUSD,XAU
dollar | EURUSD,XAU
greenback | EURUSD,XAU
dxy | EURUSD,XAU
safe haven | XAU
safe-haven | XAU
central bank | XAU,EURUSD
bank of england | EURUSD,XAU
bank of japan | XAU,EURUSD
boj | XAU,EURUSD
pboc | XAU
recession | XAU,US100,EURUSD
jobs report | XAU,US100,EURUSD
labor market | XAU,US100,EURUSD
jolts | XAU,US100,EURUSD
adp | XAU,US100,EURUSD
pmi | XAU,US100,EURUSD
consumer confidence | XAU,US100,EURUSD
consumer sentiment | XAU,US100,EURUSD
durable goods | XAU,US100,EURUSD
treasuries | XAU,US100,EURUSD
yield curve | XAU,US100,EURUSD
rate expectations | XAU,US100,EURUSD
rate futures | XAU,US100,EURUSD
wall street | US100
s&p 500 | US100
dow jones | US100
stock market | US100
stock futures | US100
oil price | XAU,US100
oil prices | XAU,US100
opec+ | XAU,US100
crypto | BTC
cryptocurrency | BTC
crypto market | BTC
"""
exc = """
# ----- Added 2026-11-18: single-stock / personal-finance filler -----
stocks to buy
stock to buy
best stocks
penny stock
dividend stock
motley fool
zacks
should you buy
retirement
mortgage rates
credit card
social security
insurance
personal finance
savings account
dollar general
dollar tree
dollar shave
million-dollar
billion-dollar
million dollar
billion dollar
"""
k = k.replace("\n[exclude]", inc + "\n[exclude]", 1)
k = k.replace("\n[priority]", exc + "\n[priority]", 1)
open(d + "keywords.txt", "w", encoding="utf-8", newline="\n").write(k)
print("cfg ok")
