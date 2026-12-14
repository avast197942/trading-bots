#!/usr/bin/env python3
"""Offline tests for masa_news teyit labels and follow-ups. No network, no Telegram, no tokens printed."""
import json, os, sys, tempfile, time, unittest, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Never allow a real send even if the box has tokens in the environment.
_TOKEN_KEYS = (
    "TELEGRAM_BOT_TOKEN", "MAIN_TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
    "FUTBOL_TELEGRAM_BOT_TOKEN", "FUTBOL_TELEGRAM_CHAT_ID",
)
_SAVED_ENV = {k: os.environ.pop(k, None) for k in _TOKEN_KEYS}
os.environ["MASA_DRYRUN"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import masa_lib as M
import masa_news as N

# Unit tests of confirm_* / follow-ups should not write logs into the install folder.
_LOG_HOME = tempfile.mkdtemp()
M.HOME = _LOG_HOME


def tearDownModule():
    _restore_env()


def _restore_env():
    os.environ.pop("MASA_DRYRUN", None)
    for k, v in _SAVED_ENV.items():
        if v is not None:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)


class Teyit(unittest.TestCase):
    def _seen(self, *pairs):
        now = M.now().isoformat()
        return {str(i): {"title": t, "norm": N.normalize_title(t), "source": src, "ts": now, "t": int(time.time())}
                for i, (src, t) in enumerate(pairs)}

    def test_two_outlets(self):
        seen = self._seen(("Bloomberg Markets", "Fed's Collins Says Additional Policy Tightening Is Appropriate"))
        it = {"title": "Fed's Collins: I would think some additional policy tightening is warranted soon",
              "source": "InvestingLive", "priority": True}
        N.apply_confirm(it, seen)
        self.assertEqual(it["confirm"][0], "teyitli")
        self.assertIn("teyitli (2 kaynak)", N.confirm_label(it))
        self.assertIn("✅", N.confirm_label(it))

    def test_same_outlet_not_counted(self):
        seen = self._seen(("CNBC Economy", "Gold hits record high as dollar slides"))
        it = {"title": "Gold hits record high as dollar slides", "source": "CNBC Top News", "priority": True}
        N.apply_confirm(it, seen)
        self.assertEqual(it["confirm"][0], "tek")
        self.assertIn("⚠️ teyitsiz (tek kaynak)", N.confirm_label(it))

    def test_fxstreet_same_publisher(self):
        seen = self._seen(("FXStreet", "Gold hits record high as dollar slides"))
        it = {"title": "Gold hits record high as dollar slides", "source": "FXStreet News", "priority": True}
        N.apply_confirm(it, seen)
        self.assertEqual(it["confirm"][0], "tek")

    def test_official(self):
        it = {"title": "Federal Reserve issues FOMC statement", "source": "Federal Reserve", "priority": False}
        N.apply_confirm(it, {})
        self.assertEqual(it["confirm"][0], "resmi")
        self.assertIn("🏛 resmi kaynak", N.confirm_label(it))

    def test_single_nonpriority_teyitsiz(self):
        it = {"title": "Something niche about gold prices today", "source": "FXStreet", "priority": False}
        N.apply_confirm(it, {})
        self.assertEqual(it["confirm"][0], "tek")
        self.assertIn("⚠️ teyitsiz (tek kaynak)", N.confirm_label(it))

    def test_rumor_wording_even_if_two_outlets(self):
        seen = self._seen(("Bloomberg Markets", "Gold headed for record, sources say, as dollar slides"))
        it = {"title": "Gold headed for record, sources say, as dollar slides", "source": "InvestingLive", "priority": True}
        N.apply_confirm(it, seen)
        self.assertEqual(it["confirm"][0], "teyitli")  # outlets still count
        self.assertIn("⚠️ teyitsiz (söylenti)", N.confirm_label(it))

    def test_rumor_tr(self):
        for title in (
            "Fed faiz indirecek iddiası piyasayı karıştırdı",
            "Kaynaklara göre ECB faiz indirecek",
            "Gold rises, reportedly, after CPI miss",
        ):
            it = {"title": title, "source": "FXStreet", "priority": True}
            N.apply_confirm(it, {})
            self.assertTrue(it["rumor"], msg=title)
            self.assertIn("söylenti", N.confirm_label(it), msg=title)

    def test_rumor_in_turkish_translation(self):
        it = {"title": "Gold outlook after the Fed", "title_tr": "Fed sonrası altın görünümü, kaynaklara göre zayıf",
              "source": "FXStreet", "priority": False}
        N.apply_confirm(it, {})
        self.assertTrue(it["rumor"])
        self.assertIn("söylenti", N.confirm_label(it))

    def test_old_int_seen_ignored_for_confirm_but_compatible(self):
        seen = {"https://old/link": int(time.time())}
        it = {"title": "Gold hits record high as dollar slides", "source": "InvestingLive", "priority": True}
        N.apply_confirm(it, seen)
        self.assertEqual(it["confirm"][0], "tek")
        self.assertGreater(N.seen_unix(seen["https://old/link"]), time.time() - 10)

    def test_seen_unix_dict(self):
        rec = N.seen_rec("Gold hits record high as dollar slides", "CNBC Top News")
        self.assertIsInstance(rec, dict)
        self.assertGreater(N.seen_unix(rec), time.time() - 10)
        self.assertLessEqual(N.seen_unix({"ts": "not-a-date"}), 0)
        cut = time.time() - 3 * 86400
        mixed = {
            "old": 1,
            "recent_int": int(time.time()),
            "recent_dict": rec,
            "stale": {"t": int(time.time()) - 10 * 86400, "title": "x", "source": "y", "ts": "2010-01-01T00:00:00+00:00"},
        }
        kept = {k: v for k, v in mixed.items() if N.seen_unix(v) > cut}
        self.assertIn("recent_int", kept)
        self.assertIn("recent_dict", kept)
        self.assertNotIn("old", kept)
        self.assertNotIn("stale", kept)

    def test_format_lines(self):
        teyitli = {"title": "Fed's Collins Says Additional Policy Tightening Is Appropriate",
                   "source": "InvestingLive", "src": "InvestingLive", "tags": ["XAU"], "prio": True,
                   "link": "https://example.com/a", "confirm": ["teyitli", 2], "rumor": False}
        resmi = {"title": "FOMC statement", "source": "Federal Reserve", "src": "Federal Reserve",
                 "tags": ["EURUSD"], "prio": False, "link": "https://example.com/b",
                 "confirm": ["resmi", 1], "rumor": False}
        tek = {"title": "Gold dips", "source": "FXStreet", "src": "FXStreet", "tags": ["XAU"],
               "prio": True, "link": "https://example.com/c", "confirm": ["tek", 1], "rumor": False}
        soy = {"title": "Gold, sources say, dips", "source": "FXStreet", "src": "FXStreet", "tags": ["XAU"],
               "prio": False, "link": "https://example.com/d", "confirm": ["teyitli", 2], "rumor": True}
        self.assertIn("🔴 [XAU] Altın ✅ teyitli (2 kaynak)", N.format_item(teyitli, "Altın"))
        self.assertIn("📰 [EURUSD] FOMC 🏛 resmi kaynak", N.format_item(resmi, "FOMC"))
        self.assertIn("🔴 [XAU] Altın ⚠️ teyitsiz (tek kaynak)", N.format_item(tek, "Altın"))
        self.assertIn("⚠️ teyitsiz (söylenti)", N.format_item(soy, "Altın"))

    def test_official_not_downgraded_by_rumor_word(self):
        it = {"title": "Federal Reserve issues FOMC statement, sources say later",
              "source": "Federal Reserve", "priority": False}
        N.apply_confirm(it, {})
        self.assertEqual(it["confirm"][0], "resmi")
        self.assertIn("🏛 resmi kaynak", N.confirm_label(it))


class Followup(unittest.TestCase):
    def test_reply_when_confirmed(self):
        sent = []
        st = {"seen": {}, "unconfirmed": []}
        b = {"title": "Fed's Collins: I would think some additional policy tightening is warranted soon",
             "source": "InvestingLive", "priority": True, "title_tr": "Collins ek sıkılaştırma istedi",
             "confirm": ["tek", 1]}
        N.track_unconfirmed(st, b, "20510")
        self.assertEqual(N.check_followups(st, dry=True, send=lambda text, reply_to=None: sent.append((text, reply_to)) or "999"), 0)
        self.assertEqual(len(st["unconfirmed"]), 1)
        t2 = "Fed's Collins Says Additional Policy Tightening Is Appropriate"
        st["seen"] = {"a": {"title": t2, "norm": N.normalize_title(t2), "source": "Bloomberg Markets",
                            "ts": M.now().isoformat(), "t": int(time.time())}}
        self.assertEqual(N.check_followups(st, dry=True, send=lambda text, reply_to=None: sent.append((text, reply_to)) or "999"), 1)
        self.assertEqual(sent[0][1], "20510")
        self.assertIn("Teyit edildi (2 kaynak): Bloomberg Markets", sent[0][0])
        self.assertEqual(st["unconfirmed"], [])

    def test_expired_dropped(self):
        st = {"seen": {}, "unconfirmed": [{
            "title": "Old story about gold record highs", "source": "FXStreet", "title_tr": "x",
            "message_id": "1", "posted_ts": (M.now() - timedelta(hours=25)).isoformat(),
        }]}
        sent = []
        self.assertEqual(N.check_followups(st, send=lambda text, reply_to=None: sent.append(1) or "1"), 0)
        self.assertEqual(st["unconfirmed"], [])
        self.assertEqual(sent, [])

    def test_no_track_nonpriority(self):
        st = {}
        N.track_unconfirmed(st, {"title": "n", "source": "S", "priority": False, "confirm": ["tek", 1]}, "1")
        self.assertEqual(st.get("unconfirmed", []), [])


class DryRun(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.old_home, self.old_state = M.HOME, M.STATE_DIR
        M.HOME = self.td
        M.STATE_DIR = os.path.join(self.td, "state")
        os.makedirs(M.STATE_DIR, exist_ok=True)
        Path(self.td, "feeds.txt").write_text("InvestingLive | http://example.invalid/feed\n", encoding="utf-8")
        Path(self.td, "keywords.txt").write_text(
            "[include]\ngold|XAU\nfed|XAU\n[exclude]\n[priority]\nfed\ncollins\n", encoding="utf-8")
        self.calls = []
        self.real_urlopen = urllib.request.urlopen
        def boom(*a, **k):
            raise AssertionError("network should not be called in offline tests")
        urllib.request.urlopen = boom
        self.real_fetch = N.fetch
        self.real_tr = N.translate
        self.real_tg = M.tg_send
        now = datetime.now(timezone.utc)
        N.fetch = lambda url: self.calls.append(("fetch", url)) or [
            {"title": "Fed's Collins Says Additional Policy Tightening Is Appropriate",
             "link": "https://example.com/a", "dt": now},
            {"title": "Gold hits record high as dollar slides",
             "link": "https://example.com/b", "dt": now},
        ]
        N.translate = lambda titles: self.calls.append(("translate", list(titles))) or {
            0: "Collins ek politika sıkılaştırmasının uygun olduğunu söyledi",
            1: "Dolar gerilerken altın rekor kırdı",
        }

    def tearDown(self):
        urllib.request.urlopen = self.real_urlopen
        N.fetch = self.real_fetch
        N.translate = self.real_tr
        M.tg_send = self.real_tg
        M.HOME, M.STATE_DIR = self.old_home, self.old_state

    def test_dry_run_labels_and_no_network(self):
        sent = []
        def fake_send(text, which, dry=None, photo=None, reply_to=None):
            sent.append({"text": text, "which": which, "dry": dry, "reply_to": reply_to})
            self.assertEqual(which, "main")
            self.assertTrue(dry)
            return True
        M.tg_send = fake_send
        rc = N.main(["--always", "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(sent), 2)
        self.assertTrue(any("⚠️ teyitsiz (tek kaynak)" in s["text"] for s in sent))
        # second run: same links already seen, no duplicate sends
        sent.clear()
        rc = N.main(["--always", "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertEqual(sent, [])
        st = json.loads(Path(M.STATE_DIR, "news.dry.json").read_text(encoding="utf-8"))
        self.assertTrue(st["seen"])
        self.assertTrue(all(isinstance(v, dict) for v in st["seen"].values()))

    def test_same_batch_two_outlets_teyitli(self):
        now = datetime.now(timezone.utc)
        def fetch2(url):
            name = "InvestingLive" if "investing" in url else "CNBC Top News"
            title = "Fed's Collins Says Additional Policy Tightening Is Appropriate"
            return [{"title": title, "link": f"https://example.com/{name}", "dt": now}]
        Path(self.td, "feeds.txt").write_text(
            "InvestingLive | http://example.invalid/investing\nCNBC Top News | http://example.invalid/cnbc\n",
            encoding="utf-8")
        N.fetch = fetch2
        sent = []
        M.tg_send = lambda text, which, dry=None, photo=None, reply_to=None: sent.append(text) or True
        self.assertEqual(N.main(["--always", "--dry-run"]), 0)
        self.assertEqual(len(sent), 2)
        self.assertTrue(all("✅ teyitli (2 kaynak)" in t for t in sent))

    def test_followup_in_main_replies(self):
        # First run: single-source priority story, remember unconfirmed with a numeric mid
        sent = []
        def send1(text, which, dry=None, photo=None, reply_to=None):
            sent.append({"text": text, "reply_to": reply_to})
            return "20510"
        M.tg_send = send1
        self.assertEqual(N.main(["--always", "--dry-run"]), 0)
        st = json.loads(Path(M.STATE_DIR, "news.dry.json").read_text(encoding="utf-8"))
        self.assertTrue(st.get("unconfirmed"))
        # Pretend a second outlet arrived in seen (as a later fetch would store it)
        t2 = "Fed's Collins Says Additional Policy Tightening Is Appropriate"
        # Add a confirming outlet that is not a new send (already-seen key on next run
        # would skip). Directly insert into state, then run main with empty new items.
        st["seen"]["https://example.com/other"] = {
            "title": t2, "norm": N.normalize_title(t2), "source": "Bloomberg Markets",
            "ts": M.now().isoformat(), "t": int(time.time()),
        }
        Path(M.STATE_DIR, "news.dry.json").write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        N.fetch = lambda url: []
        sent.clear()
        def send2(text, which, dry=None, photo=None, reply_to=None):
            sent.append({"text": text, "reply_to": reply_to, "which": which, "dry": dry})
            return "999"
        M.tg_send = send2
        self.assertEqual(N.main(["--always", "--dry-run"]), 0)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["reply_to"], "20510")
        self.assertEqual(sent[0]["which"], "main")
        self.assertIn("Teyit edildi (2 kaynak): Bloomberg Markets", sent[0]["text"])
        st2 = json.loads(Path(M.STATE_DIR, "news.dry.json").read_text(encoding="utf-8"))
        self.assertEqual(st2.get("unconfirmed"), [])

    def test_legacy_int_state_no_resend(self):
        key = "https://example.com/a"
        M.save_json(os.path.join(M.STATE_DIR, "news.dry.json"), {"seen": {key: int(time.time()), "https://example.com/b": int(time.time())}})
        sent = []
        M.tg_send = lambda *a, **k: sent.append(1) or True
        self.assertEqual(N.main(["--always", "--dry-run"]), 0)
        self.assertEqual(sent, [])

    def test_tg_send_dry_never_hits_network_and_shows_reply_to(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = M.tg_send("deneme haber", "main", dry=True, reply_to="20510")
        self.assertTrue(r)
        out = buf.getvalue()
        self.assertIn("reply_to=20510", out)
        self.assertIn("deneme haber", out)
        self.assertFalse(__import__("re").search(r"bot\d{6,12}:[A-Za-z0-9_-]{20,}", out))


class TgSendHelper(unittest.TestCase):
    def test_reply_to_payload_and_message_id_no_real_send(self):
        captured = {}
        class Resp:
            def read(self):
                return json.dumps({"ok": True, "result": {"message_id": 777}}).encode()
        def fake_urlopen(req, timeout=30):
            captured["url"] = req.full_url
            captured["data"] = req.data
            return Resp()
        real = urllib.request.urlopen
        # Temporarily set a fake token; never print it. Restore immediately.
        os.environ["MAIN_TELEGRAM_BOT_TOKEN"] = "0000000000:FAKESECRET_k1l2m3n4o5p6q7r8s9t0"
        os.environ.pop("MASA_DRYRUN", None)
        urllib.request.urlopen = fake_urlopen
        try:
            mid = M.tg_send("merhaba", "main", dry=False, reply_to="20510")
            self.assertEqual(mid, "777")
            from urllib.parse import parse_qs
            body = parse_qs(captured["data"].decode())
            self.assertEqual(body["reply_to_message_id"], ["20510"])
            self.assertEqual(body["chat_id"], ["-1002497758371"])
            # URL contains the fake token; do not print captured url in assertions
            self.assertIn("/sendMessage", captured["url"])
            self.assertTrue(captured["url"].endswith("/sendMessage"))
        finally:
            urllib.request.urlopen = real
            os.environ.pop("MAIN_TELEGRAM_BOT_TOKEN", None)
            os.environ["MASA_DRYRUN"] = "1"


if __name__ == "__main__":
    try:
        r = unittest.main(verbosity=2, exit=False)
        ok = r.result.wasSuccessful()
    finally:
        _restore_env()
    sys.exit(0 if ok else 1)
