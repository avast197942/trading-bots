"""Baglam botu (KA-20): yavas veriler (gunluk/haftalik). Sinyal URETMEZ; birlestiricide guveni +/- bir kademe degistirir.
- COT (CFTC Socrata Legacy; yedek CFTC metin dosyasi): altin, gumus, Euro FX, Nasdaq mini, Bitcoin (CME), Dolar endeksi -> spekulatif net ve haftalik degisim
- Stablecoin arzi (DefiLlama; yedek CoinGecko USDT+USDC piyasa degeri) 7 gunluk degisim
- Spot BTC ETF akisi (Farside tablo; resmi API yok, tek kaynak) son 5 gun
- Korku-acgozluluk (alternative.me), reel faiz (faiz_bot'tan)
Calisma: gunde 1 (08:30) + cumartesi 00:30 (COT cuma 23:30 TSI yayinlanir). Cikti: state\\akis_baglam.json"""
import csv, io, json, re, sys, time
from datetime import datetime
import akis_lib as A, masa_lib as M

COT = {"XAUUSD": ("088691", "Altın"), "XAGUSD": ("084691", "Gümüş"), "EURUSD": ("099741", "Euro FX"), "US100": ("209742", "Nasdaq mini"),
       "BTC": ("133741", "Bitcoin CME"), "DXY": ("098662", "Dolar endeksi")}


def cot_socrata(kod):
    u = ("https://publicreporting.cftc.gov/resource/6dca-aqww.json?$limit=2&$order=report_date_as_yyyy_mm_dd%20DESC"
         f"&$where=cftc_contract_market_code=%27{kod}%27")
    r = A.jget(u)
    net = [float(x["noncomm_positions_long_all"]) - float(x["noncomm_positions_short_all"]) for x in r]
    oi = float(r[0]["open_interest_all"])
    return {"tarih": r[0]["report_date_as_yyyy_mm_dd"][:10], "net": net[0], "hafta_degisim": net[0] - net[1] if len(net) > 1 else None,
            "net_oi_pct": round(net[0] / oi * 100, 1) if oi else None, "kaynak": "CFTC Socrata"}


_TXT = {}


def cot_txt(kod):
    if "t" not in _TXT:
        _TXT["t"] = list(csv.reader(io.StringIO(A.get("https://www.cftc.gov/dea/newcot/deafut.txt", timeout=40).decode("latin-1"))))
    for r in _TXT["t"]:
        if len(r) > 10 and r[3].strip() == kod:
            # legacy: [7]=OI, [8]=noncomm long, [9]=noncomm short
            oi, l, s = float(r[7]), float(r[8]), float(r[9])
            return {"tarih": r[2].strip(), "net": l - s, "hafta_degisim": None, "net_oi_pct": round((l - s) / oi * 100, 1) if oi else None, "kaynak": "CFTC metin (haftalık değişim yok)"}
    return None


def stablecoin(used):
    def ll():
        d = A.jget("https://stablecoins.llama.fi/stablecoincharts/all")
        v = [float(x["totalCirculatingUSD"]["peggedUSD"]) for x in d[-8:]]
        return {"toplam_milyar": round(v[-1] / 1e9, 1), "degisim_7g_pct": round((v[-1] / v[0] - 1) * 100, 2), "kaynak": "DefiLlama"}

    def cg():
        d = A.jget("https://api.coingecko.com/api/v3/simple/price?ids=tether,usd-coin&vs_currencies=usd&include_market_cap=true")
        tot = sum(x["usd_market_cap"] for x in d.values())
        h = A.oku("akis_baglam.json").get("stable_gecmis", [])
        h.append([int(time.time()), tot])
        eski = [x for x in h if x[0] <= time.time() - 7 * 86400 + 3 * 3600]
        return {"toplam_milyar": round(tot / 1e9, 1), "degisim_7g_pct": round((tot / eski[-1][1] - 1) * 100, 2) if eski else None, "kaynak": "CoinGecko USDT+USDC", "_h": h[-60:]}
    return A.fetch_first([("DefiLlama", ll), ("CoinGecko", cg)], "stablecoin", used)


def farside(used):
    def fs():
        s = A.get("https://farside.co.uk/btc/").decode("utf-8", "replace")
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S)
        out = []
        for r in rows:
            cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
            if cells and re.match(r"\d{1,2} \w{3} \d{4}", cells[0]):
                tot = cells[-1].replace(",", "")
                neg = tot.startswith("(")
                tot = tot.strip("()")
                try:
                    v = float(tot) * (-1 if neg else 1)
                except ValueError:
                    continue
                out.append((cells[0], v))
        if not out:
            return None
        son5 = out[-5:]
        return {"son_gun": son5[-1][0], "son_gun_milyon_usd": son5[-1][1], "toplam_5g_milyon_usd": round(sum(v for _, v in son5), 1), "kaynak": "Farside"}
    return A.fetch_first([("Farside", fs)], "etf_btc", used)


def main():
    t0 = time.time(); used = {}
    st = A.oku("akis_baglam.json")
    cot = {}
    for sym, (kod, ad) in COT.items():
        v = A.fetch_first([("CFTC Socrata", lambda k=kod: cot_socrata(k)), ("CFTC metin", lambda k=kod: cot_txt(k))], "cot_" + sym, used)
        if v:
            v["ad"] = ad; cot[sym] = v
    st["cot"] = cot
    sc = stablecoin(used)
    if sc:
        st["stable_gecmis"] = sc.pop("_h", st.get("stable_gecmis", []))
        st["stablecoin"] = sc
    st["etf_btc"] = farside(used)
    try:
        fg = A.jget("https://api.alternative.me/fng/?limit=1")["data"][0]
        st["korku"] = {"deger": int(fg["value"]), "sinif": fg["value_classification"], "kaynak": "alternative.me"}; used["korku"] = "alternative.me"
    except Exception as e:
        used["korku"] = f"YOK ({type(e).__name__})"
    faiz = A.oku("faiz.json")
    # sembol bazli baglam egilimi (-1/0/+1) ve gerekce
    eg = {}

    def cotyon(sym, ters=False):
        c = cot.get(sym)
        if not c or c.get("hafta_degisim") is None:
            return 0, None
        d = c["hafta_degisim"]; s = 1 if d > 0 else -1 if d < 0 else 0
        return (-s if ters else s), f"COT {c['ad']} spekülatif net haftalık {d:+,.0f} kontrat".replace(",", ".")
    for sym in ("XAUUSD", "XAGUSD", "EURUSD", "US100", "BTC"):
        y, n = cotyon(sym); neden = [n] if n else []
        if sym == "XAUUSD":
            r5 = (faiz.get("reel10") or {}).get("degisim_5g_bp")
            if r5 is not None and abs(r5) >= 8:
                y += -1 if r5 > 0 else 1; neden.append(f"reel faiz 5g {r5:+.0f} bp")
        if sym == "BTC":
            e = st.get("etf_btc") or {}
            if e.get("toplam_5g_milyon_usd") is not None:
                y += 1 if e["toplam_5g_milyon_usd"] > 200 else -1 if e["toplam_5g_milyon_usd"] < -200 else 0
                neden.append(f"spot ETF 5g {e['toplam_5g_milyon_usd']:+,.0f} mn USD".replace(",", "."))
            s7 = (st.get("stablecoin") or {}).get("degisim_7g_pct")
            if s7 is not None:
                y += 1 if s7 > 0.5 else -1 if s7 < -0.5 else 0; neden.append(f"stablecoin arzı 7g {A.pct(s7)}")
        eg[sym] = {"yon": max(-1, min(1, y)), "neden": neden}
    eg["ETH"] = dict(eg["BTC"])
    eg["DXY"] = {"yon": cotyon("DXY")[0], "neden": [x for x in [cotyon("DXY")[1]] if x]}
    st["egilim"] = eg
    st["ts"] = M.now().isoformat(timespec="seconds"); st["kaynak"] = used
    A.yaz("akis_baglam.json", st)
    eksik = [k for k, v in used.items() if str(v).startswith("YOK")]
    A.heartbeat("akis_baglam", True, f"{len(cot)} COT, {round(time.time() - t0, 1)} sn" + (f"; eksik: {', '.join(eksik)}" if eksik else ""))
    A.log("akis_baglam: " + " ".join(f"{s}={v['yon']:+d}" for s, v in eg.items()) + f" eksik {eksik}", "akis")
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_baglam", main))
