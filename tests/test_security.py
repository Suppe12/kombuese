"""Regression tests for the findings of the security review before the open-source release (docs/security.md).

HTTP only, like the other tests; the DNS rebinding check of netsafe.py is in test_netsafe.py (needs a fake resolver).
"""
import json
import socket
import time
import urllib.parse

from harness import ADMIN, ServerTestCase


def raw_request(port, data, timeout=10):
    """Send bytes as they are (http.client refuses odd headers) → first bytes of the answer, b"" when closed."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        if data:
            s.sendall(data)
        try:
            return s.recv(4096)
        except socket.timeout:
            return None


class SecurityTest(ServerTestCase):

    def test_print_page_does_not_reflect_lang(self):
        """/rezept/<slug>/druck?lang= went unescaped into <html lang="…">: reflected XSS for anyone signed in."""
        slug = self.recipe("Reflektiert", zutaten_text="1 Ei", schritte_text="Kochen")
        evil = '"><script>alert(1)</script>'
        r = self.ok(self.admin.get(f"/rezept/{slug}/druck?lang={urllib.parse.quote(evil)}"))
        self.assertNotIn("<script>alert(1)", r.text)
        self.assertIn('<html lang="de">', r.text)
        self.assertIn('<html lang="en">', self.ok(self.admin.get(f"/rezept/{slug}/druck?lang=en")).text)

    def test_card_numbers_are_numbers(self):
        """kcal and minutes of a card went as text into INTEGER columns and from there unescaped into the swipe stack."""
        evil = "<img src=x onerror=alert(1)>"
        d = self.ok(self.admin.post("/api/cards", [
            {"url": "https://example.org/sec-1", "title": "Karte 1", "kcal": evil, "minutes": evil},
            {"url": "https://example.org/sec-2", "title": "Karte 2", "kcal": "450", "minutes": 35.0}]))
        cards = {c["id"]: c for c in self.ok(self.admin.get("/api/stack?limit=100"))}
        bad, good = cards[d["added"][0]], cards[d["added"][1]]
        self.assertIsNone(bad["kcal"])
        self.assertIsNone(bad["minutes"])
        self.assertEqual((good["kcal"], good["minutes"]), (450, 35))
        self.assertNotIn("onerror", self.admin.get("/api/stack?limit=100").text)

    def test_mealie_slug_must_be_a_slug(self):
        """The slug of an imported card goes into an onclick of the app; an AI run on a hostile page could set any text."""
        cid = self.ok(self.admin.post("/api/cards", {"url": "https://example.org/sec-3", "title": "Karte 3"}))["added"][0]
        self.assertEqual(self.admin.post(f"/api/cards/{cid}/mealie", {"slug": "x');alert(1);//"}).status, 400)
        self.ok(self.admin.post(f"/api/cards/{cid}/mealie", {"slug": "karte-3"}))

    def test_security_headers(self):
        for path in ("/", "/api/me", "/login"):
            r = self.admin.get(path)
            self.assertEqual(r.header("x-content-type-options"), "nosniff", path)
            self.assertEqual(r.header("referrer-policy"), "same-origin", path)
            self.assertIn("frame-ancestors 'self'", r.header("content-security-policy") or "", path)
            self.assertEqual(r.header("x-frame-options"), "SAMEORIGIN", path)
        # the public recipe page keeps its own, stricter policy
        slug = self.recipe("Geteilt sicher", zutaten_text="1 Ei", schritte_text="Kochen")
        url = self.ok(self.admin.post(f"/api/rezepte/{slug}/teilen"))["link"]["url"]
        r = self.ok(self.server.client().get(urllib.parse.urlsplit(url).path))
        self.assertIn("default-src 'none'", r.header("content-security-policy"))
        self.assertEqual(r.header("referrer-policy"), "no-referrer")

    def test_negative_content_length_refused(self):
        """Content-Length: -1 made the handler read until the client closed the connection."""
        t = time.time()
        answer = raw_request(self.server.port, b"POST /auth/login HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                                               b"X-Kombuese: 1\r\nContent-Length: -1\r\n\r\n{}")
        self.assertTrue(answer and answer.startswith(b"HTTP/1.0 400"), answer)
        self.assertLess(time.time() - t, 5)

    def test_auth_posts_only_from_the_app(self):
        """Login CSRF: a text/plain POST from another site (no preflight) could sign the victim in to the attacker's account."""
        body = json.dumps({"username": "admin", "password": "admin-passwort-123"}).encode()
        c = self.server.client(app_header=False)
        r = c.request("POST", "/auth/login", raw=body, content_type="text/plain")
        self.assertEqual(r.status, 403)
        self.assertFalse(r.set_cookies)
        self.assertEqual(c.request("POST", "/auth/logout", raw=b"", content_type="text/plain").status, 403)
        self.ok(self.server.client(app_header=False).post("/auth/login", {"username": "admin", "password": "admin-passwort-123"}))

    def test_query_token_not_in_log(self):
        tok = self.token("calendar")["token"]
        self.ok(self.server.client().get(f"/kalender.ics?token={tok}"))
        log = self.server.log()
        self.assertNotIn(tok, log)
        self.assertIn("token=[redacted]", log)

    def test_password_change_signs_out_other_devices(self):
        phone, _ = self.member("zweigeraete", "erstes-passwort")
        laptop = self.server.client()
        laptop.login("zweigeraete", "erstes-passwort")
        self.ok(phone.post("/api/me/password", {"old": "erstes-passwort", "new": "zweites-passwort"}))
        self.ok(phone.get("/api/me"))
        self.assertEqual(laptop.get("/api/me").status, 401)

    def test_password_change_needs_a_session(self):
        # an API token knowing the old password must not change its creator's password
        api = self.server.client(token=self.token("api")["token"])
        r = api.post("/api/me/password", {"old": ADMIN[1], "new": "vom-token-gesetzt-123"})
        self.assertEqual(r.status, 403)
        self.server.client().login(*ADMIN)  # the old password still works

    def test_unknown_user_login_is_refused_like_wrong_password(self):
        r = self.server.client().post("/auth/login", {"username": "gibtsnicht", "password": "irgendwas-langes"})
        self.assertEqual(r.status, 403)
        self.assertIn(r.json()["error"], ("Benutzername oder Passwort falsch", "Wrong username or password"))  # household language


class SecondHouseholdTest(ServerTestCase):
    """Security review 2026-12-12: the admin of another household is not the operator of the installation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        d = cls.admin.post("/api/households", {"name": "Nachbarn"}).json()
        cls.other = cls.server.client()
        assert cls.other.post("/auth/invite", {"code": d["invite"]["code"], "username": "nachbarin", "password": "nachbar-passwort-1"}).status == 200

    def test_local_addresses_only_for_the_operator(self):
        """ntfy server, Whisper, AI base URL and SearXNG pointed into the operator's network (SSRF with the answer shown)."""
        local = "http://127.0.0.1:9/x"
        for path, body in (("/api/integrations/ntfy", {"server": local, "topic": "t"}), ("/api/video", {"whisper_url": local}),
                           ("/api/ai", {"provider": "openai", "model": "m", "base_url": local}), ("/api/ai", {"search_url": local})):
            r = self.other.post(path, body)
            self.assertEqual(r.status, 400, (path, r.text))
            self.assertIn("lokalen Netz" if "integrations" in path or "video" in path else "local network", r.json()["error"])
        # the operator's own household may use them (a local ntfy, Whisper or Ollama is common)
        self.ok(self.admin.post("/api/integrations/ntfy", {"server": local, "topic": "t"}))
        self.ok(self.admin.post("/api/video", {"whisper_url": local}))
        # and the operator may set them for the other household (⚙️ → Households → 🤖)
        hid = self.other.get("/api/me").json()["household"]["id"]
        self.ok(self.admin.post(f"/api/households/{hid}/ai", {"provider": "openai", "model": "m", "base_url": local}))

    def test_ytdlp_update_only_for_the_operator(self):
        r = self.other.post("/api/video/update", {"confirm": True})
        self.assertEqual(r.status, 403)


class InputTest(ServerTestCase):
    """Security review 2026-12-12: wrong JSON types were a 500 with the Python error, some dropped the connection."""

    def test_wrong_types_are_400(self):
        for path, body in (("/api/rezepte", [1, 2]), ("/api/plan", []), ("/api/geschmack", "x"), ("/api/members/1", {"dislikes": 5}),
                           ("/api/plan", {"datum": "2026-12-15", "typ": "dinner", "titel": "x", "scale": "inf"})):
            r = self.admin.post(path, body)
            self.assertEqual(r.status, 400, (path, body, r.text))
        r = self.admin.request("POST", "/api/einkauf/neu", raw=b"{kaputt", content_type="application/json")
        self.assertEqual((r.status, r.json()["error"]), (400, "Ungültiges JSON"))

    def test_recipe_fields_of_the_wrong_type_are_left_out(self):
        d = self.ok(self.admin.post("/api/rezepte", {"name": "Typen", "notizen": "nur Text", "zeiten": "1h", "naehrwerte": [1],
                                                     "zutaten": [1, "200 g Mehl"], "schritte": [5, "Rühren"], "tags": "schnell"}))
        r = self.ok(self.admin.get("/api/rezepte/" + d["slug"]))
        self.assertEqual([z["name"] for z in r["zutaten"]], ["Mehl"])
        self.assertEqual([x["text"] for x in r["schritte"]], ["Rühren"])
        self.assertEqual(r["notizen"][0]["text"], "nur Text")

    def test_line_break_in_an_ingredient_is_quick(self):
        """CodeQL 2026-12-30: with a line break in it, a long line of digits kept the server busy for minutes."""
        line = "1" * 20000 + " " * 20000 + "1" * 20000 + "a\nx"
        t = time.monotonic()
        self.admin.post("/api/rezepte", {"name": "Lange Zeile", "zutaten": [line]})
        self.assertLess(time.monotonic() - t, 5)
        d = self.ok(self.admin.post("/api/rezepte", {"name": "Umbruch", "zutaten": ["200 g Mehl\ngesiebt"]}))
        z = self.ok(self.admin.get("/api/rezepte/" + d["slug"]))["zutaten"][0]
        self.assertEqual((z["menge"], z["einheit"]), (200, "g"))

    def test_nan_never_reaches_the_app(self):
        """portionen "nan" was stored as NaN; the recipe list then was no valid JSON and the app showed no recipes."""
        self.ok(self.admin.post("/api/rezepte", {"name": "Keine Zahl", "portionen": "nan", "naehrwerte": {"kcal": "inf"}}))
        r = self.admin.get("/api/rezepte")
        json.loads(r.text, parse_constant=lambda c: self.fail("not JSON: " + c))

    def test_cards_with_wrong_types(self):
        d = self.ok(self.admin.post("/api/cards", [{"url": "https://example.org/typ", "title": "Typen", "tags": {"a": 1}, "ingredients": "x",
                                                    "description": 5}, {"url": 5, "title": "keine URL"}]))
        self.assertEqual(len(d["added"]), 1)
        card = next(c for c in self.ok(self.admin.get("/api/stack")) if c["url"] == "https://example.org/typ")
        self.assertEqual((card["tags"], card["ingredients"], card["description"]), ([], [], "5"))
        self.assertEqual(self.admin.post("/api/cards", [1, 2]).status, 400)

    def test_query_token_only_for_the_calendar(self):
        """?token= worked on every route; tokens in URLs end up in histories and proxy logs."""
        tok = self.token("api")["token"]
        anon = self.server.client()
        self.assertEqual(anon.get("/api/rezepte?token=" + tok).status, 401)
        self.ok(self.server.client(token=tok).get("/api/rezepte"))
        self.ok(anon.get("/kalender.ics?token=" + tok))


class SlowClientTest(ServerTestCase):
    """A connection that sends nothing is dropped after KOMBUESE_SOCKET_TIMEOUT seconds (it held a thread forever)."""
    SETUP_ADMIN = False
    SERVER_ENV = {"KOMBUESE_SOCKET_TIMEOUT": "2"}

    def test_silent_connection_closed(self):
        t = time.time()
        answer = raw_request(self.server.port, b"", timeout=15)
        self.assertEqual(answer, b"")  # closed by the server, not by our timeout (None)
        self.assertLess(time.time() - t, 10)

    def test_slow_request_line_closed(self):
        answer = raw_request(self.server.port, b"GET /api/vers", timeout=15)
        self.assertEqual(answer, b"")
