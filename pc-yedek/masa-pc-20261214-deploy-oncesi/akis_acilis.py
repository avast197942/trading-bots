"""Londra ve New York borsa acilisi: 30 dk ONCE beklenti + 30 dk SONRA gerceklesen (KA-20, t198u/t199u).
Gorev 5 dk'da bir calisir; dogru pencere geldiginde her (piyasa, tur, gun) icin BIR KEZ gonderir (state\\akis_acilis_durum.json).
Acilis saatleri yerel saatle sabit (Londra 08:00 Europe/London, NY 09:30 America/New_York); TSI karsiligi zoneinfo ile, yaz/kis saati otomatik.
Hafta sonu ve FF takviminde o ulkenin 'Holiday' kaydi olan gun atlanir. Veriler: akis_sinyal.json (birlestirici), igne = masa_ind.zones (mevcut kural).
Sanal deftere kayit birlestiricinin mevcut kuraliyla yapilir; bu bot yeni kayit acmaz. Kanal: levels2, ayar anahtari yayin_acilis.
Deneme: MASA_DRYRUN=1 akis_acilis.py --simdi 2026-11-25T10:31 [--piyasa LON|NY] [--tur once|sonra]  (durum dosyasina yazmaz)."""
import os, sys, time
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
import akis_lib as A, masa_lib as M

PIYASA = {"LON": {"ad": "LONDRA", "bayrak": "🇬🇧", "tz": "Europe/London", "saat": dtime(8, 0), "ulke": "GBP"},
          "NY": {"ad": "NEW YORK", "bayrak": "🇺🇸", "tz": "America/New_York", "saat": dtime(9, 30), "ulke": "USD"}}
SYMS = ("XAUUSD", "XAGUSD", "US100", "EURUSD", "GBPUSD", "USDJPY", "BTC", "ETH")
PENCERE_DK = 20          # gecikmeli calisma toleransi (StartWhenAvailable)
DURUM = "akis_acilis_durum.json"


def acilis_tsi(p, simdi):
    tz = ZoneInfo(p["tz"]); yerel = simdi.astimezone(tz)
    return datetime.combine(yerel.date(), p["saat"], tzinfo=tz).astimezone(M.TZ), yerel.date()


def tatil_mi(p, gun, evs):
    if gun.weekday() >= 5:
        return "hafta sonu"
    for e in evs:
        if e.get("impact") == "Holiday" and e.get("cur") == p["ulke"] and e["dt"].astimezone(ZoneInfo(p["tz"])).date() == gun:
            return f"tatil: {e['title']}"
    return None


def beklenen(v):
    f = v.get("akis_seans", 0) or 0
    return 1 if f > 0 else -1 if f < 0 else (v.get("teknik_yon") or 0)


def yon_ad(y):
    return "LONG" if y > 0 else "SHORT" if y < 0 else "NÖTR"


def sembol_satir(sym, v):
    if "teknik_yon" not in v:
        return [f"{sym:7} veri yok"]
    T = v["teknik_yon"]; F = v.get("akis_seans", 0) or 0
    s = (f"{sym:7} akış {F:+.1f}".replace(".", ",") + (f" → {yon_ad(beklenen(v))} beklentisi" if F else " (nötr) → beklenti teknik yönde: " + yon_ad(T))
         + " | teknik " + ("BEKLE" if T == 0 else ("AL" if T > 0 else "SAT")))
    if T and v.get("guven"):
        s += f" ({v['guven']}" + (", ⚠️ akışa aykırı" if v.get("aykiri") else "") + ")"
    p = v.get("plan") or {}
    if T and p:
        s += f" | {yon_ad(T)} giriş {A.fmt(p.get('giris'), sym)} SL {A.fmt(p.get('sl'), sym)} TP1 {A.fmt(p.get('tp1'), sym)}"
    if v.get("durum") and v["durum"] not in ("aktif", "sinyal yok"):
        s += f" | ⏸ {v['durum']}"
    L = [s]
    ig = A.igne_satiri(sym, v.get("igne"), F, T)
    if ig:
        L.append("   " + ig)
    return L


def guncel(sym, v):
    """Acilis sonrasi kisa: guncel islem fikri + igne satiri."""
    if "teknik_yon" not in v:
        return []
    T = v["teknik_yon"]; F = v.get("akis_seans", 0) or 0; p = v.get("plan") or {}
    s = "   güncel: " + ("BEKLE" if T == 0 else yon_ad(T) + (f" ({v['guven']}" + (", ⚠️ akışa aykırı" if v.get("aykiri") else "") + ")" if v.get("guven") else ""))
    if T and p:
        s += f" giriş {A.fmt(p.get('giris'), sym)} SL {A.fmt(p.get('sl'), sym)} TP1 {A.fmt(p.get('tp1'), sym)}"
    if v.get("durum") and v["durum"] not in ("aktif", "sinyal yok"):
        s += f" | ⏸ {v['durum']}"
    ig = A.igne_satiri(sym, v.get("igne"), F, T)
    return [s] + (["   " + ig] if ig else [])


def ust_bilgi(sg):
    s = sg.get("sinyal") or {}
    sira = sorted(((k, v.get("akis_seans", 0)) for k, v in s.items() if "akis_seans" in v), key=lambda x: -x[1])
    guc = [f"{k}({v:+.1f})".replace(".", ",") for k, v in sira if v > 0][:3]
    zay = [f"{k}({v:+.1f})".replace(".", ",") for k, v in reversed(sira) if v < 0][:3]
    fx = A.oku("akis_fx.json").get("ek") or {}
    return [f"Rejim: {sg.get('rejim', 'veri yok')} | USD: {fx.get('usd_yon', 'veri yok')}",
            "Akışta öne çıkan: güçlü " + (", ".join(guc) or "yok") + " | zayıf " + (", ".join(zay) or "yok")]


def veri_uyari(simdi, evs, saat=3):
    yk = [e for e in evs if e.get("impact") == "High" and 0 <= (e["dt"] - simdi).total_seconds() <= saat * 3600]
    return ("⏰ Yakın 3★ (" + str(saat) + " sa): " + "; ".join(f"{e['dt']:%H:%M} {e['cur']} {e['title']}" for e in yk[:4])) if yk else ""


def mesaj_once(p, acilis, simdi, sg, evs):
    L = [f"{p['bayrak']} {p['ad']} AÇILIŞI ÖNCESİ | açılış {acilis:%d.%m %H:%M} TSİ ({max(0, round((acilis - simdi).total_seconds() / 60))} dk kala)", *ust_bilgi(sg), ""]
    for sym in SYMS:
        L += sembol_satir(sym, (sg.get("sinyal") or {}).get(sym, {}))
    u = veri_uyari(simdi, evs)
    if u:
        L += ["", u]
    yas = (simdi - datetime.fromisoformat(sg["ts"])).total_seconds() / 60 if sg.get("ts") else 999
    if yas > 25:
        L.append(f"Not: akış verisi {yas:.0f} dk önce güncellendi.")
    # yasal not masa_lib.tg_send tarafindan eklenir (NOTE)
    return "\n".join(L)


def hareket(sym, acilis_ep, bitis_ep):
    import akis_karne as K
    b, _ = K.intraday(sym, acilis_ep)
    b = [x for x in b if x["t"] < bitis_ep]
    if not b:
        return None
    return {"acilis": b[0]["o"], "son": b[-1]["c"], "yuksek": max(x["h"] for x in b), "dusuk": min(x["l"] for x in b)}


def mesaj_sonra(p, acilis, simdi, sg, evs, kayit):
    L = [f"{p['bayrak']} {p['ad']} AÇILIŞI SONRASI | açılış {acilis:%H:%M} TSİ, +{round((simdi - acilis).total_seconds() / 60)} dk", *ust_bilgi(sg), ""]
    bek = (kayit or {}).get("beklenti") or {}
    tut = [0, 0]
    for sym in SYMS:
        v = (sg.get("sinyal") or {}).get(sym, {})
        try:
            h = hareket(sym, int(acilis.timestamp()), int(simdi.timestamp()))
        except Exception as e:
            h = None; A.log(f"acilis hareket {sym}: {type(e).__name__}")
        if h:
            pc = (h["son"] / h["acilis"] - 1) * 100
            gy = 1 if pc > 0.05 else -1 if pc < -0.05 else 0
            b0 = bek.get(sym, {})
            by = b0.get("yon") if b0 else None
            if by:
                sonuc = "✅ tuttu" if gy == by else "❌ tutmadı" if gy == -by else "➖ yatay"
                if gy:
                    tut[0] += gy == by; tut[1] += 1
            else:
                sonuc = "beklenti kaydı yok"
            ig = b0.get("igne") or v.get("igne") or {}
            dok = []
            if ig.get("long") and h["dusuk"] <= ig["long"]["zone"][1]:
                dok.append("LONG iğneye dokundu")
            if ig.get("short") and h["yuksek"] >= ig["short"]["zone"][0]:
                dok.append("SHORT iğneye dokundu")
            L.append(f"{sym:7} açılış {A.fmt(h['acilis'], sym)} → şimdi {A.fmt(h['son'], sym)} (%{pc:+.2f})".replace(f"{pc:+.2f}", f"{pc:+.2f}".replace(".", ","))
                     + f" | beklenti {yon_ad(by) if by else '—'}: {sonuc}" + (f" | {', '.join(dok)}" if dok else ""))
        else:
            L.append(f"{sym:7} açılıştan beri fiyat verisi yok")
        L += guncel(sym, v)
    if tut[1]:
        L.insert(3, f"Beklenti isabeti: {tut[0]}/{tut[1]} (yatay hareketler sayılmadı)")
    u = veri_uyari(simdi, evs)
    if u:
        L += ["", u]
    # yasal not masa_lib.tg_send tarafindan eklenir (NOTE)
    return "\n".join(L)


def main(argv):
    dry = os.environ.get("MASA_DRYRUN") == "1"
    simdi = datetime.fromisoformat(argv[argv.index("--simdi") + 1]).replace(tzinfo=M.TZ) if "--simdi" in argv else M.now()
    sec_p = argv[argv.index("--piyasa") + 1] if "--piyasa" in argv else None
    sec_t = argv[argv.index("--tur") + 1] if "--tur" in argv else None
    evs = A.takvim()
    st = A.oku(DURUM, {})
    sg = A.oku("akis_sinyal.json", {})
    yapilan = []
    for kod, p in PIYASA.items():
        if sec_p and kod != sec_p:
            continue
        acilis, gun = acilis_tsi(p, simdi)
        for tur, t0 in (("once", acilis - timedelta(minutes=30)), ("sonra", acilis + timedelta(minutes=30))):
            if sec_t and tur != sec_t:
                continue
            if not (t0 <= simdi < t0 + timedelta(minutes=PENCERE_DK)) and not (dry and sec_t):
                continue
            anahtar = f"{kod}_{tur}_{gun}"
            if st.get(anahtar) and not dry:
                continue
            tt = tatil_mi(p, gun, evs)
            if tt:
                if not dry:
                    st[anahtar] = f"atlandı ({tt})"
                yapilan.append(f"{anahtar} atlandı: {tt}"); continue
            if tur == "once":
                txt = mesaj_once(p, acilis, simdi, sg, evs)
                kayit = {"ts": simdi.isoformat(timespec="seconds"), "beklenti": {s: {"yon": beklenen(v), "son": v.get("son"), "igne": v.get("igne")}
                                                                              for s, v in (sg.get("sinyal") or {}).items() if "teknik_yon" in v}}
            else:
                txt = mesaj_sonra(p, acilis, simdi, sg, evs, st.get(f"{kod}_once_{gun}_kayit"))
                kayit = None
            r = A.gonder(txt, "levels", "yayin_acilis")
            if dry:
                if r is not True:
                    print(txt + "\n")
            else:
                st[anahtar] = str(r)
                if kayit:
                    st[f"{kod}_once_{gun}_kayit"] = kayit
            yapilan.append(f"{anahtar}: {r}")
    if not dry:
        sinir = f"{(simdi - timedelta(days=10)).date()}"
        A.yaz(DURUM, {k: v for k, v in st.items() if k.split("_")[2] >= sinir})
        A.heartbeat("akis_acilis", True, "; ".join(yapilan) or "pencere dışı")
    if yapilan:
        A.log("acilis: " + "; ".join(yapilan))
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_acilis", lambda: main(sys.argv[1:])))
