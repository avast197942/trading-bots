"""Test için örnek 'işlem ekran görüntüsü' üretir (XAUUSD long; giriş/SL/TP kutuları). Kullanım: python ornek_grafik_uret.py cikti.png [giris sl tp]"""
import sys, json, urllib.request
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
out = sys.argv[1] if len(sys.argv) > 1 else "ornek_xauusd_long.png"
giris, sl, tp = (float(x) for x in (sys.argv[2:5] if len(sys.argv) >= 5 else (3760, 3735, 3810)))
r = json.loads(urllib.request.urlopen(urllib.request.Request("https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=1d&range=6mo", headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())["chart"]["result"][0]
q = r["indicators"]["quote"][0]
bars = [(q["open"][i], q["high"][i], q["low"][i], q["close"][i]) for i in range(len(q["close"])) if None not in (q["open"][i], q["high"][i], q["low"][i], q["close"][i])][-70:]
fig, ax = plt.subplots(figsize=(12, 6.5), dpi=110); fig.patch.set_facecolor("#131722"); ax.set_facecolor("#131722")
for i, (o, h, l, c) in enumerate(bars):
    col = "#26a69a" if c >= o else "#ef5350"
    ax.plot([i, i], [l, h], color=col, lw=1); ax.add_patch(Rectangle((i - 0.3, min(o, c)), 0.6, max(abs(c - o), 0.5), color=col))
n = len(bars); x0 = n - 4; w = 12
ax.add_patch(Rectangle((x0, giris), w, tp - giris, color="#26a69a", alpha=0.25)); ax.add_patch(Rectangle((x0, sl), w, giris - sl, color="#ef5350", alpha=0.25))
ax.plot([x0, x0 + w], [giris, giris], color="#9e9e9e", lw=1)
for y, t, c in ((tp, f"Target: {tp:.1f}", "#26a69a"), (giris, f"Entry: {giris:.1f}", "#9e9e9e"), (sl, f"Stop: {sl:.1f}", "#ef5350")):
    ax.text(x0 + w + 0.3, y, t, color="white", fontsize=9, va="center", bbox=dict(facecolor=c, edgecolor="none", pad=2))
last = bars[-1][3]
ax.text(n + 0.5, last, f"{last:.1f}", color="white", fontsize=9, va="center", bbox=dict(facecolor="#2962ff", edgecolor="none", pad=2))
ax.set_xlim(-1, n + w + 6); ax.tick_params(colors="#b2b5be"); [s.set_color("#2a2e39") for s in ax.spines.values()]; ax.grid(color="#2a2e39", lw=0.5); ax.yaxis.tick_right()
ax.set_title("XAUUSD · 1D · Gold Spot / U.S. Dollar        Long Position  R/R 2.0", color="#d1d4dc", loc="left", fontsize=11)
fig.tight_layout(); fig.savefig(out, facecolor=fig.get_facecolor()); print("yazıldı", out)
