"""#72: swap an ingredient this time. Nutrients per 100 g from Open Food Facts (a fake one here), and an eaten meal
with a swap counts the changed nutrients."""
import http.server
import json
import threading
import urllib.parse

try:
    from .harness import ServerTestCase
except ImportError:
    from harness import ServerTestCase

PRODUCTS = {
    "4056489123456": {"code": "4056489123456", "product_name": "Rinderhackfleisch 5 % Fett", "brands": "Metzgerfrisch,Lidl",
                      "nutriments": {"energy-kcal_100g": 125, "proteins_100g": 21, "carbohydrates_100g": 0.5, "fat_100g": 4.5}},
    "1111111111111": {"code": "1111111111111", "product_name": "Rinderhack", "brands": "",
                      "nutriments": {"energy-kcal_100g": 250, "proteins_100g": 18, "carbohydrates_100g": 0, "fat_100g": 20}},
    "2222222222222": {"code": "2222222222222", "product_name": "Ohne Werte", "nutriments": {}},
}


class FakeOFF:
    def __init__(self):
        self.queries = []
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                u = urllib.parse.urlsplit(self.path)
                q = urllib.parse.parse_qs(u.query)
                fake.queries.append((u.path, q, self.headers.get("User-Agent")))
                if u.path == "/cgi/search.pl":
                    term = q.get("search_terms", [""])[0].lower()
                    body = {"products": [p for p in PRODUCTS.values() if term.split()[0] in p["product_name"].lower()]}
                else:
                    code = u.path.rsplit("/", 1)[-1].removesuffix(".json")
                    body = {"status": 1, "product": PRODUCTS[code]} if code in PRODUCTS else {"status": 0}
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


OFF = FakeOFF()


class SwapTest(ServerTestCase):
    SERVER_ENV = {"KOMBUESE_FOODFACTS_URL": OFF.url, "KOMBUESE_ALLOW_PRIVATE_URLS": "true"}

    def test_search_and_barcode(self):
        l = self.ok(self.admin.get("/api/naehrwerte/suche?q=Rinderhack"))
        self.assertEqual([p["name"] for p in l], ["Rinderhackfleisch 5 % Fett", "Rinderhack"])
        self.assertEqual(l[0]["marke"], "Metzgerfrisch")
        self.assertEqual(l[0]["pro100"], {"kcal": 125.0, "protein": 21.0, "kh": 0.5, "fett": 4.5})
        self.assertTrue(OFF.queries[-1][2].startswith("Kombuese"))
        p = self.ok(self.admin.get("/api/naehrwerte/barcode/4056489123456"))
        self.assertEqual((p["code"], p["pro100"]["kcal"]), ("4056489123456", 125.0))
        self.assertEqual(self.admin.get("/api/naehrwerte/barcode/2222222222222").status, 404)  # no nutrients
        self.assertEqual(self.admin.get("/api/naehrwerte/barcode/9999999999999").status, 404)
        self.assertEqual(self.admin.get("/api/naehrwerte/suche?q=x").status, 400)
        self.assertEqual(self.server.client().get("/api/naehrwerte/suche?q=Rinderhack").status, 401)

    def test_eaten_with_swap(self):
        slug = self.ok(self.admin.post("/api/rezepte", {"name": "Hack-Pfanne", "portionen": 4, "zutaten_text": "500 g Rinderhack\n1 Zwiebel",
                                                        "naehrwerte": {"kcal": 600, "protein": 35, "kh": 20, "fett": 40}}))["slug"]
        # 500 g: 250 → 125 kcal per 100 g = −625 kcal in the recipe, −156.25 per serving
        swap = {"von": "Rinderhack", "nach": "Rinderhackfleisch 5 % Fett (Metzgerfrisch)",
                "delta": {"kcal": -156.25, "protein": 3.75, "kh": 0.625, "fett": -19.375}}
        r = self.ok(self.admin.post("/api/gegessen", {"slug": slug, "portionen": 1, "tausch": [swap]}))
        self.assertAlmostEqual(r["kcal"], 443.75, delta=0.5)
        self.assertAlmostEqual(r["fett"], 20.625, delta=0.5)
        self.assertIn("Rinderhack → Rinderhackfleisch 5 % Fett", r["name"])
        # without a swap: as before; nonsense in tausch is ignored, nutrients never go below 0
        r = self.ok(self.admin.post("/api/gegessen", {"slug": slug, "portionen": 2, "tausch": [{"delta": {"kcal": -99999}}, "x"]}))
        self.assertEqual(r["kcal"], 0)
        self.assertEqual(r["name"], "Hack-Pfanne (2 Portionen)")
