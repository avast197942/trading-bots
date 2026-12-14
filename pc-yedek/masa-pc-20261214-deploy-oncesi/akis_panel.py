"""Yerel kontrol paneli (KA-20 / D): tek HTML dosyasi, sunucu yok, internete acik degil.
C:\\Users\\ad\\kaya\\masa\\panel\\akis_panel.html — tarayicida acin; 60 sn'de bir kendini yeniler. 15 dk'da bir birlestiriciden sonra uretilir."""
import html, json, os, sys, time
import akis_lib as A, masa_lib as M

OUT = os.path.join(M.HOME, "panel"); os.makedirs(OUT, exist_ok=True)
BOTS = ("akis_fx", "akis_emtia", "akis_endeks", "akis_kripto", "akis_baglam", "faiz_bot", "akis_birlestirici", "akis_karne", "akis_rapor")


def hb(b):
    try:
        t, d, n = open(os.path.join(A.STATE, f"heartbeat_{b}.txt"), encoding="utf-8").read().strip().split("|", 2)
        return t, d, n
    except Exception:
        return "—", "YOK", ""


def tablo(baslik, rows, cols):
    h = f"<h2>{html.escape(baslik)}</h2><table><tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in cols) + "</tr>"
    for r in rows:
        h += "<tr>" + "".join(f"<td>{html.escape(str(x))}</td>" for x in r) + "</tr>"
    return h + "</table>"


def main():
    sg = A.oku("akis_sinyal.json"); fz = A.oku("faiz.json"); bag = A.oku("akis_baglam.json"); ko = A.oku("akis_karne_ozet.json")
    a = A.ayar()
    parts = [f"<h1>Para Akışı Kontrol Paneli</h1><p>Güncelleme: {html.escape(sg.get('ts', '—'))} TSİ · Mod: "
             f"{'KARNE-ONLY (Telegram yayını kapalı)' if not a['yayin_15dk'] else 'YAYINDA'} · Rejim: {html.escape(str(sg.get('rejim')))} · "
             f"Seans: {html.escape(str(sg.get('seans')))} · Bugün sanal: {sg.get('gun_R', 0):+.2f}R" + (" · YENİ SİNYAL DURDU" if sg.get("durdu") else "") + "</p>"]
    rows = []
    for s, v in (sg.get("sinyal") or {}).items():
        p = v.get("plan") or {}
        rows.append([s, v.get("akis", ""), v.get("teknik", ""), v.get("guven") or "—", "EVET" if v.get("aykiri") else "", v.get("durum", ""),
                     A.fmt(p.get("giris"), s) if p else "", A.fmt(p.get("sl"), s) if p else "", A.fmt(p.get("tp1"), s) if p else "",
                     f"{A.fmt(v['destek'][0], s)} {v['destek'][1]}" if v.get("destek") else "", f"{A.fmt(v['direnc'][0], s)} {v['direnc'][1]}" if v.get("direnc") else ""])
    parts.append(tablo("Sinyaller", rows, ["Sembol", "Akış", "Teknik", "Güven", "Akışa aykırı", "Durum", "Giriş", "SL", "TP1", "Yakın destek", "Yakın direnç"]))
    g = fz.get("getiri") or {}
    parts.append(tablo("Faiz", [[k, v] for k, v in g.items() if not k.startswith("_")] + [["2s10s (bp)", fz.get("egri_2s10s_bp")], ["10Y 15 dk (bp)", fz.get("us10y_15dk_bp")],
                                ["Reel 10Y", (fz.get("reel10") or {}).get("son")], ["Fed tonu", (fz.get("fed_ton_ozet") or {}).get("yorum")],
                                ["USD faiz skoru", fz.get("usd_faiz_skoru")]], ["Gösterge", "Değer"]))
    parts.append(tablo("Merkez bankası oranları (resmi kaynak)", [[k, v["oran"], v["tarih"], v["kaynak"]] for k, v in (fz.get("oranlar") or {}).items()], ["MB", "Oran %", "Tarih", "Kaynak"]))
    parts.append(tablo("MB karar takvimi (bu hafta)", [[k["mb"], k["zaman"], k["beklenti"], k["onceki"]] for k in fz.get("mb_takvim") or []], ["MB", "Zaman", "Beklenti", "Önceki"]))
    parts.append(tablo("Carry (2Y farkları)", [[k, v["fark_bp"], v["degisim_24s_bp"]] for k, v in (fz.get("carry") or {}).items()], ["Fark", "bp", "24s değişim bp"]))
    parts.append(tablo("Tahvil ihaleleri", [[x["vade"], x["tarih"], x["btc"], x["ort6"], x["durum"]] for x in fz.get("ihale") or []], ["Vade", "Tarih", "Bid/cover", "Ort. 6", "Talep"]))
    parts.append(tablo("Bağlam", [[k, v["yon"], "; ".join(v["neden"])] for k, v in (bag.get("egilim") or {}).items()], ["Sembol", "Yön", "Gerekçe"]))
    parts.append(tablo("Karne (son 30 gün, sembol)", [[k, v["n"], v["toplam_R"], v["isabet"]] for k, v in (ko.get("son30_sembol") or {}).items()], ["Sembol", "İşlem", "Toplam R", "İsabet %"]))
    rows = []
    for b in BOTS:
        t, d, n = hb(b)
        rows.append([b, d, t, n])
    parts.append(tablo("Bot sağlığı (heartbeat)", rows, ["Bot", "Durum", "Son çalışma", "Not"]))
    try:
        msg = open(os.path.join(A.STATE, "akis_son_mesaj.txt"), encoding="utf-8").read()
        parts.append("<h2>Son birleştirici mesajı</h2><pre>" + html.escape(msg) + "</pre>")
    except Exception:
        pass
    css = ("body{font-family:Segoe UI,Arial;margin:20px;background:#fafafa;color:#222}table{border-collapse:collapse;margin-bottom:18px}"
           "td,th{border:1px solid #ccc;padding:4px 8px;font-size:13px}th{background:#eee}pre{background:#fff;border:1px solid #ccc;padding:10px;white-space:pre-wrap}")
    page = f"<!doctype html><html lang='tr'><head><meta charset='utf-8'><meta http-equiv='refresh' content='60'><title>Para Akışı Paneli</title><style>{css}</style></head><body>{''.join(parts)}<p>Bilgi amaçlıdır, yatırım tavsiyesi değildir. Emir verilmez.</p></body></html>"
    tmp = os.path.join(OUT, "akis_panel.html.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(page)
    os.replace(tmp, os.path.join(OUT, "akis_panel.html"))
    return 0


if __name__ == "__main__":
    sys.exit(A.run_main("akis_panel", main))
