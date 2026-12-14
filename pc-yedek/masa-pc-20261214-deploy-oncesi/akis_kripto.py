"""Akis-Kripto botu (KA-20): kaldirac (fonlama), acik pozisyon, agresif alim-satim (taker), long/short, BTC dominansi, opsiyon. 15 dk. Emir YOK.
Her veri icin iki kaynak: Binance -> OKX (-> Bybit/Coinbase). Deribit PC'den erisilemiyor (25.11.2026 testi) -> opsiyon icin OKX.
Cikti: state\\akis_kripto.json"""
import sys, time
import akis_lib as A

HIST = "akis_kripto_gecmis.json"


def klines(sym, used):
    okx = {"BTCUSDT": "BTC-USDT", "ETHUSDT": "ETH-USDT"}[sym]; cb = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD"}[sym]
    return A.fetch_first([("Binance", lambda: A.binance_klines(sym, "15m", 200)), ("OKX", lambda: A.okx_klines(okx, "15m", 200)),
                          ("Coinbase", lambda: A.coinbase_klines(cb, 900))], sym, used)


def funding(coin, used):
    def bn():
        return float(A.jget(f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={coin}USDT")["lastFundingRate"]) * 100

    def ok():
        return float(A.jget(f"https://www.okx.com/api/v5/public/funding-rate?instId={coin}-USDT-SWAP")["data"][0]["fundingRate"]) * 100

    def bb():
        return float(A.jget(f"https://api.bybit.com/v5/market/tickers?category=linear&symbol={coin}USDT")["result"]["list"][0]["fundingRate"]) * 100
    return A.fetch_first([("Binance", bn), ("OKX", ok), ("Bybit", bb)], f"fonlama_{coin}", used)


def oi_deg(coin, used, hist):
    """4 saatlik acik pozisyon degisimi (%)."""
    def bn():
        r = A.jget(f"https://fapi.binance.com/futures/data/openInterestHist?symbol={coin}USDT&period=15m&limit=17")
        return (float(r[-1]["sumOpenInterest"]) / float(r[0]["sumOpenInterest"]) - 1) * 100

    def ok():
        v = float(A.jget(f"https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId={coin}-USDT-SWAP")["data"][0]["oiCcy"])
        h = hist.setdefault(f"oi_{coin}", []); h.append([int(time.time()), v]); hist[f"oi_{coin}"] = h[-60:]
        eski = [x for x in h if x[0] <= time.time() - 4 * 3600 + 600]
        return (v / eski[-1][1] - 1) * 100 if eski else None
    return A.fetch_first([("Binance", bn), ("OKX", ok)], f"oi_{coin}", used)


def taker(coin, used):
    """Son 1 saat agresif alim/satim orani (>1 alici baskin)."""
    def bn():
        r = A.jget(f"https://fapi.binance.com/futures/data/takerlongshortRatio?symbol={coin}USDT&period=15m&limit=4")
        b = sum(float(x["buyVol"]) for x in r); s = sum(float(x["sellVol"]) for x in r)
        return b / s if s else None

    def ok():
        r = A.jget(f"https://www.okx.com/api/v5/rubik/stat/taker-volume?ccy={coin}&instType=CONTRACTS&period=5m")["data"][:12]
        s = sum(float(x[1]) for x in r); b = sum(float(x[2]) for x in r)
        return b / s if s else None
    return A.fetch_first([("Binance", bn), ("OKX", ok)], f"taker_{coin}", used)


def longshort(coin, used):
    def bn():
        return float(A.jget(f"https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol={coin}USDT&period=15m&limit=1")[0]["longShortRatio"])

    def ok():
        return float(A.jget(f"https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy={coin}&period=5m")["data"][0][1])
    return A.fetch_first([("Binance", bn), ("OKX", ok)], f"ls_{coin}", used)


def dominans(used):
    return A.fetch_first([("CoinGecko", lambda: A.jget("https://api.coingecko.com/api/v3/global")["data"]["market_cap_percentage"]["btc"]),
                          ("CoinPaprika", lambda: float(A.jget("https://api.coinpaprika.com/v1/global")["bitcoin_dominance_percentage"]))], "dominans", used)


def opsiyon(used):
    """BTC opsiyon put/call (acik pozisyon) orani. OKX -> Deribit."""
    def ok():
        d = A.jget("https://www.okx.com/api/v5/rubik/stat/option/open-interest-volume-ratio?ccy=BTC&period=8H")["data"][0]
        return {"pc_oi": float(d[1]), "kaynak_not": "OKX OI/hacim P/C"}

    def dr():
        r = A.jget("https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option", timeout=12)["result"]
        p = sum(x.get("open_interest", 0) for x in r if x["instrument_name"].endswith("-P"))
        c = sum(x.get("open_interest", 0) for x in r if x["instrument_name"].endswith("-C"))
        return {"pc_oi": p / c if c else None, "kaynak_not": "Deribit"}
    return A.fetch_first([("OKX", ok), ("Deribit", dr)], "opsiyon", used)


def coin_skor(coin, b, used, hist, ethbtc4=None):
    p4, p24 = A.degisim(b, 4), A.degisim(b, 24)
    th4, th24 = (0.5, 1.5) if coin == "BTC" else (0.7, 2.0)
    fr = funding(coin, used); oi = oi_deg(coin, used, hist); tk = taker(coin, used); ls = longshort(coin, used)
    p = A.isaret(p4, th4) + A.isaret(p24, th24)
    n = [f"{coin} 4s {A.pct(p4)}, 24s {A.pct(p24)}"]
    if oi is not None and p4 is not None:
        if oi > 1 and p4 > 0.3:
            p += 1; n.append(f"fiyat↑ + açık pozisyon↑ ({A.pct(oi)}): yeni para giriyor")
        elif oi > 1 and p4 < -0.3:
            p -= 1; n.append(f"fiyat↓ + açık pozisyon↑ ({A.pct(oi)}): short birikiyor")
        elif oi < -1:
            n.append(f"açık pozisyon {A.pct(oi)}: pozisyon kapanıyor (akış zayıf)")
    if tk is not None:
        if tk > 1.08:
            p += 1; n.append(f"taker alım/satım {tk:.2f}".replace(".", ",") + " (alıcı baskın)")
        elif tk < 0.92:
            p -= 1; n.append(f"taker alım/satım {tk:.2f}".replace(".", ",") + " (satıcı baskın)")
    if fr is not None:
        if fr > 0.03:
            p -= 1; n.append(f"fonlama {fr:.4f}% (kalabalık long, kontra)".replace(".", ","))
        elif fr < -0.01:
            p += 1; n.append(f"fonlama {fr:.4f}% (kalabalık short, kontra)".replace(".", ","))
    if ethbtc4 is not None and coin == "ETH":
        p += A.isaret(ethbtc4, 0.5); n.append(f"ETH/BTC 4s {A.pct(ethbtc4)}")
    return A.skor_kaydi(p * 0.7, n), {"fonlama_pct": fr, "oi_4s": oi, "taker_1s": tk, "long_short": ls, "p4": p4, "p24": p24}


def main():
    t0 = time.time(); used = {}; hist = A.oku(HIST)
    btc, eth = klines("BTCUSDT", used), klines("ETHUSDT", used)
    if not btc:
        A.heartbeat("akis_kripto", False, "BTC verisi yok"); return 1
    eb = None
    if eth:
        m = {x["t"]: x["c"] for x in btc}
        r = [{"t": x["t"], "c": x["c"] / m[x["t"]]} for x in eth if x["t"] in m]
        eb = A.degisim(r, 4) if len(r) > 20 else None
    skor, ek = {}, {}
    skor["BTC"], ek["BTC"] = coin_skor("BTC", btc, used, hist)
    if eth:
        skor["ETH"], ek["ETH"] = coin_skor("ETH", eth, used, hist, eb)
    dom = dominans(used)
    if dom is not None:
        h = hist.setdefault("dom", []); h.append([int(time.time()), dom]); hist["dom"] = h[-200:]
        eski = [x for x in h if x[0] <= time.time() - 24 * 3600 + 900]
        ek["dominans"] = round(dom, 2); ek["dominans_24s"] = round(dom - eski[-1][1], 2) if eski else None
    ek["opsiyon"] = opsiyon(used)
    ek["eth_btc_4s"] = eb
    bag = A.oku("akis_baglam.json")
    ek["stablecoin_7g"] = (bag.get("stablecoin") or {}).get("degisim_7g_pct")
    rot = []
    if ek.get("dominans_24s") is not None and abs(ek["dominans_24s"]) >= 0.3:
        rot.append("altcoinlerden BTC'ye" if ek["dominans_24s"] > 0 else "BTC'den altcoinlere")
    if eb is not None and abs(eb) >= 0.8:
        rot.append("BTC'den ETH'ye" if eb > 0 else "ETH'den BTC'ye")
    ek["rotasyon"] = rot
    A.yaz(HIST, hist)
    A.bot_kaydet("akis_kripto", skor, ek, used, t0)
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_kripto", main))
