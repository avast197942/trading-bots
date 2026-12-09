"""KA-20 veri kaynagi testi (PC'den). Her veri icin birincil + ikinci kaynak. Sonuc: state\\akis_kaynaklar.json
Kullanim: akis_kaynak_test.py"""
import json, os, sys, time
from datetime import date, timedelta
import akis_lib as A, masa_lib as M

Y = "https://query1.finance.yahoo.com/v8/finance/chart/{}?interval=15m&range=1d"
d0 = (date.today() - timedelta(days=10)).isoformat()


def jk(*keys):
    def f(b):
        j = json.loads(b.decode("utf-8", "replace"))
        for k in keys:
            j = j[k]
        return str(j)[:60]
    return f


def ychk(b):
    m = json.loads(b)["chart"]["result"][0]["meta"]
    return f"{m.get('symbol')} {m.get('regularMarketPrice')}"


def cnchk(b):
    rows = json.loads(b)["FormattedQuoteResult"]["FormattedQuote"]
    return " ".join(f"{r['symbol']}={r.get('last')}" for r in rows)[:120]


def txt(n=60):
    return lambda b: b[:n].decode("utf-8", "replace").replace("\n", " ")


def lenchk(b):
    j = json.loads(b)
    return f"{len(j)} kayit" if isinstance(j, list) else str(list(j)[:4])


C = A.CNBC_URL
T = [
    # kategori, kaynak, url, kontrol
    ("Altin 15dk", "Yahoo GC=F", Y.format("GC%3DF"), ychk),
    ("Altin 15dk", "CNBC @GC.1 / XAU=", C.format(s="%40GC.1%7CXAU%3D"), cnchk),
    ("Altin 15dk", "Binance PAXGUSDT (vekil)", "https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval=15m&limit=2", lenchk),
    ("Gumus 15dk", "Yahoo SI=F", Y.format("SI%3DF"), ychk),
    ("Gumus 15dk", "CNBC @SI.1 / XAG=", C.format(s="%40SI.1%7CXAG%3D"), cnchk),
    ("Nasdaq 15dk", "Yahoo NQ=F", Y.format("NQ%3DF"), ychk),
    ("Nasdaq 15dk", "CNBC @ND.1 / .NDX", C.format(s="%40ND.1%7C.NDX"), cnchk),
    ("S&P 15dk", "Yahoo ES=F", Y.format("ES%3DF"), ychk),
    ("DXY 15dk", "Yahoo DX-Y.NYB", Y.format("DX-Y.NYB"), ychk),
    ("DXY 15dk", "CNBC .DXY", C.format(s=".DXY"), cnchk),
    ("Majorler 15dk", "Yahoo EURUSD=X", Y.format("EURUSD%3DX"), ychk),
    ("Majorler 15dk", "CNBC EUR= JPY= GBP=", C.format(s="EUR%3D%7CJPY%3D%7CGBP%3D%7CAUDJPY%3D"), cnchk),
    ("AUDJPY 15dk", "Yahoo AUDJPY=X", Y.format("AUDJPY%3DX"), ychk),
    ("ABD 10y 15dk", "Yahoo ^TNX", Y.format("%5ETNX"), ychk),
    ("ABD 2y/10y/30y", "CNBC US2Y US10Y US30Y", C.format(s="US2Y%7CUS10Y%7CUS30Y%7CUS5Y"), cnchk),
    ("ABD 30y 15dk", "Yahoo ^TYX", Y.format("%5ETYX"), ychk),
    ("ABD 2y vadeli", "Yahoo ZT=F", Y.format("ZT%3DF"), ychk),
    ("ABD getiri gunluk", "ABD Hazine par getiri CSV", f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{date.today().year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={date.today().year}&page&_format=csv", txt(80)),
    ("Reel faiz gunluk", "ABD Hazine reel getiri CSV", f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{date.today().year}/all?type=daily_treasury_real_yield_curve&field_tdr_date_value={date.today().year}&page&_format=csv", txt(80)),
    ("Reel faiz gunluk", "FRED DFII10", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10", txt(60)),
    ("VIX", "Yahoo ^VIX", Y.format("%5EVIX"), ychk),
    ("VIX", "CNBC .VIX", C.format(s=".VIX%7C.VXN"), cnchk),
    ("VXN/GVZ/MOVE", "Yahoo ^VXN", Y.format("%5EVXN"), ychk),
    ("VXN/GVZ/MOVE", "Yahoo ^GVZ", Y.format("%5EGVZ"), ychk),
    ("VXN/GVZ/MOVE", "Yahoo ^MOVE", Y.format("%5EMOVE"), ychk),
    ("HYG/TLT", "Yahoo HYG", Y.format("HYG"), ychk),
    ("HYG/TLT", "CNBC HYG TLT", C.format(s="HYG%7CTLT"), cnchk),
    ("Bakir", "Yahoo HG=F", Y.format("HG%3DF"), ychk),
    ("BTC/ETH 15dk", "Binance spot", "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=15m&limit=2", lenchk),
    ("BTC/ETH 15dk", "OKX spot", "https://www.okx.com/api/v5/market/candles?instId=BTC-USDT&bar=15m&limit=2", jk("code")),
    ("BTC/ETH 15dk", "Coinbase", "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=900", lenchk),
    ("BTC/ETH 15dk", "Yahoo BTC-USD", Y.format("BTC-USD"), ychk),
    ("Fonlama", "Binance premiumIndex", "https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT", jk("lastFundingRate")),
    ("Fonlama", "OKX funding-rate", "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP", jk("code")),
    ("Fonlama", "Bybit tickers", "https://api.bybit.com/v5/market/tickers?category=linear&symbol=BTCUSDT", jk("retMsg")),
    ("Acik pozisyon", "Binance openInterestHist", "https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=15m&limit=2", lenchk),
    ("Acik pozisyon", "OKX open-interest", "https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP", jk("code")),
    ("Taker orani", "Binance takerlongshortRatio", "https://fapi.binance.com/futures/data/takerlongshortRatio?symbol=BTCUSDT&period=15m&limit=2", lenchk),
    ("Taker orani", "OKX taker-volume", "https://www.okx.com/api/v5/rubik/stat/taker-volume?ccy=BTC&instType=CONTRACTS&period=5m", jk("code")),
    ("Long/short", "Binance globalLongShort", "https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol=BTCUSDT&period=15m&limit=1", lenchk),
    ("Long/short", "OKX long-short", "https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy=BTC&period=5m", jk("code")),
    ("BTC dominansi", "CoinGecko global", "https://api.coingecko.com/api/v3/global", lambda b: str(round(json.loads(b)["data"]["market_cap_percentage"]["btc"], 2))),
    ("BTC dominansi", "CoinPaprika global", "https://api.coinpaprika.com/v1/global", jk("bitcoin_dominance_percentage")),
    ("Stablecoin", "DefiLlama", "https://stablecoins.llama.fi/stablecoincharts/all", lenchk),
    ("Stablecoin", "CoinGecko tether+usdc", "https://api.coingecko.com/api/v3/simple/price?ids=tether,usd-coin&vs_currencies=usd&include_market_cap=true", txt(80)),
    ("Opsiyon BTC", "Deribit DVOL", f"https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=3600&start_timestamp={int((time.time()-7200)*1000)}&end_timestamp={int(time.time()*1000)}", jk("result")),
    ("Opsiyon BTC", "Deribit book summary", "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option", lambda b: f"{len(json.loads(b)['result'])} opsiyon"),
    ("COT", "CFTC Socrata (altin)", "https://publicreporting.cftc.gov/resource/72hh-3qpy.json?$limit=1&$order=report_date_as_yyyy_mm_dd%20DESC&$where=cftc_contract_market_code=%27088691%27", lenchk),
    ("COT", "CFTC metin dosyasi", "https://www.cftc.gov/dea/newcot/f_disagg.txt", txt(60)),
    ("ETF akisi", "Farside BTC", "https://farside.co.uk/btc/", lambda b: "IBIT var" if b"IBIT" in b else "IBIT yok"),
    ("ETF akisi", "Yahoo IBIT/GLD hacim", Y.format("IBIT"), ychk),
    ("Korku endeksi", "alternative.me", "https://api.alternative.me/fng/?limit=1", txt(80)),
    # FF JSON/XML burada test edilmez (429 riski); ortak onbellek masa_lib.ff_raw ile saatte en fazla 1 indirme.
    ("Fed bilanco", "FRED WALCL", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=WALCL", txt(40)),
    ("TGA", "FRED WTREGEN", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=WTREGEN", txt(40)),
    ("TGA", "Fiscal Data DTS", "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance?sort=-record_date&page[size]=3", txt(80)),
    ("RRP", "NY Fed API", f"https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate={d0}", txt(80)),
    ("RRP", "FRED RRPONTSYD", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=RRPONTSYD", txt(40)),
    ("Ihale talebi", "Fiscal Data auctions", "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?sort=-auction_date&page[size]=3", txt(80)),
    ("Ihale talebi", "TreasuryDirect", "https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&days=14", lenchk),
    ("Fed karar", "FRED DFEDTARU", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU", txt(40)),
    ("Fed ton", "Fed basin RSS", "https://www.federalreserve.gov/feeds/press_monetary.xml", txt(60)),
    ("Fed ton", "Fed konusma RSS", "https://www.federalreserve.gov/feeds/speeches.xml", txt(60)),
    ("ECB karar", "ECB Data API DFR", "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?lastNObservations=1&format=jsondata", lambda b: "ok" if b"observations" in b else "?"),
    ("BoC karar", "BoC Valet", "https://www.bankofcanada.ca/valet/observations/V39079/json?recent=1", txt(80)),
    ("BoE karar", "BoE IADB Bank Rate", "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Jan/2026&Dateto=now&SeriesCodes=IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N", txt(60)),
    ("TCMB karar", "TCMB site", "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo", lambda b: "ok" if len(b) > 5000 else "kisa"),
    ("JGB 10y", "CNBC JP10Y", C.format(s="JP10Y%7CDE10Y%7CGB10Y"), cnchk),
    ("JGB 10y", "Japonya MoF CSV", "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv", txt(40)),
    ("Telegram", "api.telegram.org", "https://api.telegram.org/", lambda b: "ok"),
]


def main():
    out = []
    for kat, ad, url, chk in T:
        t0 = time.time()
        try:
            b = A.get(url, timeout=25)
            r = chk(b); ok = True
        except Exception as e:
            r = f"{type(e).__name__} {str(e)[:60]}"; ok = False
            if "HTTPError" in r and getattr(e, "code", None) == 404 and ad == "api.telegram.org":
                ok, r = True, "ok (404 kok)"
        out.append({"kat": kat, "kaynak": ad, "ok": ok, "sonuc": M.redact(r), "sn": round(time.time() - t0, 1)})
        print(f"{'OK ' if ok else 'XX '} {kat:18} | {ad:28} | {out[-1]['sn']:5}s | {out[-1]['sonuc'][:90]}", flush=True)
    M.save_json(os.path.join(M.STATE_DIR, "akis_kaynaklar.json"), {"ts": M.now().isoformat(timespec="seconds"), "sonuc": out})
    return 0


if __name__ == "__main__":
    sys.exit(main())
