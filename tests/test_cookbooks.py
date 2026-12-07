"""Cookbooks: collections of recipes, rights (owner and admins change them), and the PDF with contents and page numbers."""
import http.server
import json
import re
import threading
import unittest
import urllib.request

try:
    from .harness import ServerTestCase
except ImportError:
    from harness import ServerTestCase


class FakeGotenberg:
    """Stands in for Gotenberg: loads the page it is given (with the internal key, like Chromium) and answers with a
    'PDF' that has two pages for recipes named „Lang …“, one page otherwise, and as many as the book has sheets."""

    def __init__(self):
        self.loaded = []
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                fields = dict(re.findall(r'name="([^"]+)"\r\n\r\n(.*?)\r\n--', body, re.S))
                headers = json.loads(fields.get("extraHttpHeaders") or "{}")
                req = urllib.request.Request(fields["url"], headers=headers)
                with urllib.request.urlopen(req, timeout=10) as r:
                    page = r.read().decode()
                fake.loaded.append((fields["url"], page))
                sheets = page.count('class="blatt"')
                n = 2 if re.search(r"<h1 class=\"serif\">Lang", page) and sheets == 1 else max(1, sheets + page.count('class="deckel'))
                out = b"%PDF-1.4\n" + b"<< /Type /Pages /Count 9 >>\n" + b"<< /Type /Page >>\n" * n
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class CookbookTest(ServerTestCase):

    @classmethod
    def setUpClass(cls):
        cls.pdf = FakeGotenberg()
        cls.SERVER_ENV = {"KOMBUESE_GOTENBERG_URL": cls.pdf.url}
        super().setUpClass()
        cls.addClassCleanup(cls.pdf.close)

    def test_collections_and_rights(self):
        a = self.recipe("Kürbissuppe", zutaten_text="1 Kürbis", schritte_text="Kochen")
        b = self.recipe("Apfelkuchen", zutaten_text="3 Äpfel", schritte_text="Backen")
        book = self.ok(self.admin.post("/api/kochbuecher", {"name": "  Herbst  ", "untertitel": "Was warm macht"}))
        self.assertEqual((book["name"], book["anzahl"], book["darf"]), ("Herbst", 0, True))
        other = self.ok(self.admin.post("/api/kochbuecher", {"name": "Familie"}))
        for bid in (book["id"], other["id"]):  # one recipe in two books
            self.ok(self.admin.post(f"/api/kochbuecher/{bid}/rezepte", {"slug": a}))
        self.ok(self.admin.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": b}))
        self.ok(self.admin.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": b}))  # twice = once
        got = self.ok(self.admin.get(f"/api/kochbuecher/{book['id']}"))
        self.assertEqual([r["slug"] for r in got["rezepte"]], [a, b])
        got = self.ok(self.admin.post(f"/api/kochbuecher/{book['id']}", {"reihenfolge": [b]}))
        self.assertEqual(got["slugs"], [b, a], "order changed, the forgotten recipe stays at the end")
        listed = {x["name"]: x for x in self.ok(self.admin.get("/api/kochbuecher"))}
        self.assertEqual(listed["Familie"]["slugs"], [a])
        self.assertEqual(self.admin.post("/api/kochbuecher", {"name": " "}).status, 400)

        # a member sees every book, changes only their own
        member, mid = self.member()
        seen = {x["name"]: x for x in self.ok(member.get("/api/kochbuecher"))}
        self.assertFalse(seen["Herbst"]["darf"])
        self.assertEqual(member.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": a, "drin": False}).status, 403)
        self.assertEqual(member.post(f"/api/kochbuecher/{book['id']}", {"name": "Meins"}).status, 403)
        self.assertEqual(member.post(f"/api/kochbuecher/{book['id']}/weg", {}).status, 403)
        own = self.ok(member.post("/api/kochbuecher", {"name": "Mein Buch"}))
        self.assertTrue(own["darf"])
        self.ok(member.post(f"/api/kochbuecher/{own['id']}/rezepte", {"slug": b}))
        self.assertEqual(self.ok(member.get(f"/api/kochbuecher/{own['id']}"))["owner"], mid)
        # admins change any book
        self.ok(self.admin.post(f"/api/kochbuecher/{own['id']}", {"name": "Umbenannt"}))
        self.ok(self.admin.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": a, "drin": False}))
        self.assertEqual(self.ok(self.admin.get(f"/api/kochbuecher/{book['id']}"))["slugs"], [b])
        self.ok(self.admin.post(f"/api/kochbuecher/{other['id']}/weg", {}))
        self.assertEqual(self.admin.get(f"/api/kochbuecher/{other['id']}").status, 404)
        self.assertEqual(self.admin.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": "gibt-es-nicht"}).status, 404)

    def test_pdf_has_contents_with_page_numbers(self):
        slugs = [self.recipe(n, zutaten_text="1 Ei", schritte_text="Kochen") for n in ("Erstes Gericht", "Lang und ausführlich", "Drittes Gericht")]
        book = self.ok(self.admin.post("/api/kochbuecher", {"name": "Unser \"Buch\" </style>", "untertitel": "Für alle"}))
        empty = self.admin.get(f"/kochbuch/{book['id']}.pdf")
        self.assertEqual(empty.status, 400, "no recipes, no PDF")
        for s in slugs:
            self.ok(self.admin.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": s}))
        self.pdf.loaded.clear()
        r = self.admin.get(f"/kochbuch/{book['id']}.pdf")
        self.assertEqual(r.status, 200, r)
        self.assertEqual(r.header("content-type"), "application/pdf")
        urls = [u for u, _ in self.pdf.loaded]
        self.assertEqual(sum("/rezept/" in u for u in urls), 3, "every recipe measured once")
        page = self.pdf.loaded[-1][1]
        self.assertIn(f"/kochbuch/{book['id']}/druck", urls[-1])
        # cover = page 1, contents = page 2, recipes start at 3; the second one has two pages
        nums = re.findall(r'<span class="name serif">([^<]+)</span><span class="s">(\d*)</span>', page)
        self.assertEqual(nums, [("Erstes Gericht", "3"), ("Lang und ausführlich", "4"), ("Drittes Gericht", "6")])
        self.assertEqual(page.count('class="blatt"'), 3)
        self.assertIn("Für alle", page)
        self.assertNotIn("</style> ", page.split("<body>")[0].split("@page deckel")[0][-400:], "the name cannot end the style block")
        self.assertIn("&lt;/style&gt;", page)
        # the second export measures nothing again
        self.pdf.loaded.clear()
        self.ok(self.admin.get(f"/kochbuch/{book['id']}.pdf"))
        self.assertEqual([u for u, _ in self.pdf.loaded if "/rezept/" in u], [])
        # Gotenberg's key opens the book page, nothing else
        member, _ = self.member()
        self.assertEqual(member.get(f"/kochbuch/{book['id']}.pdf").status, 200, "the household sees every book")


    def test_short_lived_pdf_link(self):
        slug = self.recipe("Linkgericht", zutaten_text="1 Ei", schritte_text="Kochen")
        book = self.ok(self.admin.post("/api/kochbuecher", {"name": "Linkbuch"}))
        self.ok(self.admin.post(f"/api/kochbuecher/{book['id']}/rezepte", {"slug": slug}))
        guest = self.server.client(app_header=False)
        for path in (f"/rezept/{slug}.pdf?portionen=3&lang=en", f"/kochbuch/{book['id']}.pdf?lang=de"):
            url = self.ok(self.admin.post("/api/pdf-link", {"pfad": path}))["url"]
            self.assertTrue(url.startswith(path.split("?")[0] + "?") and "&sig=" in url, url)
            r = guest.get(url)
            self.assertEqual((r.status, r.header("content-type")), (200, "application/pdf"), r)
            # changed or misused: back to the login, which then leads to the PDF
            for bad in (url.replace("lang=", "lang=x"), url[:-1] + ("0" if url[-1] != "0" else "1"), url.split("&sig=")[0]):
                r = guest.get(bad)
                self.assertEqual(r.status, 302, bad)
                self.assertTrue(r.header("location").startswith("/login?next=%2F"), r.header("location"))
        url = self.ok(self.admin.post("/api/pdf-link", {"pfad": f"/rezept/{slug}.pdf"}))["url"]
        sig = url.split("?", 1)[1]
        for other in (f"/rezept/{slug}/druck?{sig}", f"/api/rezepte?{sig}", f"/api/rezepte/{slug}?{sig}", f"/kochbuch/{book['id']}/druck?{sig}"):
            self.assertIn(guest.get(other).status, (302, 401), other)
        self.assertEqual(self.admin.post("/api/pdf-link", {"pfad": "/api/rezepte"}).status, 400)

    def test_login_leads_back(self):
        guest = self.server.client(app_header=False)
        r = guest.get("/rezept/irgendwas/druck?portionen=2")
        self.assertEqual(r.header("location"), "/login?next=%2Frezept%2Firgendwas%2Fdruck%3Fportionen%3D2")
        self.assertEqual(guest.get("/").header("location"), "/login")


if __name__ == "__main__":
    unittest.main()
