import ssl, urllib.request, truststore, re, concurrent.futures as cf
ctx=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
U={
"BBC Business":"http://feeds.bbci.co.uk/news/business/rss.xml",
"Guardian Business":"https://www.theguardian.com/business/rss",
"Cointelegraph":"https://cointelegraph.com/rss",
"BitcoinMag":"https://bitcoinmagazine.com/feed",
"Decrypt":"https://decrypt.co/feed",
"Fed speeches":"https://www.federalreserve.gov/feeds/speeches.xml",
"Fed monetary":"https://www.federalreserve.gov/feeds/press_monetary.xml",
"BLS":"https://www.bls.gov/feed/bls_latest.rss",
"BEA":"https://apps.bea.gov/rss/rss.xml",
"Treasury":"https://home.treasury.gov/news/press-releases/feed",
"Yahoo multi":"https://feeds.finance.yahoo.com/rss/2.0/headline?s=GC=F,^IXIC,BTC-USD,EURUSD=X&region=US&lang=en-US",
"Yahoo rssindex":"https://finance.yahoo.com/news/rssindex",
"GNews gold":"https://news.google.com/rss/search?q=gold+price+OR+XAUUSD+when:1d&hl=en-US&gl=US&ceid=US:en",
"GNews fed":"https://news.google.com/rss/search?q=Fed+OR+FOMC+OR+Powell+OR+ECB+OR+Lagarde+when:1d&hl=en-US&gl=US&ceid=US:en",
"GNews nasdaq":"https://news.google.com/rss/search?q=Nasdaq+OR+%22S%26P+500%22+OR+%22Wall+Street%22+when:1d&hl=en-US&gl=US&ceid=US:en",
"GNews btc":"https://news.google.com/rss/search?q=bitcoin+when:1d&hl=en-US&gl=US&ceid=US:en",
"GNews eurusd":"https://news.google.com/rss/search?q=EURUSD+OR+%22euro+dollar%22+OR+%22US+dollar%22+when:1d&hl=en-US&gl=US&ceid=US:en",
"GNews macro":"https://news.google.com/rss/search?q=CPI+OR+NFP+OR+payrolls+OR+%22Treasury+yields%22+when:1d&hl=en-US&gl=US&ceid=US:en",
"Nasdaq.com":"https://www.nasdaq.com/feed/rssoutbound?category=Markets",
"SeekingAlpha":"https://seekingalpha.com/market_currents.xml",
"Bloomberg mkts":"https://feeds.bloomberg.com/markets/news.rss",
"WSJ markets":"https://feeds.content.dowjones.io/public/rss/RSSMarketsMain",
"Oilprice":"https://oilprice.com/rss/main",
"Kitco":"https://www.kitco.com/rss/KitcoNews.xml",
"ActionForex":"https://www.actionforex.com/feed/",
"DailyForex":"https://www.dailyforex.com/rss/forexnews.xml",
"FXEmpire":"https://www.fxempire.com/api/v1/en/articles/rss/news",
"ForexCrunch":"https://www.forexcrunch.com/feed/",
"Coindesk":"https://www.coindesk.com/arc/outboundfeeds/rss/",
"Investing.com":"https://www.investing.com/rss/news.rss",
"MarketWatch Top":"https://feeds.marketwatch.com/marketwatch/topstories/",
"CNBC Economy":"https://www.cnbc.com/id/20910258/device/rss/rss.html",
"ECB":"https://www.ecb.europa.eu/rss/press.html",
"EIA":"https://www.eia.gov/rss/todayinenergy.xml",
}
def g(kv):
    n,u=kv
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0 (masa-news)"}),timeout=20,context=ctx)
        b=r.read().decode("utf-8","ignore")
        c=len(re.findall(r"<(?:item|entry)[ >]",b)); d=re.findall(r"<(?:pubDate|published|updated|dc:date)>([^<]+)<",b)
        return n,"OK",c,(d[0] if d else "-")
    except Exception as e: return n,type(e).__name__,str(e)[:50],""
with cf.ThreadPoolExecutor(8) as ex:
    for x in ex.map(g,U.items()): print(*x,sep=" | ")
