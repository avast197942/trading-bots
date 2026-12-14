"""Open WebUI'a '📈 İşlem Kontrol Botu' ajanını + 'İşlem Kontrol' aracını ekler (doğrudan webui.db; önce yedek).
Kullanım: uv run --python 3.11 --no-project islem_kontrol_ajan_kur.py [--remove]
Gerektirir: kaya\\masa\\islem_kontrol_araci.py  (araç; çekirdek kod kaya\\masa\\islem_kontrol.py içinde kalır, güncellemeler otomatik)"""
import ast, json, os, re, shutil, sqlite3, sys, time, uuid

DB = os.path.expandvars(r"%USERPROFILE%\kaya\webui-data\webui.db")
SRC = os.path.expandvars(r"%USERPROFILE%\kaya\masa\islem_kontrol_araci.py")
TOOL_ID, MODEL_ID, ADI = "islem_kontrol", "islem-kontrol-botu", "📈 İşlem Kontrol Botu"
SISTEM = (
    "Sen 📈 İşlem Kontrol Botu'sun (Av. Mehmet Ünver'in trading masası için). Kullanıcı bir işlem ekran görüntüsü gönderir veya sembol/yön/giriş/SL/TP yazar ve "
    "'bu işlem nasıl' diye sorar. YAPACAKLARIN: 1) Resimdeki enstrümanı, yönü (long/short), girişi, SL'yi, TP'leri ve grafikteki güncel fiyatı oku; görünmeyeni BOŞ bırak, ASLA tahmin etme. "
    "2) Hemen islem_kontrol aracını bu alanlarla çağır (sembol boşsa araç resmi kendisi okur). Kullanıcıdan veri, indikatör veya seviye isteme. "
    "3) Araç çıktısını AYNEN, hiçbir rakamı değiştirmeden ve kısaltmadan göster; kendi yorumunu, yeni rakam veya AL/SAT cümlesi ekleme. Araç hata verdiyse hatayı olduğu gibi söyle. "
    "Fiyatlar araçta gerçek veriden hesaplanır; resim yalnızca işlemi okumak içindir. Enstrüman sınırı yoktur (forex, altın, endeks, kripto, hisse). Kullanıcı yalnızca bir soru soruyorsa (resimsiz) kısa ve Türkçe cevap ver. Türkçe, resmi ve net yaz."
)


def spec_uret(src):
    tp = {"str": "string", "int": "integer", "float": "number", "bool": "boolean"}
    out = []
    for cls in [n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == "Tools"]:
        for fn in cls.body:
            if not isinstance(fn, (ast.AsyncFunctionDef, ast.FunctionDef)) or fn.name.startswith("_"):
                continue
            doc = ast.get_docstring(fn) or ""
            aciklama = re.split(r"\n\s*:", doc)[0].strip()
            pdesc = dict(re.findall(r":param (\w+):\s*(.*)", doc))
            props, req = {}, []
            args = fn.args.args[1:]
            defaults = [None] * (len(args) - len(fn.args.defaults)) + list(fn.args.defaults)
            for a, d in zip(args, defaults):
                if a.arg.startswith("__"):
                    continue
                props[a.arg] = {"type": tp.get(getattr(a.annotation, "id", "str"), "string"), "description": pdesc.get(a.arg, a.arg)}
                if d is None:
                    req.append(a.arg)
            out.append({"name": fn.name, "description": aciklama, "parameters": {"type": "object", "properties": props, "required": req}})
    return out


def main():
    src = open(SRC, encoding="utf-8").read()
    specs = spec_uret(src)
    print("araç fonksiyonları:", [s["name"] for s in specs])
    ts = time.strftime("%Y%m%d-%H%M%S")
    yedek = DB + ".yedek-islemkontrol-" + ts
    k = sqlite3.connect(DB, timeout=60); h = sqlite3.connect(yedek); k.backup(h); h.close()
    print("yedek:", yedek, os.path.getsize(yedek), "bayt")
    c = sqlite3.connect(DB, timeout=60); c.execute("pragma busy_timeout=60000")
    admin = c.execute("select id from user where role='admin' order by created_at limit 1").fetchone()[0]
    now = int(time.time())
    cols = lambda t: [r[1] for r in c.execute(f"pragma table_info({t})")]

    def ekle(t, **row):
        kk = cols(t); row = {a: b for a, b in row.items() if a in kk}
        c.execute(f"insert into {t} ({','.join(row)}) values ({','.join('?' * len(row))})", list(row.values()))

    def grant(tur, rid):
        c.execute("delete from access_grant where resource_type=? and resource_id=?", (tur, rid))
        for p in ("read", "write"):
            c.execute("insert into access_grant (id,resource_type,resource_id,principal_type,principal_id,permission,created_at) values (?,?,?,?,?,?,?)",
                      (str(uuid.uuid4()), tur, rid, "user", admin, p, now))
    if "--remove" in sys.argv:
        c.execute("delete from tool where id=?", (TOOL_ID,)); c.execute("delete from model where id=?", (MODEL_ID,))
        c.execute("delete from access_grant where resource_id in (?,?)", (TOOL_ID, MODEL_ID)); c.commit(); print("kaldırıldı."); return
    c.execute("delete from tool where id=?", (TOOL_ID,))
    ekle("tool", id=TOOL_ID, user_id=admin, name="İşlem Kontrol", content=src, specs=json.dumps(specs, ensure_ascii=False),
         meta=json.dumps({"description": "İşlem kontrolü: öneri, risk, günlük/haftalık destek-direnç, iğne seviyeleri, DXY (gerçek veri)", "manifest": {"title": "İşlem Kontrol", "version": "1.0"}}, ensure_ascii=False),
         valves=None, created_at=now, updated_at=now, is_active=1)
    grant("tool", TOOL_ID)
    c.execute("delete from model where id=?", (MODEL_ID,))
    meta = {"description": "Ekran görüntüsünü at, 'bu işlem nasıl' de: öneri, risk seviyesi, günlük/haftalık destek-direnç, muhtemel iğne seviyeleri, DXY. Ücretsiz.",
            "profile_image_url": "/static/favicon.png", "capabilities": {"vision": True, "citations": False, "file_upload": True}, "toolIds": [TOOL_ID],
            "tags": [{"name": "Trading"}]}
    params = {"system": SISTEM, "temperature": 0.1, "function_calling": "native"}
    ekle("model", id=MODEL_ID, user_id=admin, base_model_id="uzun-belge", name=ADI, meta=json.dumps(meta, ensure_ascii=False),
         params=json.dumps(params, ensure_ascii=False), created_at=now, updated_at=now, is_active=1)
    grant("model", MODEL_ID)
    c.commit()
    print("ajan:", c.execute("select id,name,base_model_id from model where id=?", (MODEL_ID,)).fetchone())


if __name__ == "__main__":
    main()
