"""Guided tour of the app: shown once per account on the first sign-in, remembered on the server (all devices).

* TourTest: GET /api/me reports tour_seen, POST /api/me/tour sets and resets it, per account (admin, member,
  an account from an invitation); API tokens never get the tour and cannot mark it.
* TourMigrationTest: on the update that brings the tour, accounts that already signed in count as having seen it,
  accounts that never signed in still get it. Reads the database file to undo the column (the one place this
  test looks behind the HTTP interface, like an installation from before the tour).
"""
import os
import sqlite3
import unittest

try:
    from .harness import ADMIN, Server, ServerTestCase
except ImportError:
    from harness import ADMIN, Server, ServerTestCase


class TourTest(ServerTestCase):
    def test_new_admin_sees_tour_once(self):
        cred = ("admin2", "zweiter-admin-123")
        self.ok(self.admin.post("/api/users", {"username": cred[0], "password": cred[1], "role": "admin"}))
        phone = self.server.client()
        phone.login(*cred)
        self.assertFalse(self.ok(phone.get("/api/me"))["tour_seen"])
        self.assertEqual(self.ok(phone.post("/api/me/tour", {})), {"ok": True, "tour_seen": True})
        self.assertTrue(self.ok(phone.get("/api/me"))["tour_seen"])
        laptop = self.server.client()  # another device of the same account: no tour there either
        laptop.login(*cred)
        self.assertTrue(self.ok(laptop.get("/api/me"))["tour_seen"])
        # show it again (as from the settings), then mark it once more
        self.assertFalse(self.ok(phone.post("/api/me/tour", {"seen": False}))["tour_seen"])
        self.assertFalse(self.ok(laptop.get("/api/me"))["tour_seen"])
        self.ok(laptop.post("/api/me/tour", {"seen": True}))
        self.assertTrue(self.ok(phone.get("/api/me"))["tour_seen"])

    def test_member_has_own_flag(self):
        m, _ = self.member()
        self.ok(self.admin.post("/api/me/tour", {}))
        self.assertFalse(self.ok(m.get("/api/me"))["tour_seen"], "the admin's tour does not count for the member")
        self.ok(m.post("/api/me/tour", {"seen": True}))
        self.assertTrue(self.ok(m.get("/api/me"))["tour_seen"])

    def test_invited_account_gets_tour(self):
        inv = self.ok(self.admin.post("/api/invites", {"role": "member", "days": 7, "note": "Kim"}))
        guest = self.server.client()
        self.ok(guest.post("/auth/invite", {"code": inv["code"], "username": "kim", "password": "kim-passwort-123"}))
        me = self.ok(guest.get("/api/me"))
        self.assertEqual(me["role"], "member")
        self.assertFalse(me["tour_seen"])
        self.ok(guest.post("/api/me/tour"))
        self.assertTrue(self.ok(guest.get("/api/me"))["tour_seen"])

    def test_odd_bodies(self):
        m, _ = self.member()
        self.assertEqual(m.post("/api/me/tour", ["seen"]).status, 400, "a JSON object or nothing (security review 2026-12-12)")
        self.assertTrue(self.ok(m.post("/api/me/tour", {"seen": "egal"}))["tour_seen"], "anything but seen: false marks it seen")
        self.assertTrue(self.ok(m.post("/api/me/tour", {"seen": 0}))["tour_seen"])
        self.assertFalse(self.ok(m.post("/api/me/tour", {"seen": False}))["tour_seen"])

    def test_token_never_gets_tour(self):
        tok = self.token()["token"]
        c = self.server.client(token=tok)
        self.assertTrue(self.ok(c.get("/api/me"))["tour_seen"])
        self.assertEqual(c.post("/api/me/tour", {"seen": False}).status, 403)

    def test_signed_out(self):
        self.assertEqual(self.server.client().post("/api/me/tour", {}).status, 401)


class TourMigrationTest(unittest.TestCase):
    def test_existing_accounts_count_as_seen(self):
        srv = Server().start()
        self.addCleanup(srv.stop)
        admin = srv.client()
        r = admin.post("/auth/setup", {"username": ADMIN[0], "password": ADMIN[1]})
        self.assertEqual(r.status, 200, r)
        r = admin.post("/api/users", {"username": "neu", "password": "neu-passwort-123", "role": "member"})
        self.assertEqual(r.status, 200, r)  # an account that never signed in yet
        # back to an installation from before the tour: stop, drop the column, start again
        srv.proc.terminate()
        srv.proc.wait(10)
        srv._log.close()
        db = sqlite3.connect(os.path.join(srv.data, "food-tinder.db"))
        db.execute("ALTER TABLE users DROP COLUMN tour_seen")
        db.commit()
        db.close()
        srv.start()
        admin = srv.client()
        admin.login(*ADMIN)
        self.assertTrue(admin.get("/api/me").json()["tour_seen"], "signed in before the update: no tour")
        new = srv.client()
        new.login("neu", "neu-passwort-123")
        self.assertFalse(new.get("/api/me").json()["tour_seen"], "never signed in: gets the tour")


if __name__ == "__main__":
    unittest.main()
