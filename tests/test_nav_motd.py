"""Bar and start page per account, the message of the operator, the short tour of what an update changed.

* NavTest: every account places the areas itself (bar, start page, off), on all its devices; odd input is cleaned.
* MotdTest: the operator writes, every account of every household sees it once, closes it for itself; a new text shows again.
* UpdateTest: on the update accounts in use keep the six areas they know and get the update tour, new accounts get neither.
  Reads the database file to undo the columns, like an installation from before.
"""
import os
import sqlite3
import unittest

try:
    from .harness import ADMIN, Server, ServerTestCase
except ImportError:
    from harness import ADMIN, Server, ServerTestCase

PW = "nachricht-passwort-1"


class NavTest(ServerTestCase):
    def test_new_account_starts_with_four(self):
        m, _ = self.member()
        me = self.ok(m.get("/api/me"))
        self.assertEqual(me["nav"], {"bar": ["home", "recipes", "week", "shop"], "off": ["blocks"]})
        self.assertIsNone(me["news_tour"], "a new account only gets the normal tour")

    def test_per_account_on_all_devices(self):
        m, _ = self.member("zwei-geraete")
        want = {"bar": ["home", "deck", "recipes", "week", "pantry", "blocks", "shop"], "off": []}
        self.assertEqual(self.ok(m.post("/api/me/nav", {"bar": want["bar"][::-1], "off": []})), want, "always in the same order")
        other = self.server.client()
        other.login("zwei-geraete", "mitglied-passwort-1")
        self.assertEqual(self.ok(other.get("/api/me"))["nav"], want)
        self.assertNotEqual(self.ok(self.admin.get("/api/me"))["nav"], want)

    def test_odd_input(self):
        m, _ = self.member()
        post = lambda b: self.ok(m.post("/api/me/nav", b))
        self.assertEqual(post({}), {"bar": ["home"], "off": []}, "the start page is always in the bar")
        self.assertEqual(post({"bar": ["deck", "x", 3, "deck"], "off": ["deck", "recipes", "home"]}), {"bar": ["home"], "off": ["deck"]})
        self.assertEqual(post({"bar": "deck", "off": {"a": 1}}), {"bar": ["home"], "off": []})
        tok = self.server.client(token=self.token()["token"])
        self.assertEqual(tok.post("/api/me/nav", {"bar": []}).status, 403)
        self.assertEqual(self.server.client().post("/api/me/nav", {}).status, 401)


class MotdTest(ServerTestCase):
    def shown(self, client):
        return self.ok(client.get("/api/status"))["motd"]

    def test_everybody_sees_it_once(self):
        self.assertIsNone(self.shown(self.admin))
        h = self.ok(self.admin.post("/api/households", {"name": "Freunde"}))
        inv = h.get("invite") or self.ok(self.admin.post("/api/invites", {"household": h["id"], "role": "admin"}))
        friend = self.server.client()
        self.ok(friend.post("/auth/invite", {"code": inv["code"], "username": "freund", "password": PW}))
        self.assertEqual(self.ok(friend.get("/api/me"))["household"]["id"], h["id"])
        self.assertEqual(self.ok(self.admin.post("/api/households/motd", {"text": "  Heute Abend Update  "}))["text"], "Heute Abend Update")
        a, b = self.shown(self.admin), self.shown(friend)
        self.assertEqual(a, b)
        self.assertEqual(a["text"], "Heute Abend Update")
        self.ok(friend.post("/api/me/motd", {"id": b["id"]}))
        self.assertIsNone(self.shown(friend))
        self.assertIsNotNone(self.shown(self.admin), "closed only for the friend")
        self.ok(self.admin.post("/api/households/motd", {"text": "Heute Abend Update"}))
        self.assertIsNone(self.shown(friend), "saved again without a change: not shown again")
        self.ok(self.admin.post("/api/households/motd", {"text": "Alles wieder da"}))
        self.assertEqual(self.shown(friend)["text"], "Alles wieder da")
        self.ok(self.admin.post("/api/households/motd", {"text": ""}))
        self.assertIsNone(self.shown(friend))
        # only the operator writes it, the admin of another household does not
        self.assertEqual(friend.post("/api/households/motd", {"text": "Hallo"}).status, 403)
        self.assertEqual(friend.get("/api/households/motd").status, 403)

    def test_too_long(self):
        r = self.admin.post("/api/households/motd", {"text": "x" * 501})
        self.assertEqual((r.status, r.json()["error"]), (400, "Höchstens 500 Zeichen"))
        self.assertNotIn("motd", self.ok(self.server.client(token=self.token()["token"]).get("/api/status")), "not for scripts")


class UpdateTest(unittest.TestCase):
    def test_accounts_from_before(self):
        srv = Server().start()
        self.addCleanup(srv.stop)
        admin = srv.client()
        admin.post("/auth/setup", {"username": ADMIN[0], "password": ADMIN[1]})
        admin.post("/api/me/tour", {"seen": True})
        for n in ("halb", "neu"):
            self.assertEqual(admin.post("/api/users", {"username": n, "password": PW, "role": "member"}).status, 200)
        srv.client().login("halb", PW)  # signed in once, the first tour still ahead
        srv.proc.terminate()
        srv.proc.wait(10)
        srv._log.close()
        db = sqlite3.connect(os.path.join(srv.data, "food-tinder.db"))
        for c in ("nav", "news_tour", "motd_seen", "news_last"):
            db.execute(f"ALTER TABLE users DROP COLUMN {c}")
        db.commit()
        db.close()
        srv.start()
        got = {}
        for name, pw in (ADMIN, ("halb", PW), ("neu", PW)):
            c = srv.client()
            c.login(name, pw)
            got[name] = c.get("/api/me").json()
        six = ["home", "deck", "recipes", "week", "pantry", "shop"]
        self.assertEqual([len(got[n]["nav"]["bar"]) for n in (ADMIN[0], "halb", "neu")], [6, 6, 4])
        self.assertEqual(got[ADMIN[0]]["nav"], {"bar": six, "off": ["blocks"]})
        self.assertEqual([got[n]["news_tour"] for n in (ADMIN[0], "halb", "neu")], ["bar,stock", None, None], "never both tours")
        admin = srv.client()
        admin.login(*ADMIN)
        self.assertEqual(admin.post("/api/me/tour", {"tour": "news"}).status, 200)
        me = admin.get("/api/me").json()
        self.assertEqual((me["news_tour"], me["tour_seen"]), (None, True), "seen on every device")

    def test_accounts_from_2_1(self):
        """The next "what changed" tour: once for who knows the app, behind one that still waits, never for new accounts."""
        srv = Server().start()
        self.addCleanup(srv.stop)
        admin = srv.client()
        admin.post("/auth/setup", {"username": ADMIN[0], "password": ADMIN[1]})
        for n in ("wartet", "halb"):
            self.assertEqual(admin.post("/api/users", {"username": n, "password": PW, "role": "member"}).status, 200)

        def restart(*sql):
            srv.proc.terminate()
            srv.proc.wait(10)
            srv._log.close()
            db = sqlite3.connect(os.path.join(srv.data, "food-tinder.db"))
            for q in sql:
                db.execute(q)
            db.commit()
            db.close()
            srv.start()

        def news(name, pw=PW):
            c = srv.client()
            c.login(name, pw)
            return c.get("/api/me").json()["news_tour"]

        for name, pw in (ADMIN, ("wartet", PW)):
            c = srv.client()
            c.login(name, pw)
            c.post("/api/me/tour", {"seen": True})
        restart("ALTER TABLE users DROP COLUMN news_last", "UPDATE users SET news_tour='bar' WHERE username='wartet'")
        self.assertEqual([news(*ADMIN), news("wartet"), news("halb")], ["stock", "bar,stock", None])
        c = srv.client()
        c.login(*ADMIN)
        c.post("/api/me/tour", {"tour": "news"})
        c = srv.client()
        c.login("halb", PW)
        c.post("/api/me/tour", {"seen": True})  # the first tour, with the new version already
        restart()
        self.assertEqual([news(*ADMIN), news("wartet"), news("halb")], [None, "bar,stock", None], "only once, not after every restart")


if __name__ == "__main__":
    unittest.main()
