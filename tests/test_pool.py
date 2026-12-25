"""Recipe pool (#71): households of one installation get web recipes other households liked, before the AI searches."""
import time

from harness import ServerTestCase

LENTILS = "https://example.org/linsen-dal"
MUSHROOMS = "https://example.org/pilzpfanne"
NOPED = "https://example.org/kohlauflauf"


def card(url, title, zutaten, meal="haupt"):
    return {"url": url, "title": title, "description": f"{title} aus dem Netz", "reason": "Passt zu euren Mittagen im Büro",
            "tags": ["vegetarisch"], "minutes": 30, "servings": "4", "kcal": 450, "ingredients": ["200 g " + zutaten[0], "1 Zwiebel", "Salz"],
            "meal": meal, "zutaten": zutaten}


class PoolTest(ServerTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        assert cls.admin.post("/api/household", {"language": "de"}).status == 200
        cls.nb = cls.join("Nachbarn", "nachbarin", "de")
        cls.en = cls.join("Neighbours", "neighbour", "en")
        # household 1 swiped three web recipes: two liked (one already a recipe with notes and stars), one rejected
        added = cls.admin.post("/api/cards", [{**card(LENTILS, "Linsen-Dal", ["Linsen", "Karotte"]), "bloecke": True},
                                              card(MUSHROOMS, "Pilzpfanne", ["Pilze", "Sahne"]),
                                              card(NOPED, "Kohlauflauf", ["Kohl", "Käse"])]).json()["added"]
        cls.ids = dict(zip((LENTILS, MUSHROOMS, NOPED), added))
        for url, action in ((LENTILS, "like"), (MUSHROOMS, "like"), (NOPED, "nope")):
            assert cls.admin.post("/api/swipe", {"id": cls.ids[url], "action": action}).status == 200
        slug = cls.admin.post("/api/rezepte", {"name": "Linsen-Dal", "portionen": 4, "zutaten_text": "200 g Linsen\n1 Karotte",
                                               "quelle": LENTILS, "beschreibung": "Für Jans Büro-Mittage, Sam mag es scharf",
                                               "notizen": [{"titel": "Privat", "text": "nur für uns"}],
                                               "bloecke": {"eignung": "nein", "grund": "mögen wir nur frisch", "hand": True}}).json()["slug"]
        cls.admin.post(f"/api/rezepte/{slug}/bewertung", {"sterne": 5})
        assert cls.admin.post(f"/api/cards/{cls.ids[LENTILS]}/mealie", {"slug": slug}).status == 200

    @classmethod
    def join(cls, name, user, lang):
        d = cls.admin.post("/api/households", {"name": name, "language": lang}).json()
        c = cls.server.client()
        assert c.post("/auth/invite", {"code": d["invite"]["code"], "username": user, "password": user + "-passwort-1"}).status == 200
        return c

    def member_of(self, admin_client, user):
        """A member (not admin) of that household: the friends' households have only members."""
        code = self.ok(admin_client.post("/api/invites", {"role": "member"}))["code"]
        c = self.server.client()
        assert c.post("/auth/invite", {"code": code, "username": user, "password": user + "-passwort-1"}).status == 200
        return c

    def pool(self, client, meal="haupt"):
        return self.ok(client.get(f"/api/pool?meal={meal}"))

    def test_1_off_by_default_and_only_the_operator_switches(self):
        self.assertEqual(self.pool(self.nb), {"on": False, "cards": []})
        self.assertEqual(self.nb.post("/api/households/pool", {"on": True}).status, 403)
        self.assertTrue(self.ok(self.admin.post("/api/households/pool", {"on": True}))["on"])

    def test_2_candidates_shared_without_private_data(self):
        p = self.pool(self.nb)
        self.assertTrue(p["on"])
        urls = [c["url"] for c in p["cards"]]
        self.assertEqual(sorted(urls), sorted([LENTILS, MUSHROOMS]), "the rejected card is not offered")
        c = next(x for x in p["cards"] if x["url"] == LENTILS)
        self.assertEqual((c["liked_by"], c["rejected_by"], c["main_ingredients"]), (1, 0, ["Linsen", "Karotte"]))
        text = str(p)
        for secret in ("Büro", "Passt zu euren", "nur für uns", "Jan", "household", "Nachbarn"):
            self.assertNotIn(secret, text)
        self.assertEqual(self.pool(self.nb, "fruehstueck")["cards"], [])
        self.assertEqual(self.pool(self.en)["cards"], [], "a household in another language gets nothing")
        self.assertEqual(self.pool(self.admin)["cards"], [], "never its own cards")

    def test_3_dislikes_of_the_members_filter(self):
        me = self.nb.get("/api/me").json()["id"]
        self.ok(self.nb.post(f"/api/members/{me}", {"dislikes": ["Pilze"]}))
        self.assertNotIn(MUSHROOMS, [c["url"] for c in self.pool(self.nb)["cards"]])
        self.ok(self.nb.post(f"/api/members/{me}", {"dislikes": []}))

    def test_4_take_a_card_and_like_it_becomes_a_recipe(self):
        r = self.ok(self.nb.post("/api/pool/karte", {"url": LENTILS, "reason": "Linsen mögt ihr, und es hält 4 Tage"}))
        self.assertEqual(r["liked_by"], 1)
        self.assertEqual(self.nb.post("/api/pool/karte", {"url": LENTILS}).status, 404, "known here now")
        self.assertEqual(self.nb.post("/api/pool/karte", {"url": NOPED}).status, 404, "only what the pool offers")
        self.assertNotIn(LENTILS, [c["url"] for c in self.pool(self.nb)["cards"]], "known now")
        c = next(x for x in self.ok(self.nb.get("/api/stack")) if x["url"] == LENTILS)
        self.assertEqual((c["pool_likes"], c["reason"], c["source"]), (1, "Linsen mögt ihr, und es hält 4 Tage", "example.org"))
        self.assertEqual(c["bloecke"], 1, "the mark comes along")
        tok = self.ok(self.nb.post("/api/tokens", {"name": "mcp", "scope": "api"}))["token"]
        p = self.ok(self.server.client(token=tok).post("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "prompts/get", "params": {"name": "refill", "arguments": {}}}))
        self.assertNotIn("rozen blocks", str(p), "a marked pool card does not switch blocks on for this household")
        self.ok(self.nb.post("/api/swipe", {"id": c["id"], "action": "like"}))
        for _ in range(60):  # the scheduler takes it over without an AI run
            got = [x for x in self.ok(self.nb.get("/api/likes")) if x["url"] == LENTILS and x["status"] == "mealie"]
            if got:
                break
            time.sleep(0.5)
        self.assertTrue(got, "liked pool card became a recipe")
        rec = self.ok(self.nb.get("/api/rezepte/" + got[0]["mealie_slug"]))
        self.assertEqual((rec["name"], rec["quelle"], rec["notizen"], rec["bewertung"]), ("Linsen-Dal", LENTILS, [], None))
        self.assertEqual(rec["beschreibung"], "Linsen-Dal aus dem Netz", "not the other household's own description")
        self.assertEqual(len(rec["zutaten"]), 2)
        self.assertFalse(rec.get("bloecke"), "what the other household decided by hand stays there")
        self.assertNotIn("nur frisch", str(rec))
        # household 1 now sees the lentils as liked by the neighbours as well? No: its own card, never offered back
        self.assertEqual(self.pool(self.admin)["cards"], [])

    def test_5_a_no_counts_against_a_recipe(self):
        """The neighbours reject the mushrooms: 1 like, 1 no still offered to a third household; with 2 nos it is gone."""
        r = self.ok(self.nb.post("/api/pool/karte", {"url": MUSHROOMS, "reason": "x"}))
        self.ok(self.nb.post("/api/swipe", {"id": r["id"], "action": "nope"}))
        third = self.join("Dritte", "dritte", "de")
        c = next(x for x in self.pool(third)["cards"] if x["url"] == MUSHROOMS)
        self.assertEqual((c["liked_by"], c["rejected_by"]), (1, 1))
        fourth = self.join("Vierte", "vierte", "de")
        r = self.ok(third.post("/api/pool/karte", {"url": MUSHROOMS, "reason": "y"}))
        self.ok(third.post("/api/swipe", {"id": r["id"], "action": "nope"}))
        self.assertNotIn(MUSHROOMS, [x["url"] for x in self.pool(fourth)["cards"]])

    def test_6_switched_off_nothing_is_offered(self):
        self.ok(self.admin.post("/api/households/pool", {"on": False}))
        try:
            self.assertEqual(self.pool(self.nb)["cards"], [])
            self.assertEqual(self.nb.post("/api/pool/karte", {"url": MUSHROOMS}).status, 404)
        finally:
            self.ok(self.admin.post("/api/households/pool", {"on": True}))

    def test_7_a_member_leaves_the_pool(self):
        """Every member decides for the household: no pool cards, and its likes count for no one else."""
        m = self.member_of(self.nb, "mitbewohner")
        s = self.ok(m.get("/api/household/sharing"))
        self.assertEqual((s["pool_available"], s["pool"]), (True, True))
        fifth = self.join("Fünfte", "fuenfte", "de")
        before = next(x for x in self.pool(fifth)["cards"] if x["url"] == LENTILS)["liked_by"]
        self.assertFalse(self.ok(m.post("/api/household/sharing", {"pool": False}))["pool"])
        try:
            self.assertEqual(self.pool(self.nb), {"on": False, "cards": []})
            after = next(x for x in self.pool(fifth)["cards"] if x["url"] == LENTILS)["liked_by"]
            self.assertEqual(after, before - 1, "the neighbours' like no longer counts")
            self.assertEqual(self.nb.post("/api/pool/karte", {"url": MUSHROOMS}).status, 404)
        finally:
            self.assertTrue(self.ok(m.post("/api/household/sharing", {"pool": True}))["pool"])

    def test_8_a_member_switches_the_own_search_of_a_managed_ai(self):
        d = self.ok(self.admin.post("/api/households", {"name": "Sechste", "language": "de"}))
        owner = self.server.client()
        assert owner.post("/auth/invite", {"code": d["invite"]["code"], "username": "sechste", "password": "sechste-passwort-1"}).status == 200
        m = self.member_of(owner, "sechste-mitglied")
        self.assertFalse(self.ok(m.get("/api/household/sharing"))["search_available"])
        self.ok(self.admin.post(f"/api/households/{d['id']}/ai", {"provider": "anthropic", "api_key": "sk-ant-test", "managed": True,
                                                                  "search_url": "http://192.168.2.68:9940", "own_search": True}))
        s = self.ok(m.get("/api/household/sharing"))
        self.assertEqual((s["search_available"], s["own_search"]), (True, True))
        self.assertEqual(m.post("/api/ai", {"model": "x"}).status, 403, "the rest of a managed AI stays locked")
        self.assertFalse(self.ok(m.post("/api/household/sharing", {"own_search": False}))["own_search"])
        ai = self.ok(self.admin.get(f"/api/households/{d['id']}/ai"))["settings"]
        self.assertEqual((ai["own_search"], ai["managed"], ai["search_url"], ai["has_key"]), (False, True, "http://192.168.2.68:9940", True))
        self.assertTrue(self.ok(m.post("/api/household/sharing", {"own_search": True}))["own_search"])
