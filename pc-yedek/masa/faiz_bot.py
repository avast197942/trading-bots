"""ABD Tahvil & Faiz botu (KA-20 / C). 15 dk'da bir. Emir YOK, yayin kapisi: ayar 'yayin_faiz_uyari' (ilk 2 hafta kapali = yalniz kayit).
- Getiriler: CNBC US2Y/US5Y/US10Y/US30Y (birincil) + Yahoo ^FVX/^TNX/^TYX ve Hazine gunluk CSV (yedek). 2s10s. 10y 15 dk'da >5 bp -> uyari.
- Reel faiz: ABD Hazine reel getiri CSV (yedek FRED DFII10). Gunluk.
- Merkez bankalari (Fed, ECB, BoE, BoJ, SNB, RBA, BoC, RBNZ, TCMB): Forex Factory takvimi (beklenti/onceki) + resmi oran kaynaklari
  (FRED DFEDTARU, ECB Data API, BoE IADB, BoC Valet, TCMB sitesi) -> karar/surpriz. BoJ/SNB/RBA/RBNZ icin resmi sayisal API dogrulanmadi: yalniz takvim.
- Carry: 2 yillik getiri farklari (US-DE, US-JP, US-GB, US-AU, US-CA) ve 24 saatlik degisim.
- Fed tonu: Fed RSS (para politikasi basin + konusmalar) -> ucretsiz yerel AI (LiteLLM/free_llm) sahin/guvercin puani.
- Ihale talebi: Fiscal Data auctions_query (bid-to-cover, son 6 ihale ortalamasina gore). Yedek: TreasuryDirect.
- Likidite: Fed bilanco (FRED WALCL), TGA (Fiscal Data DTS, yedek FRED WTREGEN), RRP (NY Fed API, yedek FRED RRPONTSYD).
- BoJ/JGB: CNBC JP10Y (yedek Japonya MoF CSV).
- 3* veri takvim botu (masa_data) ile ayni takvim + data.json durumunu okur; karar/veri karartmasini akis_lib.karartma uygular.
Cikti: state\\faiz.json, heartbeat_faiz_bot.txt. Kullanim: faiz_bot.py [--gunluk-zorla]"""
import csv, io, json, re, sys, time
from datetime import date, datetime, timedelta, timezone
import akis_lib as A, masa_lib as M

OUT = "faiz.json"
CN = ["US2Y", "US5Y", "US10Y", "US30Y", "DE2Y", "DE10Y", "GB2Y", "JP2Y", "JP10Y", "AU2Y", "CA2Y", "CH2Y", "NZ2Y"]


def fred_son(seri, n=10):
    t = A.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={seri}", timeout=40).decode()
    rows = [r for r in csv.reader(io.StringIO(t))][1:]
    rows = [(r[0], float(r[1])) for r in rows if len(r) > 1 and r[1] not in ("", ".")]
    return rows[-n:]


def hazine_csv(tur):
    y = date.today().year
    t = A.get(f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type={tur}&field_tdr_date_value={y}&page&_format=csv").decode()
    rows = list(csv.DictReader(io.StringIO(t)))
    return rows   # en yeni once


def getiriler(used, st):
    def cnbc():
        q = A.cnbc_quotes(CN)
        return {k: v for k, v in q.items()} if q.get("US10Y") else None

    def yahoo():
        out = {}
        for s, k in (("^FVX", "US5Y"), ("^TNX", "US10Y"), ("^TYX", "US30Y")):
            b = A.yahoo_bars(s, "15m", "1d")
            if b:
                out[k] = b[-1]["c"]
        try:
            r = hazine_csv("daily_treasury_yield_curve")[0]
            out["US2Y"] = float(r["2 Yr"]); out["_us2y_not"] = "Hazine günlük (" + r["Date"] + ")"
        except Exception:
            pass
        return out if out.get("US10Y") else None
    return A.fetch_first([("CNBC", cnbc), ("Yahoo+Hazine", yahoo)], "getiri", used)


def gecmis_deg(h, k, dk):
    """h: [[t, {k:v}]] -> dk dakika onceki degere gore bp degisim."""
    if not h:
        return None
    son = h[-1]
    hedef = son[0] - dk * 60
    eski = [x for x in h if x[0] <= hedef + 120 and k in x[1]]
    if not eski or k not in son[1]:
        return None
    return round((son[1][k] - eski[-1][1][k]) * 100, 1)


# ------------------------------------------------------------------ gunluk bilesenler
def reel(used):
    def hz():
        rows = hazine_csv("daily_treasury_real_yield_curve")
        v = [(r["Date"], float(r["10 YR"])) for r in rows[:7] if r.get("10 YR")]
        return {"son": v[0][1], "tarih": v[0][0], "degisim_5g_bp": round((v[0][1] - v[min(5, len(v) - 1)][1]) * 100, 1), "kaynak": "ABD Hazine"}

    def fr():
        v = fred_son("DFII10", 7)
        return {"son": v[-1][1], "tarih": v[-1][0], "degisim_5g_bp": round((v[-1][1] - v[max(0, len(v) - 6)][1]) * 100, 1), "kaynak": "FRED DFII10"}
    return A.fetch_first([("ABD Hazine", hz), ("FRED", fr)], "reel10", used)


def politika_oranlari(used):
    o = {}

    def put(ad, fn):
        try:
            v = fn()
            if v:
                o[ad] = v; used["oran_" + ad] = v["kaynak"]
        except Exception as e:
            used["oran_" + ad] = f"YOK ({type(e).__name__})"
    put("Fed", lambda: (lambda r: {"oran": r[-1][1], "tarih": r[-1][0], "kaynak": "FRED DFEDTARU (üst sınır)"})(fred_son("DFEDTARU", 3)))

    def ecb():
        d = A.jget("https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?lastNObservations=1&format=jsondata")
        s = d["dataSets"][0]["series"]; ob = s[list(s)[0]]["observations"]
        k = list(ob)[-1]
        return {"oran": float(ob[k][0]), "tarih": d["structure"]["dimensions"]["observation"][0]["values"][int(k)]["id"], "kaynak": "ECB Data API (mevduat)"}
    put("ECB", ecb)

    def boe():
        t = A.get("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Jan/2026&Dateto=now&SeriesCodes=IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N").decode()
        r = [x for x in csv.reader(io.StringIO(t)) if len(x) > 1][-1]
        return {"oran": float(r[1]), "tarih": r[0], "kaynak": "BoE IADB"}
    put("BoE", boe)

    def boc():
        r = A.jget("https://www.bankofcanada.ca/valet/observations/V39079/json?recent=1")["observations"][-1]
        return {"oran": float(r["V39079"]["v"]), "tarih": r["d"], "kaynak": "BoC Valet"}
    put("BoC", boc)

    def tcmb():
        s = A.get("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo", timeout=30).decode("utf-8", "replace")
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))
        m = re.findall(r"(\d{2}\.\d{2}\.\d{4})\s*-?\s*(\d{1,2}[.,]\d{1,2})", t)
        if not m:
            return None
        d, v = max(m, key=lambda x: datetime.strptime(x[0], "%d.%m.%Y"))
        return {"oran": float(v.replace(",", ".")), "tarih": d, "kaynak": "TCMB 1 hafta repo sayfası"}
    put("TCMB", tcmb)
    return o


def ihaleler(used):
    def fd():
        u = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?sort=-auction_date&page[size]=60"
             "&fields=auction_date,security_type,security_term,bid_to_cover_ratio,high_yield,inflation_index_security&filter=security_type:in:(Note,Bond)")
        d = [x for x in A.jget(u)["data"] if x.get("bid_to_cover_ratio") not in (None, "null", "") and x.get("inflation_index_security") != "Yes"]
        return d

    def td():
        d = A.jget("https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&days=400")
        return [{"auction_date": (x.get("auctionDate") or x.get("competitiveAuctionCloseDate") or x.get("issueDate") or "")[:10], "security_type": x["type"],
                 "security_term": x["securityTerm"], "bid_to_cover_ratio": x.get("bidToCoverRatio"), "high_yield": x.get("highYield")} for x in d
                if x.get("type") in ("Note", "Bond") and x.get("bidToCoverRatio") and x.get("inflationProtected") != "Yes" and x.get("floatingRate") != "Yes"]
    d = A.fetch_first([("TreasuryDirect", td), ("Fiscal Data", fd)], "ihale", used)
    if not d:
        return []
    out, seen = [], set()
    for x in d:
        k = x["security_term"]
        if k in seen:
            continue
        seen.add(k)
        once = [float(y["bid_to_cover_ratio"]) for y in d if y["security_term"] == k and y["auction_date"] < x["auction_date"]][:6]
        btc = float(x["bid_to_cover_ratio"]); ort = sum(once) / len(once) if once else None
        durum = "veri az" if not ort else ("güçlü talep" if btc >= ort * 1.04 else "zayıf talep" if btc <= ort * 0.96 else "normal")
        out.append({"vade": k, "tarih": x["auction_date"], "btc": btc, "ort6": round(ort, 2) if ort else None, "faiz": x.get("high_yield"), "durum": durum})
    out.sort(key=lambda z: z["tarih"], reverse=True)
    return out[:5]


def likidite(used):
    L = {}

    def walcl():
        v = fred_son("WALCL", 3); return {"son": v[-1][1] / 1000, "onceki": v[-2][1] / 1000, "tarih": v[-1][0]}
    L["fed_bilanco"] = A.fetch_first([("FRED WALCL", walcl)], "fed_bilanco", used)

    def tga_dts():
        u = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance?sort=-record_date&page[size]=40"
             "&filter=account_type:eq:Treasury General Account (TGA) Closing Balance").replace(" ", "%20")
        d = A.jget(u)["data"]
        v = [(x["record_date"], float(x["open_today_bal"] if x["close_today_bal"] in (None, "null") else x["close_today_bal"]) / 1000) for x in d]
        return {"son": v[0][1], "onceki_5g": v[min(5, len(v) - 1)][1], "tarih": v[0][0]}

    def tga_fred():
        v = fred_son("WTREGEN", 3); return {"son": v[-1][1] / 1000, "onceki_5g": v[-2][1] / 1000, "tarih": v[-1][0]}
    L["tga"] = A.fetch_first([("Fiscal Data DTS", tga_dts), ("FRED WTREGEN", tga_fred)], "tga", used)

    def rrp_ny():
        d0 = (date.today() - timedelta(days=12)).isoformat()
        o = A.jget(f"https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate={d0}")["repo"]["operations"]
        o = sorted(o, key=lambda x: x["operationDate"])
        return {"son": o[-1]["totalAmtAccepted"] / 1e9, "onceki_5g": o[max(0, len(o) - 6)]["totalAmtAccepted"] / 1e9, "tarih": o[-1]["operationDate"]}

    def rrp_fred():
        v = fred_son("RRPONTSYD", 6); return {"son": v[-1][1], "onceki_5g": v[0][1], "tarih": v[-1][0]}
    L["rrp"] = A.fetch_first([("NY Fed", rrp_ny), ("FRED RRPONTSYD", rrp_fred)], "rrp", used)
    try:
        net = L["fed_bilanco"]["son"] - L["tga"]["son"] - L["rrp"]["son"]
        net0 = L["fed_bilanco"]["onceki"] - L["tga"]["onceki_5g"] - L["rrp"]["onceki_5g"]
        L["net"] = {"son_milyar": round(net, 1), "degisim_milyar": round(net - net0, 1),
                    "yorum": "likidite artıyor (riskli varlıklara destek)" if net - net0 > 25 else "likidite azalıyor (riskli varlıklara baskı)" if net - net0 < -25 else "yatay"}
    except Exception:
        L["net"] = None
    return L


def jgb(used, st):
    def mof():
        t = A.get("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv").decode("utf-8", "replace")
        rows = [r for r in csv.reader(io.StringIO(t)) if r and re.match(r"\d{4}/\d{1,2}/\d{1,2}", r[0])]
        hdr = next(r for r in csv.reader(io.StringIO(t)) if r and r[0].lower().startswith("date"))
        i = hdr.index("10Y")
        v = [(r[0], float(r[i])) for r in rows if r[i] not in ("", "-")]
        return {"son": v[-1][1], "tarih": v[-1][0], "gun_bp": round((v[-1][1] - v[-2][1]) * 100, 1), "kaynak": "Japonya MoF"}
    return A.fetch_first([("Japonya MoF", mof)], "jgb_gunluk", used)


# ------------------------------------------------------------------ Fed tonu (ucretsiz AI)
FED_RSS = ("https://www.federalreserve.gov/feeds/press_monetary.xml", "https://www.federalreserve.gov/feeds/speeches.xml")
TON_SISTEM = ("Sen bir merkez bankası metni sınıflandırıcısısın. Yalnızca verilen başlık ve özete bak. Çıktı TEK satır JSON: "
              '{"ton":"şahin|güvercin|nötr","puan":-2..2,"gerekce":"en fazla 12 kelime Türkçe"}. Şahin=+ (faiz artışı/sıkılaştırma eğilimi), güvercin=− . '
              "Para politikasıyla ilgisizse nötr ve 0.")


def fed_ton(st, used):
    import xml.etree.ElementTree as ET
    gorulen = set(st.get("fed_gorulen", []))
    kayit = st.get("fed_ton", [])
    yeni = []
    for u in FED_RSS:
        try:
            root = ET.fromstring(A.get(u).decode("utf-8-sig", "replace"))
            for it in root.iter("item"):
                link = (it.findtext("link") or "").strip()
                if link and link not in gorulen:
                    yeni.append({"link": link, "baslik": (it.findtext("title") or "").strip(), "ozet": re.sub(r"<[^>]+>", " ", it.findtext("description") or "")[:600],
                                 "tarih": (it.findtext("pubDate") or "").strip()})
            used["fed_rss_" + ("basin" if "press" in u else "konusma")] = "Fed RSS"
        except Exception as e:
            used["fed_rss_" + ("basin" if "press" in u else "konusma")] = f"YOK ({type(e).__name__})"
    if not st.get("fed_gorulen"):      # ilk calisma: gecmisi isaretle, yalniz en yeni 3'u siniflandir
        for y in yeni[3:]:
            gorulen.add(y["link"])
        yeni = yeni[:3]
    import free_llm as FL
    for y in yeni[:2]:
        gorulen.add(y["link"])
        ton = {"ton": "nötr", "puan": 0, "gerekce": "AI cevabı alınamadı"}
        try:
            r = FL.chat(TON_SISTEM, f"Başlık: {y['baslik']}\nÖzet: {y['ozet']}", max_tokens=120, temperature=0.0, deadline=30, log=lambda m: A.log(m, "faiz_bot"))
            if r and r[0]:
                m = re.search(r"\{.*\}", r[0], re.S)
                if m:
                    j = json.loads(m.group(0))
                    ton = {"ton": str(j.get("ton", "nötr")), "puan": int(max(-2, min(2, int(j.get("puan", 0))))), "gerekce": str(j.get("gerekce", ""))[:120]}
        except Exception as e:
            A.log("fed ton AI hatası " + type(e).__name__, "faiz_bot")
        kayit.append(dict(y, **ton, ozet=None))
    st["fed_gorulen"] = list(gorulen)[-300:]
    st["fed_ton"] = kayit[-15:]
    son = [k for k in kayit[-6:] if k.get("puan") is not None]
    st["fed_ton_ozet"] = {"puan_ort": round(sum(k["puan"] for k in son) / len(son), 2) if son else None,
                          "yorum": None if not son else ("şahin" if sum(k["puan"] for k in son) / len(son) >= 0.5 else "güvercin" if sum(k["puan"] for k in son) / len(son) <= -0.5 else "nötr")}


# ------------------------------------------------------------------ MB kararlari ve senaryolar
MB_ETKI = {"Fed": ("USD", "XAUUSD↓ US100↓ EURUSD↓ BTC↓", "XAUUSD↑ US100↑ EURUSD↑ BTC↑"), "ECB": ("EUR", "EURUSD↑", "EURUSD↓"),
           "BoE": ("GBP", "GBPUSD↑", "GBPUSD↓"), "BoJ": ("JPY", "USDJPY↓ (yen güçlenir, risk-off olabilir)", "USDJPY↑"),
           "SNB": ("CHF", "USDCHF↓", "USDCHF↑"), "RBA": ("AUD", "AUDUSD↑", "AUDUSD↓"), "BoC": ("CAD", "USDCAD↓", "USDCAD↑"),
           "RBNZ": ("NZD", "NZDUSD↑", "NZDUSD↓"), "TCMB": ("TRY", "TRY lehine", "TRY aleyhine")}


def mb_takvim(evs):
    out = []
    n = M.now()
    for e in evs:
        if e["mb"]:
            out.append({"mb": e["mb"], "zaman": e["dt"].isoformat(timespec="minutes"), "baslik": e["title"], "beklenti": e["forecast"] or "kaynakta yok",
                        "onceki": e["previous"] or "kaynakta yok", "gecti": e["dt"] <= n})
    return out


def senaryolar(mbk):
    """Karar oncesi 24 saat icindeki MB kararlari icin iki senaryo plani (deterministik)."""
    out = []
    n = M.now()
    for k in mbk:
        dt = datetime.fromisoformat(k["zaman"])
        if k["gecti"] or (dt - n).total_seconds() > 24 * 3600:
            continue
        _, sahin, guv = MB_ETKI.get(k["mb"], ("", "", ""))
        out.append({"mb": k["mb"], "zaman": k["zaman"], "beklenti": k["beklenti"],
                    "A": f"Beklentiden şahin (daha yüksek faiz / sıkı ton): {sahin}",
                    "B": f"Beklentiden güvercin (daha düşük faiz / gevşek ton): {guv}",
                    "kural": "Karardan sonra 30 dk sinyal yok; yön 30 dk gövde kapanışıyla teyit edilir."})
    return out


def karar_kontrol(st, oranlar, mbk):
    """Resmi oran degisti mi? Degistiyse surpriz = gerceklesen - FF beklentisi."""
    eski = st.get("oranlar", {})
    olay = st.get("kararlar", [])
    for ad, v in oranlar.items():
        e = eski.get(ad)
        if e and abs(v["oran"] - e["oran"]) >= 0.0499:
            bek = next((k["beklenti"] for k in reversed(mbk) if k["mb"] == ad), None)
            try:
                bekf = float(str(bek).replace("%", "")) if bek and bek != "kaynakta yok" else None
            except ValueError:
                bekf = None
            sur = None if bekf is None else round((v["oran"] - bekf) * 100)
            olay.append({"mb": ad, "ts": M.now().isoformat(timespec="minutes"), "onceki": e["oran"], "yeni": v["oran"],
                         "degisim_bp": round((v["oran"] - e["oran"]) * 100), "beklenti": bek, "surpriz_bp": sur,
                         "yorum": "beklentiyle uyumlu" if sur == 0 else ("şahin sürpriz" if sur and sur > 0 else "güvercin sürpriz" if sur else "beklenti verisi yok")})
    st["kararlar"] = olay[-20:]


# ------------------------------------------------------------------ ana
def main(argv):
    t0 = time.time(); used = {}
    st = A.oku(OUT)
    n = M.now()
    # 1) getiriler (15 dk)
    g = getiriler(used, st)
    h = st.get("gecmis", [])
    if g:
        h.append([int(time.time()), {k: v for k, v in g.items() if not k.startswith("_")}])
        h = [x for x in h if x[0] >= time.time() - 3 * 86400]
        st["gecmis"] = h
        st["getiri"] = g
        us2, us10 = g.get("US2Y"), g.get("US10Y")
        st["egri_2s10s_bp"] = round((us10 - us2) * 100, 1) if us2 and us10 else None
        d15 = gecmis_deg(h, "US10Y", 15)
        st["us10y_15dk_bp"] = d15; st["us10y_24s_bp"] = gecmis_deg(h, "US10Y", 1440)
        st["us2y_24s_bp"] = gecmis_deg(h, "US2Y", 1440)
        st["jp10y_24s_bp"] = gecmis_deg(h, "JP10Y", 1440)
        uy = st.get("uyarilar", [])
        if d15 is not None and abs(d15) > 5:
            txt = (f"🏦 ABD 10Y UYARI: son 15 dk {d15:+.1f} bp → %{us10:.3f}".replace(".", ",") + "\n"
                   + ("Getiri hızla yükseliyor: dolar destekli; altın, Nasdaq, kripto baskı altında olabilir." if d15 > 0
                      else "Getiri hızla düşüyor: dolar baskılı; altın, Nasdaq, kripto destek bulabilir."))
            uy.append({"ts": n.isoformat(timespec="minutes"), "tur": "10y_15dk", "bp": d15, "durum": A.gonder(txt, "levels", "yayin_faiz_uyari")})
        jd = st["jp10y_24s_bp"]
        if jd is not None and abs(jd) > 5 and not any(u["tur"] == "jgb" and u["ts"][:10] == f"{n:%Y-%m-%d}" for u in uy):
            uy.append({"ts": n.isoformat(timespec="minutes"), "tur": "jgb", "bp": jd,
                       "durum": A.gonder(f"🇯🇵 JGB 10Y 24 saatte {jd:+.1f} bp: yen ve küresel tahvil oynaklığına dikkat.".replace(".", ","), "levels", "yayin_faiz_uyari")})
        st["uyarilar"] = uy[-30:]
        # carry: 2y farklari
        car = {}
        for k in ("DE2Y", "JP2Y", "GB2Y", "AU2Y", "CA2Y", "CH2Y", "NZ2Y"):
            if g.get(k) is not None and us2 is not None:
                fark = round((us2 - g[k]) * 100, 1)
                eski = None
                for t, v in reversed(h):
                    if t <= time.time() - 86400 + 1800 and v.get(k) is not None and v.get("US2Y") is not None:
                        eski = round((v["US2Y"] - v[k]) * 100, 1); break
                car["US-" + k[:2]] = {"fark_bp": fark, "degisim_24s_bp": None if eski is None else round(fark - eski, 1)}
        st["carry"] = car
    # 2) takvim + MB kararlari (3* veri takvimiyle ayni kaynak)
    evs = A.takvim(used)
    mbk = mb_takvim(evs)
    st["mb_takvim"] = mbk
    st["senaryolar"] = senaryolar(mbk)
    st["veri_3yildiz_bugun"] = [{"zaman": e["dt"].strftime("%H:%M"), "cur": e["cur"], "baslik": e["title"], "beklenti": e["forecast"] or "kaynakta yok",
                                 "onceki": e["previous"] or "kaynakta yok"} for e in evs if e["impact"] == "High" and e["dt"].date() == n.date()]
    st["masa_data_durum"] = {k: v.get("done") for k, v in A.oku("data.json").items() if k.startswith(f"{n:%Y-%m-%d}")}
    # 3) gunluk bilesenler (6 saatte bir)
    if "--gunluk-zorla" in argv or time.time() - st.get("gunluk_ts", 0) > 6 * 3600:
        st["reel10"] = reel(used)
        oranlar = politika_oranlari(used)
        karar_kontrol(st, oranlar, mbk)
        st["oranlar"] = {**st.get("oranlar", {}), **oranlar}
        st["ihale"] = ihaleler(used)
        st["likidite"] = likidite(used)
        st["jgb_gunluk"] = jgb(used, st)
        st["gunluk_ts"] = time.time()
    elif n.minute < 15:   # saat basi: resmi oran degisikligi kontrolu (karar gunleri)
        if any(not k["gecti"] or (n - datetime.fromisoformat(k["zaman"])).total_seconds() < 12 * 3600 for k in mbk):
            oranlar = politika_oranlari(used); karar_kontrol(st, oranlar, mbk); st["oranlar"] = {**st.get("oranlar", {}), **oranlar}
    # 4) Fed tonu
    try:
        fed_ton(st, used)
    except Exception as e:
        used["fed_ton"] = f"YOK ({type(e).__name__})"
    # 5) dolar icin faiz yonu ozeti (birlestirici kullanir)
    d24 = st.get("us10y_24s_bp"); r5 = (st.get("reel10") or {}).get("degisim_5g_bp")
    ton = (st.get("fed_ton_ozet") or {}).get("puan_ort")
    p = A.isaret(d24, 5) + A.isaret(r5, 8) + (1 if ton and ton >= 0.5 else -1 if ton and ton <= -0.5 else 0)
    st["usd_faiz_skoru"] = int(A.sinirla(p))
    st["ts"] = n.isoformat(timespec="seconds"); st["kaynak"] = used
    A.yaz(OUT, st)
    eksik = [k for k, v in used.items() if str(v).startswith("YOK")]
    A.heartbeat("faiz_bot", True, f"10y={g.get('US10Y') if g else None} 2s10s={st.get('egri_2s10s_bp')}" + (f"; eksik: {', '.join(eksik)}" if eksik else ""))
    A.log(f"faiz_bot: 10y {g.get('US10Y') if g else None} 15dk {st.get('us10y_15dk_bp')} bp, skor {st['usd_faiz_skoru']}, eksik {eksik}", "akis")
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("faiz_bot", lambda: main(sys.argv[1:])))
