"""Haber botu PC sürümü (2026-11-18 14:20 itibarıyla forexbot/levels2 kanalı -1004294339593; ana gruba artık gitmez): ücretsiz RSS (feeds.txt, RSSHub gerekmez) + anahtar kelime süzgeci (keywords.txt: [include]/[exclude]/[priority]).
Yalnız XAU, US100, EURUSD, BTC ile ilgili başlıklar. Zamanlanmış görev 'Masa Haber 5dk' her 5 dakikada --always ile çalışır (gün boyu; yalnız levels2 kanalına gider). --always olmadan eski 3★ pencere kontrolü durur (verinin 15 dk öncesi - 45 dk sonrası). Yeni haber yoksa mesaj atmaz.
Başlık Türkçeye ücretsiz modelle çevrilir (rakam koruması var; çeviri alınamazsa İngilizce başlık gider). Teyit etiketi yapay zekâ kullanmaz: birden fazla bağımsız kaynakta aynı haber '✅ teyitli', Fed/ECB/Hazine '🏛 resmi kaynak', tek kaynak veya söylenti dili '⚠️ teyitsiz'. Tek kaynaklı önemli haber sonradan teyit edilirse orijinal mesaja '✅ Teyit edildi' yanıtı gider.
Kullanım: masa_news.py [--dry-run] [--seed] [--always]
--seed: mevcut haberleri 'görüldü' işaretler, göndermez (ilk kurulumda spam olmasın diye bir kez çalıştırın)."""
import re, sys, time, urllib.request, html
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone, timedelta
import concurrent.futures
import masa_lib as M
import masa_net as NET

MAX_PER_RUN, MAX_AGE_H = 6, 4


def load_feeds():
    out = []
    with open(M.os.path.join(M.HOME, "feeds.txt"), encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln and not ln.startswith("#") and "|" in ln:
                n, u = ln.split("|", 1); out.append((n.strip(), u.strip()))
    return out


def load_kw():
    sec, inc, exc, pri = None, [], [], []
    with open(M.os.path.join(M.HOME, "keywords.txt"), encoding="utf-8") as f:
        lines = f.readlines()
    for ln in lines:
        raw = ln.rstrip("\n")
        s = raw.strip()
        if s.startswith("["):
            sec = s.strip("[]").lower(); continue
        if not s or s.startswith("#"):
            continue
        if sec == "include" and "|" in s:
            p, t = s.rsplit("|", 1); inc.append((p.strip().lower(), [x.strip() for x in t.split(",") if x.strip()]))
        elif sec == "exclude":
            exc.append(raw.lower() if raw.startswith(" ") else s.lower())
        elif sec == "priority":
            pri.append(s.lower())
    return inc, exc, pri


def has(pat, text):
    pat = pat.strip()
    if len(pat) <= 4 and pat.isalnum():
        return re.search(r"\b" + re.escape(pat) + r"\b", text) is not None
    return pat in text


def fetch(url):
    root = ET.fromstring(NET.get(url, 20))
    items = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        g = lambda name: next((c for c in it if c.tag.split("}")[-1] == name), None)
        t, l, d = g("title"), g("link"), g("pubDate") or g("published") or g("updated")
        link = (l.get("href") if l is not None and l.get("href") else (l.text if l is not None else "")) or ""
        dt = None
        try:
            dt = parsedate_to_datetime(d.text) if d is not None and d.text and "," in d.text else datetime.fromisoformat(d.text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
        if t is not None and t.text:
            items.append({"title": html.unescape(re.sub(r"<[^>]+>", "", t.text)).strip(), "link": link.strip(), "dt": dt})
    return items


def translate(titles):
    if not titles:
        return {}
    facts = "\n".join(titles)
    user = "Aşağıdaki finans haber başlıklarını Türkçeye çevir. Aynı sırayla, her satırda 'N. çeviri' biçiminde. Rakamları, isimleri, ticker'ları olduğu gibi koru; yorum ekleme.\n\n" + "\n".join(f"{i+1}. {t}" for i, t in enumerate(titles))
    import free_llm as FL
    r = FL.chat("Finans haberleri için Türkçe çevirmensin. Rakamları değiştirme.", user, max_tokens=800, facts=facts + "\n" + "".join(str(i) for i in range(1, 30)), log=lambda m: M.log(m, "news"))
    out = {}
    if r:
        for ln in r[0].splitlines():
            m = re.match(r"\s*(\d+)[.)]\s*(.+)", ln)
            if m and 1 <= int(m.group(1)) <= len(titles):
                out[int(m.group(1)) - 1] = m.group(2).strip()
    return out


# ---- Teyit etiketi (zero-AI; Grok haber botundan, 2026-11-14 / PC 2026-11-18) ----
OFFICIAL_SOURCES = {"Federal Reserve", "Federal Reserve Speeches", "ECB Press", "U.S. Treasury"}
CONFIRM_WINDOW_HOURS = 24
CONFIRM_MIN_SHARED = 3
CONFIRM_JACCARD = 0.4
CONFIRM_SEQ = 0.6
FOLLOW_HOURS = 24
_STOP = set("""the a an and or of to in on for at by with from as is are be was were has have had will would
its it this that after before over under into amid says said say new news live update updates vs per than
more most less up down out off about what why how who when where week day today year us u s""".split())
RUMOR_RE = re.compile(
    r"(?i)(\biddia(?:sı|si|lar(?:ı|i)?(?:na|ne)?|sına|sine)?\b|kaynaklara\s+g[oö]re|"
    r"\breportedly\b|\bsources\s+say\b|\bsource\s+says\b|\ballegedly\b|"
    r"\bunconfirmed\b|\bsöylenti\b|according to (?:sources|people familiar))"
)


def normalize_title(title):
    t = html.unescape((title or "").lower())
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"[^a-z0-9\s]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def outlet_of(source):
    """Feeds from the same publisher count as one source."""
    s = (source or "").lower()
    if s.endswith(" (google news)"):
        s = s[: -len(" (google news)")]
    for key in ("cnbc", "marketwatch", "investinglive", "investing.com", "bloomberg",
                "wallstreetcn", "yahoo", "fxstreet", "coindesk", "wsj", "wall street journal", "nasdaq",
                "bbc", "guardian", "cointelegraph", "actionforex", "oilprice", "decrypt", "reuters"):
        if s.startswith(key):
            return key
    return s


def is_rumor(text):
    return bool(RUMOR_RE.search(text or ""))


def _content_words(norm):
    return {w for w in norm.split() if len(w) >= 3 and w not in _STOP}


def same_story(a_norm, b_norm):
    if not a_norm or not b_norm:
        return False
    wa, wb = _content_words(a_norm), _content_words(b_norm)
    if wa and wb:
        shared = wa & wb
        if len(shared) >= CONFIRM_MIN_SHARED and len(shared) / len(wa | wb) >= CONFIRM_JACCARD:
            return True
    return SequenceMatcher(None, a_norm, b_norm).ratio() >= CONFIRM_SEQ


def confirm_status(item, seen, now=None, names=None):
    """Return ("resmi"|"teyitli"|"tek", n_outlets). Uses only titles already fetched (no extra requests)."""
    if item.get("source") in OFFICIAL_SOURCES:
        return "resmi", 1
    norm = normalize_title(item.get("title") or "")
    now = now or M.now()
    cutoff = now - timedelta(hours=CONFIRM_WINDOW_HOURS)
    outlets = {outlet_of(item.get("source") or "")}
    official = False
    for v in (seen or {}).values():
        if not isinstance(v, dict):
            continue
        src = v.get("source") or ""
        o = outlet_of(src)
        if o in outlets and src not in OFFICIAL_SOURCES:
            continue
        try:
            dt = datetime.fromisoformat(str(v.get("ts")))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=M.TZ)
            if dt < cutoff:
                continue
        except Exception:
            continue
        other = v.get("norm") or normalize_title(v.get("title") or "")
        if same_story(norm, other):
            if names is not None and o not in outlets:
                names.append(src)
            outlets.add(o)
            if src in OFFICIAL_SOURCES:
                official = True
    if official:
        return "resmi", len(outlets)
    if len(outlets) >= 2:
        return "teyitli", len(outlets)
    return "tek", 1


def confirm_label(item):
    st, n = item.get("confirm") or ("", 0)
    if st == "resmi":
        return " 🏛 resmi kaynak"
    rumor = item.get("rumor") or is_rumor(item.get("title") or "") or is_rumor(item.get("title_tr") or "")
    if rumor and st != "resmi":
        return " ⚠️ teyitsiz (söylenti)"
    if st == "teyitli":
        return f" ✅ teyitli ({n} kaynak)"
    if st == "tek":
        return " ⚠️ teyitsiz (tek kaynak)"
    return ""


def apply_confirm(item, seen, now=None):
    src = item.get("source") or item.get("src") or ""
    item["source"] = src
    item["priority"] = bool(item.get("priority") or item.get("prio"))
    item["rumor"] = is_rumor(item.get("title") or "") or is_rumor(item.get("title_tr") or "")
    st, n = confirm_status(item, seen, now)
    item["confirm"] = [st, n]
    return item


def format_item(item, title):
    mark = "🔴" if item.get("prio") or item.get("priority") else "📰"
    tags = ",".join(item.get("tags") or [])
    return f"{mark} [{tags}] {title}{confirm_label(item)}\n{item.get('src') or item.get('source') or ''} – {item.get('link') or ''}"


def seen_rec(title, source, message_id=None):
    rec = {
        "ts": M.now().isoformat(),
        "t": int(time.time()),
        "title": title or "",
        "norm": normalize_title(title or ""),
        "source": source or "",
    }
    if message_id and str(message_id).isdigit():
        rec["message_id"] = str(message_id)
    return rec


def seen_unix(v):
    """Prune helper: old news.json values are unix ints; new ones are dicts with t/ts."""
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        if isinstance(v.get("t"), (int, float)):
            return float(v["t"])
        ts = v.get("ts")
        if ts:
            try:
                dt = datetime.fromisoformat(str(ts))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.timestamp()
            except Exception:
                return 0.0
    return 0.0


def track_unconfirmed(st, item, mid):
    """Remember 🔴 items posted as teyitsiz so a later confirmation can be quoted."""
    st_c = (item.get("confirm") or [""])[0]
    if st_c != "tek" or not (item.get("priority") or item.get("prio")):
        return
    st.setdefault("unconfirmed", []).append({
        "title": item["title"],
        "source": item.get("source") or item.get("src") or "",
        "title_tr": item.get("title_tr") or "",
        "message_id": str(mid) if mid and mid is not True else "",
        "posted_ts": M.now().isoformat(),
    })


def check_followups(st, dry=False, send=None):
    """Post a short '✅ Teyit edildi' reply to the original Telegram message when a tek-kaynak 🔴 story is confirmed."""
    lst = st.get("unconfirmed") or []
    if not lst:
        return 0
    seen = st.get("seen") or {}
    now = M.now()
    keep, sent_n = [], 0
    send = send or (lambda text, reply_to=None: M.tg_send(text, "levels", konu="haberler", dry=dry, reply_to=reply_to))
    for u in lst:
        try:
            age_h = (now - datetime.fromisoformat(u["posted_ts"])).total_seconds() / 3600
        except Exception:
            age_h = FOLLOW_HOURS + 1
        if age_h > FOLLOW_HOURS:
            M.log(f"FOLLOWUP expired (no confirmation in {FOLLOW_HOURS}h): {(u.get('title') or '')[:120]}", "news")
            continue
        names = []
        status, n = confirm_status({"title": u["title"], "source": u["source"]}, seen, now, names)
        if status not in ("teyitli", "resmi"):
            keep.append(u)
            continue
        extra = ", ".join(names[:3])
        head = "✅ Teyit edildi" + (" (resmi kaynak)" if status == "resmi" else f" ({n} kaynak)")
        text = f"{head}: {extra}" if extra else head
        if not str(u.get("message_id") or "").isdigit():
            text += f"\n• {u.get('title_tr') or u.get('title') or ''}"
        mid = send(text, reply_to=u.get("message_id") or None)
        if not mid and u.get("message_id"):   # original message not in this chat (older routing): post standalone with the headline
            mid = send(text + ("" if not str(u.get("message_id") or "").isdigit() else f"\n\u2022 {u.get('title_tr') or u.get('title') or ''}"), reply_to=None)
        if mid:
            sent_n += 1
            M.log(f"FOLLOWUP confirmed, telegram id={mid} reply_to={u.get('message_id')}: {(u.get('title') or '')[:120]}", "news")
        else:
            keep.append(u)
    st["unconfirmed"] = keep
    return sent_n


def dup_story(a, b):
    """Stricter than same_story: used only to avoid sending the same story twice."""
    if not a or not b:
        return False
    if a == b:
        return True
    wa, wb = _content_words(a), _content_words(b)
    sh = wa & wb
    if len(sh) >= 4 and len(sh) / max(1, len(wa | wb)) >= 0.6:
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.8


GN_ALLOW = ("reuters", "bloomberg", "cnbc", "wall street journal", "wsj", "financial times", "marketwatch", "yahoo finance", "coindesk", "cointelegraph", "fxstreet", "barron", "forbes", "kitco", "bbc", "associated press", "ap news", "guardian", "fortune", "business insider", "investing.com", "axios", "politico", "al jazeera", "tradingview", "fox business", "seeking alpha", "the block", "decrypt", "bitcoin magazine", "morningstar", "nasdaq", "mining.com", "anadolu", "abc news", "cbs news", "nbc news", "kiplinger", "investopedia", "ing think", "dailyfx", "fxempire", "actionforex", "the economist", "new york times", "washington post", "cnn", "ft.com", "yahoo")


def gnews_item(it):
    """Google News titles look like 'Headline - Publisher'; split the publisher off."""
    m = re.match(r"^(.*\S)\s+-\s+([^-]{2,50})$", it["title"])
    if m:
        it["title"], it["pub"] = m.group(1).strip(), m.group(2).strip()
    return it


def _fetch_one(nu):
    try:
        return nu[0], fetch(nu[1]), None
    except Exception as e:
        return nu[0], None, e


def main(argv):
    dry = "--dry-run" in argv or M.os.environ.get("MASA_DRYRUN") == "1"; seed = "--seed" in argv
    n = M.now()
    if "--always" not in argv and not seed:
        try:
            active = [e for e in M.ff_events() if e["dt"] - timedelta(minutes=15) <= n <= e["dt"] + timedelta(minutes=45)]
        except Exception as e:
            M.log("calendar error " + type(e).__name__, "news"); return 0
        if not active:
            return 0
    inc, exc, pri = load_kw()
    sp = M.os.path.join(M.STATE_DIR, "news.dry.json" if dry else "news.json"); st = M.load_json(sp, {"seen": {}})
    if "seen" not in st or not isinstance(st["seen"], dict):
        st["seen"] = {}
    seen = st["seen"]; new = []
    NET.init(M.STATE_DIR, log=lambda m: M.log(m, "news"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(_fetch_one, load_feeds()))
    known = st.setdefault("feeds_seen", [])
    for name, items, err in results:
        if isinstance(err, NET.Skipped):
            continue
        if err is not None:
            M.log(f"feed {name}: {type(err).__name__} {str(err)[:90]}", "news"); continue
        first_time = name not in known
        if first_time:
            known.append(name)
        gn = name.startswith("Google News")
        for it in items[:60]:
            if gn:
                it = gnews_item(it)
                if not any(x in (it.get("pub") or "").lower() for x in GN_ALLOW):
                    continue
            srcname = f"{it['pub']} (Google News)" if it.get("pub") else name
            key = (it["link"] or it["title"])[:200]
            if key in seen:
                continue
            seen[key] = seen_rec(it.get("title") or "", srcname)
            if seed:
                continue
            if first_time and not it["dt"]:
                continue  # undated items of a feed seen for the first time: treat as backlog, do not send
            if it["dt"] and datetime.now(timezone.utc) - it["dt"] > timedelta(hours=MAX_AGE_H):
                continue
            low = " " + it["title"].lower() + " "
            if any(x in low for x in exc):
                continue
            tags = []
            for p, t in inc:
                if has(p, low):
                    tags += [x for x in t if x not in tags]
            if tags:
                it.update(tags=tags, src=srcname, source=srcname, prio=any(has(p, low) for p in pri),
                          priority=any(has(p, low) for p in pri), key=key)
                new.append(it)
    now_dt = datetime.now(timezone.utc)
    new.sort(key=lambda x: (not x["prio"], -(x["dt"] or now_dt).timestamp()))   # priority first, newest first
    cutoff_t = time.time() - 24 * 3600
    sent_norms = [v.get("norm") or "" for v in seen.values() if isinstance(v, dict) and v.get("sent") and seen_unix(v) > cutoff_t]
    uniq, uniq_norms = [], []
    for x in new:                                   # same story already sent (or earlier in this run) -> send once
        n = normalize_title(x["title"])
        if any(dup_story(n, o) for o in sent_norms) or any(dup_story(n, o) for o in uniq_norms):
            continue
        uniq.append(x); uniq_norms.append(n)
    new = uniq[:MAX_PER_RUN]
    new.sort(key=lambda x: (x["dt"] or now_dt))      # send oldest -> newest
    ok = True
    if new:
        tr = translate([x["title"] for x in new])
        for i, x in enumerate(new):
            title = tr.get(i) or x["title"] + " (çeviri yok)"
            x["title_tr"] = title
            apply_confirm(x, seen)
            mid = M.tg_send(format_item(x, title), "levels", konu="haberler", dry=dry)
            ok = bool(mid) and ok
            if not mid:
                seen.pop(x.get("key"), None)   # failed send: forget it so the next run retries (no duplicates for the ones that went out)
            if mid and mid is not True and isinstance(seen.get(x.get("key")), dict) and str(mid).isdigit():
                seen[x["key"]]["message_id"] = str(mid)
            if mid and isinstance(seen.get(x.get("key")), dict):
                seen[x["key"]]["sent"] = 1
            if ok:
                track_unconfirmed(st, x, mid)
    if not seed and ok:
        check_followups(st, dry=dry)
    cut = time.time() - 3 * 86400
    st["seen"] = {k: v for k, v in seen.items() if seen_unix(v) > cut}
    M.save_json(sp, st)
    M.log(f"news sent={len(new)} seed={seed} followups={len(st.get('unconfirmed') or [])}", "news")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
