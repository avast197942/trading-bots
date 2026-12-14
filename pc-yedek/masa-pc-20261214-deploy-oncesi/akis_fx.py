"""Akis-FX botu (KA-20): dolar ve majorlerin goreli gucu, faiz yonu -> -3..+3 akis skoru. 15 dk'da bir. Emir YOK.
Kaynak: Yahoo 15 dk (yedek: CNBC anlik + kendi gecmisi). Cikti: state\\akis_fx.json, heartbeat_akis_fx.txt"""
import sys, time
import akis_lib as A

PAIRS = {"EURUSD": ("EURUSD=X", "EUR", 1), "GBPUSD": ("GBPUSD=X", "GBP", 1), "AUDUSD": ("AUDUSD=X", "AUD", 1),
         "NZDUSD": ("NZDUSD=X", "NZD", 1), "USDJPY": ("JPY=X", "JPY", -1), "USDCAD": ("CAD=X", "CAD", -1), "USDCHF": ("CHF=X", "CHF", -1)}
ESIK = (0.04, 0.12, 0.25)   # % fark -> 1/2/3 puan


def guc(seriler, saat):
    """Para birimi gucu (USD'ye gore getiri, ortalamadan sapma) -> {ccy: %}"""
    r = {"USD": 0.0}
    for p, (sym, ccy, yon) in PAIRS.items():
        d = A.degisim(seriler.get(sym), saat)
        if d is not None:
            r[ccy] = d * yon
    if len(r) < 4:
        return {}
    m = sum(r.values()) / len(r)
    return {k: v - m for k, v in r.items()}


def puan(fark):
    a = abs(fark); p = sum(1 for e in ESIK if a >= e)
    return p if fark > 0 else -p


def main():
    t0 = time.time(); used = {}
    syms = [v[0] for v in PAIRS.values()] + ["DX-Y.NYB", "^TNX", "AUDJPY=X"]
    S = {s: A.seri(s, used) for s in syms}
    A.snapshot_kaydet(S)
    g1, g4, g24 = guc(S, 1), guc(S, 4), guc(S, 24)
    if not g4:
        A.heartbeat("akis_fx", False, "fiyat verisi yok"); return 1
    bil = {c: 0.3 * g1.get(c, 0) + 0.5 * g4.get(c, 0) + 0.2 * g24.get(c, 0) for c in g4}
    dxy4 = A.degisim(S["DX-Y.NYB"], 4); tnx = S["^TNX"]
    tnx_bp4 = None
    n4 = A.bar_n(tnx, 4)
    if tnx and n4:
        tnx_bp4 = (tnx[-1]["c"] - tnx[-1 - n4]["c"]) * 100
    skor = {}
    for p, (sym, ccy, yon) in PAIRS.items():
        base, quote = (ccy, "USD") if yon == 1 else ("USD", ccy)
        if base not in bil or quote not in bil:
            continue
        fark = bil[base] - bil[quote]
        pp = puan(fark); neden = [f"{base} gücü {A.pct(bil[base])} / {quote} {A.pct(bil[quote])} (1s-4s-24s karma)"]
        if dxy4 is not None:
            usd_yon = 1 if dxy4 > 0.05 else -1 if dxy4 < -0.05 else 0
            beklenen = -usd_yon if yon == 1 else usd_yon
            if beklenen and pp and (beklenen > 0) != (pp > 0):
                pp -= 1 if pp > 0 else -1; neden.append(f"DXY 4s {A.pct(dxy4)} çelişiyor")
            elif beklenen:
                neden.append(f"DXY 4s {A.pct(dxy4)} teyit")
        skor[p] = A.skor_kaydi(pp, neden)
    sira = sorted(bil.items(), key=lambda x: -x[1])
    ek = {"guc_sirasi": [[c, round(v, 3)] for c, v in sira], "dxy_4s": dxy4, "us10y_4s_bp": tnx_bp4,
          "usd_yon": "güçlü" if bil.get("USD", 0) > 0.05 else "zayıf" if bil.get("USD", 0) < -0.05 else "nötr",
          "audjpy_4s": A.degisim(S["AUDJPY=X"], 4)}
    A.bot_kaydet("akis_fx", skor, ek, used, t0)
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_fx", main))
