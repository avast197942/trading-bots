"""Forexbot kanalı (FOREXBOT_KANAL_ID) – 2 saatlik kısa seviye + gösterge raporu. Yapay zekâ yalnızca kısa yorum yazar.
Replaces box watch/levels2. Slots (TSİ): 10,12,14,16,18,20,22 (hafta sonu yalnız BTC). schtasks her 30 dk çalıştırır; slot başına bir kez gönderir.
Kullanım: forexbot.py [--dry-run] [--force]   (--dry-run: yazdır, gönderme)"""
import sys
import masa_lib as M, masa_report as R

SLOTS = (10, 12, 14, 16, 18, 20, 22)


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"
    force = "--force" in argv
    n = M.now(); st_path = M.os.path.join(M.STATE_DIR, "forexbot.json"); st = M.load_json(st_path, {})
    slot = f"{n:%Y-%m-%d}T{n.hour:02d}"
    if not force and not dry:
        if n.hour not in SLOTS or n.minute >= 40:
            return 0
        if st.get("last") == slot:
            return 0
    weekend = n.weekday() >= 5
    syms = ("BTC",) if weekend else M.SYMS
    data_day, ev_txt = False, ""
    try:
        evs = [e for e in M.ff_events() if e["dt"].date() == n.date()]
        data_day = bool(evs)
        if evs:
            ev_txt = "📅 3★ bugün: " + " | ".join(f"{e['dt']:%H:%M} {e['title']}" for e in evs[:4])
    except Exception as e:
        M.log("calendar error " + type(e).__name__, "forexbot")
    res, dxy = R.collect(syms, data_day, log=lambda m: M.log(m, "forexbot"))
    parts = [f"📊 Forexbot 1G seviye + gösterge – {n:%d.%m.%Y %H:%M} TSİ", ev_txt] if ev_txt else [f"📊 Forexbot 1G seviye + gösterge – {n:%d.%m.%Y %H:%M} TSİ"]
    parts.append(R.dxy_line(dxy))
    for s in syms:
        parts.append(R.forex_block(res[s]))
    com = R.commentary({s: r for s, r in res.items()}, log=lambda m: M.log(m, "forexbot"), dxy=dxy)
    parts.append(com if com else "Yorum: yapay zekâ yorumu şu an alınamadı; yalnızca kod hesapları gösterildi.")
    text = "\n\n".join(p for p in parts if p)
    ok = M.tg_send(text, "levels", dry=dry)
    if ok:  # gün sonu tutarlılık günlüğü (masa_tutarlilik.py)
        R.journal_run("forexbot", "slot", "levels", res, text, dry=dry, data_day=data_day, dxy=dxy)
    if ok and not dry:
        st["last"] = slot; M.save_json(st_path, st); M.log(f"sent {slot}", "forexbot")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
