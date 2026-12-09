"""Akis-Emtia botu (KA-20): altin-gumus-bakir arasindaki kayma, dolar ve reel faiz -> XAUUSD/XAGUSD akis skoru. 15 dk. Emir YOK.
Kaynak: Yahoo GC=F/SI=F/HG=F/^GVZ (yedek CNBC), reel faiz faiz_bot durumundan. Cikti: state\\akis_emtia.json"""
import sys, time
import akis_lib as A


def main():
    t0 = time.time(); used = {}
    S = {s: A.seri(s, used) for s in ("GC=F", "SI=F", "HG=F", "^GVZ", "DX-Y.NYB", "^TNX")}
    A.snapshot_kaydet(S)
    au, ag, hg = S["GC=F"], S["SI=F"], S["HG=F"]
    if not au or not ag:
        A.heartbeat("akis_emtia", False, "altın/gümüş verisi yok"); return 1
    au4, au24, ag4, ag24 = A.degisim(au, 4), A.degisim(au, 24), A.degisim(ag, 4), A.degisim(ag, 24)
    dxy4 = A.degisim(S["DX-Y.NYB"], 4); hg4 = A.degisim(hg, 4); gvz4 = A.degisim(S["^GVZ"], 4)
    tnx = S["^TNX"]; n4 = A.bar_n(tnx, 4)
    tnx_bp4 = (tnx[-1]["c"] - tnx[-1 - n4]["c"]) * 100 if tnx and n4 else None
    oran = [{"t": a["t"], "c": a["c"] / b["c"]} for a, b in zip(au[-len(ag):], ag[-len(au):])] if len(au) == len(ag) else None
    if not oran:   # zaman damgasi eslestirme
        m = {x["t"]: x["c"] for x in ag}
        oran = [{"t": x["t"], "c": x["c"] / m[x["t"]]} for x in au if x["t"] in m]
    or4 = A.degisim(oran, 4) if oran and len(oran) > 20 else None
    faiz = A.oku("faiz.json"); reel_5g = (faiz.get("reel10") or {}).get("degisim_5g_bp")
    # XAU
    p = A.isaret(au4, 0.15) + A.isaret(au24, 0.4) - A.isaret(dxy4, 0.08) - A.isaret(tnx_bp4, 3)
    n = [f"altın 4s {A.pct(au4)}, 24s {A.pct(au24)}", f"DXY 4s {A.pct(dxy4)}" if dxy4 is not None else "",
         f"ABD 10y 4s {tnx_bp4:+.1f} bp".replace(".", ",") if tnx_bp4 is not None else ""]
    if reel_5g is not None and abs(reel_5g) >= 8:
        p += -1 if reel_5g > 0 else 1; n.append(f"reel faiz 5g {reel_5g:+.0f} bp")
    skor = {"XAUUSD": A.skor_kaydi(p * 0.75, n)}
    # XAG
    q = A.isaret(ag4, 0.25) + A.isaret(ag24, 0.6) + A.isaret(-(or4 or 0), 0.15) - A.isaret(dxy4, 0.08) + 0.5 * A.isaret(hg4, 0.3)
    skor["XAGUSD"] = A.skor_kaydi(q * 0.75, [f"gümüş 4s {A.pct(ag4)}, 24s {A.pct(ag24)}", f"altın/gümüş oranı 4s {A.pct(or4)}" if or4 is not None else "",
                                            f"bakır 4s {A.pct(hg4)}" if hg4 is not None else ""])
    rot = None
    if or4 is not None and abs(or4) >= 0.15:
        rot = "altından gümüşe" if or4 < 0 else "gümüşten altına"
    ek = {"altin_gumus_orani": round(oran[-1]["c"], 2) if oran else None, "oran_4s": or4, "rotasyon": rot, "gvz_4s": gvz4,
          "bakir_4s": hg4, "us10y_4s_bp": tnx_bp4, "reel10_5g_bp": reel_5g}
    A.bot_kaydet("akis_emtia", skor, ek, used, t0)
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_emtia", main))
