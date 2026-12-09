# -*- coding: utf-8 -*-
"""ABD 10 yıllık tahvil getirisi (US10Y) - ücretsiz canlı kaynak Yahoo Finance ^TNX, anahtarsız, elle giriş yok.
Satır: "ABD 10Y: %4,98 (günlük +3 bp) - yükselen getiri: para dolara/tahvile, altın için negatif"
Önbellek 15 dk. Kaynak başarısızsa "ABD 10Y: veri yok" (değer uydurulmaz)."""
import json, os, tempfile, time, urllib.request
from datetime import datetime, timezone

URL = "https://query1.finance.yahoo.com/v8/finance/chart/%5ETNX?interval=1d&range=10d"
TTL = 15 * 60
YOK = "ABD 10Y: veri yok"


def _onbellek():
    home = os.environ.get("MASA_HOME")
    d = os.path.join(home, "state") if home and os.path.isdir(os.path.join(home, "state")) else tempfile.gettempdir()
    return os.path.join(d, "us10y_onbellek.json")


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 forexbot-us10y/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def hesapla(veri):
    """Yahoo chart JSON -> {'getiri': float, 'bp': float|None}. Hata -> None."""
    try:
        r = veri["chart"]["result"][0]
        ts = r["timestamp"]
        kapanis = r["indicators"]["quote"][0]["close"]
        barlar = [(t, float(c)) for t, c in zip(ts, kapanis) if c is not None]
        son = r["meta"].get("regularMarketPrice")
        son = float(son) if son is not None else (barlar[-1][1] if barlar else None)
        if son is None:
            return None
        if son > 20:            # bazı kaynaklar getiriyi 10 katı verir (49.8 = %4.98)
            son /= 10
        gun = lambda t: datetime.fromtimestamp(t, timezone.utc).date()
        mt = r["meta"].get("regularMarketTime")
        bugun = gun(mt) if mt else (gun(barlar[-1][0]) if barlar else None)
        oncekiler = [c for t, c in barlar if bugun is None or gun(t) < bugun]
        bp = round((son - oncekiler[-1]) * 100, 1) if oncekiler else None
        return {"getiri": round(son, 3), "bp": bp}
    except Exception:
        return None


def veri_al(getir=None, yol=None):
    yol = yol or _onbellek()
    try:
        with open(yol, encoding="utf-8") as f:
            c = json.load(f)
        if time.time() - c.get("ts", 0) < TTL and c.get("veri"):
            return c["veri"]
    except Exception:
        c = {}
    try:
        v = hesapla((getir or _get)(URL))
    except Exception:
        v = None
    if v:
        try:
            with open(yol, "w", encoding="utf-8") as f:
                json.dump({"ts": time.time(), "veri": v}, f)
        except Exception:
            pass
        return v
    return c.get("veri") if c.get("veri") and time.time() - c.get("ts", 0) < 6 * 3600 else None


def _tr(x, nd=2):
    return f"{x:.{nd}f}".replace(".", ",")


def satir(veri="__yok__"):
    """Tek satır. veri verilmezse canlı çeker. Asla hata vermez."""
    try:
        v = veri_al() if veri == "__yok__" else veri
        if not v:
            return YOK
        s = f"ABD 10Y: %{_tr(v['getiri'])}"
        bp = v.get("bp")
        if bp is None:
            return s
        isaret = "+" if bp > 0 else ("−" if bp < 0 else "")
        s += f" (günlük {isaret}{abs(bp):.0f} bp)" if abs(bp - round(bp)) < 0.05 else f" (günlük {isaret}{_tr(abs(bp), 1)} bp)"
        if bp >= 1:
            s += " - yükselen getiri: para dolara/tahvile, altın için negatif"
        elif bp <= -1:
            s += " - düşen getiri: para altın/riskli varlıklara, altın için pozitif"
        else:
            s += " - getiri yatay: para akışı yönü belirsiz"
        return s
    except Exception:
        return YOK


def ekle(metin, veri="__yok__"):
    """Metnin sonuna ABD 10Y satırını ekler (zaten varsa dokunmaz). Hata olursa metin aynen."""
    try:
        if not isinstance(metin, str) or "ABD 10Y:" in metin:
            return metin
        return metin.rstrip() + "\n" + satir(veri)
    except Exception:
        return metin


if __name__ == "__main__":
    print(satir())
