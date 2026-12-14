# -*- coding: utf-8 -*-
"""3★ veri günü PDF'i: etkilenen enstrümanlar için YALNIZCA Long / Short likidite (iğne) bölgeleri (dunya_takvim.py çağırır).

Veri (ücretsiz, anahtarsız, canlı; elle giriş yok, seviye UYDURULMAZ):
  - FXSSI OANDA Position/Order Book deneme ucu (c.fxssi.com/api/order-book) - sentiment_zonlar.py ile aynı kaynak (~1-2 gün gecikmeli)
  - Titan FX order/position bilgisi (research.titanfx.com) - xau_sentiment_blok.py ile aynı kaynak (XAUUSD, EURUSD, USDJPY)
Tanım (şeffaf):
  Long likidite  = fiyatın ALTINDA long pozisyon + satış emri (long stop-loss) yoğunluğu -> aşağı iğne / stop avı bölgesi
  Short likidite = fiyatın ÜSTÜNDE short pozisyon + alış emri (short stop-loss) yoğunluğu -> yukarı iğne / stop avı bölgesi
  Bölge = fiyatın %0,3'ü genişliğinde en yoğun (örtüşmeyen) 3 pencere, fiyatın ±%3'ü içinde; yüzde = o taraftaki toplam içindeki pay.
Kaynak alınamazsa o satıra 'veri yok' yazılır.
PDF: fpdf2 (varsa, Türkçe TTF yazı tipiyle) ya da standart kütüphaneyle yazılan sade PDF (Helvetica, Türkçe harfler sadeleştirilir)."""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone

TSI = timezone(timedelta(hours=3))
UA = "Mozilla/5.0 (compatible; forexbot/1.0)"
FXSSI = {"XAUUSD": "XAUUSD", "EURUSD": "EURUSD", "USDJPY": "USDJPY", "US100": "NAS100", "GBPUSD": "GBPUSD", "AUDUSD": "AUDUSD",
         "NZDUSD": "NZDUSD", "USDCAD": "USDCAD", "USDCHF": "USDCHF"}
TITAN = {"XAUUSD", "EURUSD", "USDJPY"}
EK_PARITE = {"GBP": "GBPUSD", "AUD": "AUDUSD", "NZD": "NZDUSD", "CAD": "USDCAD", "CHF": "USDCHF"}   # diğer ülkelerin 3★ verisi
ONDALIK = {"XAUUSD": 1, "EURUSD": 4, "USDJPY": 2, "US100": 0, "GBPUSD": 4, "AUDUSD": 4, "NZDUSD": 4, "USDCAD": 4, "USDCHF": 4}
AD = {"XAUUSD": "Ons (XAUUSD)", "US100": "US100 (Nasdaq 100)"}
GENIS, ARALIK, N = 0.003, 0.03, 3


def _json(url, headers=None, timeout=15):
    h = {"User-Agent": UA}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def zonlar(noktalar, fiyat, alt):
    """noktalar: [(fiyat, ağırlık)] -> en yoğun N pencere [(lo, hi, pay%)] (alt=True: fiyat altı, False: üstü), fiyata yakından uzağa."""
    p = sorted((x, w) for x, w in noktalar if w and w > 0 and abs(x - fiyat) <= fiyat * ARALIK and ((x < fiyat) if alt else (x > fiyat)))
    if not p:
        return []
    top = sum(w for _, w in p)
    g = fiyat * GENIS
    aday = []
    for i, (x0, _) in enumerate(p):
        s = sum(w for x, w in p[i:] if x < x0 + g)
        aday.append((s, x0))
    aday.sort(reverse=True)
    sec = []
    for s, x0 in aday:
        if all(abs(x0 - y) >= g for _, y in sec):
            sec.append((s, x0))
        if len(sec) >= N:
            break
    out = []
    for s, x0 in sec:
        icerik = [x for x, _ in p if x0 <= x < x0 + g]
        out.append((min(icerik), max(icerik), round(100 * s / top)))
    out.sort(key=lambda z: abs((z[0] + z[1]) / 2 - fiyat))
    return [z for z in out if z[2] >= 1]


def fxssi(sym):
    j = _json(f"https://c.fxssi.com/api/order-book?pair={FXSSI[sym]}",
              {"Referer": "https://fxssi.com/tools/order-book", "Origin": "https://fxssi.com"})
    f = float(j["price"])
    lv = j["levels"]
    alt = [(float(l["price"]), float(l.get("pl") or 0) + float(l.get("os") or 0)) for l in lv]
    ust = [(float(l["price"]), float(l.get("ps") or 0) + float(l.get("ol") or 0)) for l in lv]
    t = datetime.fromtimestamp(j["time"], timezone.utc)
    gec = round((j.get("server_time", j["time"]) - j["time"]) / 3600)
    return {"kaynak": "FXSSI (OANDA defteri)", "fiyat": f, "long": zonlar(alt, f, True), "short": zonlar(ust, f, False), "zaman": t, "gecikme": gec}


def titan(sym):
    j = _json(f"https://research.titanfx.com/api/order-position-info?symbol={sym}")
    f = float(j["price"])
    pos, ordr = j.get("position") or [], j.get("order") or []
    alt = [(float(r[0]), float(r[1])) for r in pos] + [(float(r[0]), float(r[2])) for r in ordr]
    ust = [(float(r[0]), float(r[2])) for r in pos] + [(float(r[0]), float(r[1])) for r in ordr]
    t = datetime.fromisoformat(str(j["time"]).replace("Z", "+00:00"))
    return {"kaynak": "Titan FX", "fiyat": f, "long": zonlar(alt, f, True), "short": zonlar(ust, f, False), "zaman": t, "gecikme": None}


def veriler(sym, getir=None):
    getir = getir or {"fxssi": fxssi, "titan": titan}
    out = []
    for k, fn in getir.items():
        if k == "fxssi" and sym not in FXSSI or k == "titan" and sym not in TITAN:
            continue
        try:
            out.append(fn(sym))
        except Exception as e:
            out.append({"kaynak": {"fxssi": "FXSSI (OANDA defteri)", "titan": "Titan FX"}[k], "hata": type(e).__name__})
    return out


def _f(x, sym):
    d = ONDALIK.get(sym, 2)
    s = f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def _zm(zs, sym):
    if not zs:
        return "veri yok"
    return "; ".join(f"{_f(a, sym)}-{_f(b, sym)} (%{p})" if a != b else f"{_f(a, sym)} (%{p})" for a, b, p in zs)


def model(olaylar, simdi, baslik_ek="", getir=None):
    """Belge modeli: [('h1'|'h2'|'p'|'k', metin) | ('tablo', başlıklar, satırlar)] + enstrüman listesi."""
    ens = {}
    for o in olaylar:
        hedef = list(o.get("enstrumanlar") or [])
        if o["para"] in EK_PARITE:
            hedef.append(EK_PARITE[o["para"]])
        for s in hedef:
            ens.setdefault(s, []).append(f"{datetime.fromtimestamp(o['t'], TSI):%H:%M} {o['para']} {o['ad']}")
    if not ens:
        return None, []
    g = datetime.fromtimestamp(simdi, TSI)
    M = [("h1", "3 Yıldızlı Veri Günü - Long / Short Likidite (İğne) Bölgeleri"),
         ("p", f"{g:%d.%m.%Y %H:%M} TSİ" + (f" - {baslik_ek}" if baslik_ek else ""))]
    sira = [s for s in ("XAUUSD", "EURUSD", "USDJPY", "US100") if s in ens] + sorted(s for s in ens if s not in ("XAUUSD", "EURUSD", "USDJPY", "US100"))
    for s in sira:
        M.append(("h2", AD.get(s, s)))
        M.append(("k", "İlgili 3 yıldızlı veri: " + "; ".join(dict.fromkeys(ens[s]))[:300]))
        satir = []
        for v in veriler(s, getir):
            if v.get("hata") or not (v.get("long") or v.get("short")):
                satir.append([v["kaynak"], "veri yok", "veri yok", "-"])
                continue
            z = v["zaman"].astimezone(TSI).strftime("%d.%m %H:%M") + (f" (~{v['gecikme']} sa gecikme)" if v.get("gecikme") else "")
            satir.append([f"{v['kaynak']} | fiyat {_f(v['fiyat'], s)}", _zm(v["long"], s), _zm(v["short"], s), z])
        if not satir:
            satir.append(["-", "veri yok", "veri yok", "-"])
        M.append(("tablo", ["Kaynak", "Long likidite (fiyat altı)", "Short likidite (fiyat üstü)", "Veri zamanı (TSİ)"], satir))
    M.append(("k", "Long likidite: fiyatın altında long pozisyon + satış emri (long stop) yoğunluğu, aşağı iğne bölgesi. "
                   "Short likidite: fiyatın üstünde short pozisyon + alış emri (short stop) yoğunluğu, yukarı iğne bölgesi. "
                   "Yüzde: o taraftaki toplam yoğunluk içindeki pay. Ücretsiz kaynaklar gecikmeli olabilir. Bilgi amaçlıdır, yatırım tavsiyesi değildir."))
    return M, sira


# ------------------------------------------------------------------ çizim
FONTLAR = [("C:\\Windows\\Fonts\\arial.ttf", "C:\\Windows\\Fonts\\arialbd.ttf"),
           ("C:\\Windows\\Fonts\\segoeui.ttf", "C:\\Windows\\Fonts\\segoeuib.ttf"),
           ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]


def _font():
    e = os.environ.get("DUNYA_PDF_FONT")
    adaylar = ([(e, e)] if e else []) + FONTLAR
    for n, b in adaylar:
        if n and os.path.exists(n):
            return n, (b if b and os.path.exists(b) else n)
    return None


def ciz_fpdf(M):
    from fpdf import FPDF
    fn = _font()
    if not fn:
        raise RuntimeError("TTF yok")
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(True, 12)
    pdf.add_font("TR", "", fn[0])
    pdf.add_font("TR", "B", fn[1])
    pdf.add_page()
    W = pdf.w - 2 * pdf.l_margin
    for m in M:
        if m[0] == "h1":
            pdf.set_font("TR", "B", 15)
            pdf.multi_cell(W, 8, m[1], new_x="LMARGIN", new_y="NEXT")
        elif m[0] == "h2":
            pdf.ln(3)
            pdf.set_font("TR", "B", 12)
            pdf.set_fill_color(230, 236, 245)
            pdf.cell(W, 7, m[1], new_x="LMARGIN", new_y="NEXT", fill=True)
        elif m[0] in ("p", "k"):
            pdf.set_font("TR", "", 9 if m[0] == "p" else 8)
            pdf.multi_cell(W, 4.5, m[1], new_x="LMARGIN", new_y="NEXT")
        elif m[0] == "tablo":
            pdf.set_font("TR", "", 8.5)
            with pdf.table(col_widths=(48, 90, 90, 39), text_align="LEFT", line_height=5, first_row_as_headings=True) as t:
                for r in [m[1]] + m[2]:
                    row = t.row()
                    for c in r:
                        row.cell(str(c))
    return bytes(pdf.output())


TR_ASCII = str.maketrans({"ğ": "g", "Ğ": "G", "ş": "s", "Ş": "S", "ı": "i", "İ": "I", "–": "-", "—": "-", "★": "*"})


def ciz_basit(M):
    """Standart kütüphane: tek yazı tipi (Helvetica, WinAnsi), metin satırları; Türkçe ğ/ş/ı sadeleştirilir."""
    satirlar = []

    def sar(metin, boyut, kalin=False, girinti=0):
        en = int((780 - girinti) / (boyut * 0.5))
        s = metin.translate(TR_ASCII)
        while s:
            if len(s) <= en:
                satirlar.append((boyut, kalin, girinti, s))
                break
            k = s.rfind(" ", 0, en)
            k = k if k > 0 else en
            satirlar.append((boyut, kalin, girinti, s[:k]))
            s = s[k:].lstrip()
    for m in M:
        if m[0] == "h1":
            sar(m[1], 15, True)
        elif m[0] == "h2":
            satirlar.append((6, False, 0, ""))
            sar(m[1], 12, True)
        elif m[0] in ("p", "k"):
            sar(m[1], 9 if m[0] == "p" else 8)
        elif m[0] == "tablo":
            for r in m[2]:
                sar(f"{r[0]}  [{r[3]}]", 9, True, 10)
                sar("LONG likidite: " + r[1], 9, False, 20)
                sar("SHORT likidite: " + r[2], 9, False, 20)
    sayfalar, cur, y = [], [], 560
    for b, k, g, s in satirlar:
        if y - b * 1.4 < 30:
            sayfalar.append(cur)
            cur, y = [], 560
        y -= b * 1.4
        cur.append((b, k, g, s, y))
    sayfalar.append(cur)
    esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    nesne = []
    sayfa_ref = []
    for i, sf in enumerate(sayfalar):
        akis = "".join(f"BT /{'F2' if k else 'F1'} {b} Tf {30 + g} {y:.1f} Td ({esc(s)}) Tj ET\n" for b, k, g, s, y in sf)
        veri = akis.encode("cp1252", "replace")
        nesne.append(f"<< /Length {len(veri)} >>\nstream\n".encode() + veri + b"\nendstream")
        sayfa_ref.append(len(nesne))
    ilk = len(nesne) + 1           # sonra: sayfalar, pages, fontlar, katalog
    sayfa_nesneleri = []
    pages_no = ilk + len(sayfalar)
    f1, f2, kat = pages_no + 1, pages_no + 2, pages_no + 3
    for i, ref in enumerate(sayfa_ref):
        sayfa_nesneleri.append(f"<< /Type /Page /Parent {pages_no} 0 R /MediaBox [0 0 842 595] /Contents {ref} 0 R "
                               f"/Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R >> >> >>".encode())
    nesne += sayfa_nesneleri
    nesne.append(f"<< /Type /Pages /Kids [{' '.join(f'{ilk + i} 0 R' for i in range(len(sayfalar)))}] /Count {len(sayfalar)} >>".encode())
    nesne.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    nesne.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    nesne.append(f"<< /Type /Catalog /Pages {pages_no} 0 R >>".encode())
    out = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    ofs = []
    for i, n in enumerate(nesne, 1):
        ofs.append(len(out))
        out += f"{i} 0 obj\n".encode() + n + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(nesne) + 1}\n0000000000 65535 f \n".encode() + "".join(f"{o:010d} 00000 n \n" for o in ofs).encode()
    out += f"trailer\n<< /Size {len(nesne) + 1} /Root {kat} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def uret(olaylar, simdi, baslik_ek="", getir=None, zorla_basit=False):
    """-> (dosya adı, PDF bytes) ya da None (3★ olayın etkilediği enstrüman yoksa)."""
    M, sira = model(olaylar, simdi, baslik_ek, getir)
    if not M:
        return None
    veri = None
    if not zorla_basit:
        try:
            veri = ciz_fpdf(M)
        except Exception:
            veri = None
    if veri is None:
        veri = ciz_basit(M)
    return f"likidite_3yildiz_{datetime.fromtimestamp(simdi, TSI):%Y%m%d_%H%M}.pdf", veri
