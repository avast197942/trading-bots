"""Akis-Endeks botu (KA-20): Nasdaq'a para giriyor mu, savunmaya mi kaciyor; risk-on/off rejimi. 15 dk. Emir YOK.
Kaynak: Yahoo NQ=F/ES=F/^VIX/^VXN/HYG/TLT/^TNX/AUDJPY=X (yedek CNBC). Cikti: state\\akis_endeks.json"""
import sys, time
import akis_lib as A


def oran_deg(a, b, saat):
    if not a or not b:
        return None
    m = {x["t"]: x["c"] for x in b}
    r = [{"t": x["t"], "c": x["c"] / m[x["t"]]} for x in a if x["t"] in m]
    return A.degisim(r, saat) if len(r) > 10 else None


def main():
    t0 = time.time(); used = {}
    S = {s: A.seri(s, used) for s in ("NQ=F", "ES=F", "^VIX", "^VXN", "HYG", "TLT", "^TNX", "AUDJPY=X", "GC=F", "BTC-USD")}
    A.snapshot_kaydet(S)
    nq = S["NQ=F"]
    if not nq:
        A.heartbeat("akis_endeks", False, "Nasdaq verisi yok"); return 1
    nq4, nq24 = A.degisim(nq, 4), A.degisim(nq, 24)
    vix4, vxn4 = A.degisim(S["^VIX"], 4), A.degisim(S["^VXN"], 4)
    hygtlt = oran_deg(S["HYG"], S["TLT"], 24)
    aj4 = A.degisim(S["AUDJPY=X"], 4)
    tnx = S["^TNX"]; n4 = A.bar_n(tnx, 4)
    tnx_bp4 = (tnx[-1]["c"] - tnx[-1 - n4]["c"]) * 100 if tnx and n4 else None
    nqes4 = oran_deg(nq, S["ES=F"], 4)
    nqau24 = oran_deg(nq, S["GC=F"], 24)
    risk = -A.isaret(vix4, 3) + A.isaret(hygtlt, 0.15) + A.isaret(aj4, 0.1) + A.isaret(nq4, 0.3)
    rejim = "RISK-ON" if risk >= 2 else "RISK-OFF" if risk <= -2 else "KARIŞIK"
    p = A.isaret(nq4, 0.3) + A.isaret(nq24, 0.8) + A.isaret(nqes4, 0.1) - A.isaret(vxn4, 3) - A.isaret(tnx_bp4, 4)
    skor = {"US100": A.skor_kaydi(p * 0.75, [f"NQ 4s {A.pct(nq4)}, 24s {A.pct(nq24)}", f"NQ/ES 4s {A.pct(nqes4)}" if nqes4 is not None else "",
                                            f"VXN 4s {A.pct(vxn4)}" if vxn4 is not None else "", f"ABD 10y 4s {tnx_bp4:+.1f} bp".replace(".", ",") if tnx_bp4 is not None else ""])}
    ek = {"rejim": rejim, "risk_puani": risk, "vix": A.last(S["^VIX"]), "vix_4s": vix4, "vxn_4s": vxn4, "hyg_tlt_24s": hygtlt,
          "audjpy_4s": aj4, "nq_altin_24s": nqau24, "btc_nq_24s": oran_deg(S["BTC-USD"], nq, 24)}
    A.bot_kaydet("akis_endeks", skor, ek, used, t0)
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_endeks", main))
