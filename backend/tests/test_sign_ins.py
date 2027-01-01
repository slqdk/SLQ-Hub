"""Who signed in, and who tried (0.133.1): written down, shown to the owner, and taken back again."""
from __future__ import annotations

import asyncio

from app import auth, db
from app import housekeeping as H

from .test_people import add_person, client_from, sign_in

OWNER = "correct horse battery"
ORIGIN = {"Origin": "http://hub"}


def outside(app):
    return client_from(app, "10.9.9.9", "203.0.113.7")


async def test_the_owner_sees_where_they_are_signed_in(signed_in, app):
    async with client_from(app, "30.11.0.77") as phone:
        phone.headers["User-Agent"] = "Mozilla/5.0 (Linux; Android 16) Chrome/150.0 Mobile"
        assert (await sign_in(phone, "soren", OWNER)).status_code == 200
        got = (await signed_in.get("/hub/api/auth/sessions")).json()
        assert [(s["current"], s["ip"]) for s in sorted(got["sessions"], key=lambda s: s["current"])] == \
            [(False, "30.11.0.77"), (True, "127.0.0.1")]
        there = next(s for s in got["sessions"] if not s["current"])
        assert "Android" in there["agent"] and len(there["id"]) == 16 and got["failed"] == 0
        assert (await signed_in.delete("/hub/api/auth/sessions", params={"id": there["id"]}, headers=ORIGIN)).json() == \
            {"signed_out": 1}
        assert (await phone.get("/hub/api/models")).status_code == 401
        assert (await signed_in.delete("/hub/api/auth/sessions", params={"id": there["id"]}, headers=ORIGIN)).status_code == 404
        for _ in range(2):
            await sign_in(phone, "soren", OWNER)
        assert (await signed_in.delete("/hub/api/auth/sessions", headers=ORIGIN)).json() == {"signed_out": 2}   # all the others
        assert (await signed_in.get("/hub/api/models")).status_code == 200


async def test_a_persons_sign_ins_are_the_owners_to_see_and_not_the_other_way(signed_in, app):
    await add_person(signed_in, away=True)
    async with outside(app) as maria:
        assert (await sign_in(maria)).status_code == 200
        assert (await maria.get("/hub/api/auth/sessions")).status_code == 403
        mine = (await signed_in.get("/hub/api/auth/sessions")).json()["sessions"]
        assert len(mine) == 1                                                       # hers are under People
        with db.connect() as con:
            hers = con.execute("SELECT substr(token_hash,1,16) FROM sessions WHERE ip='203.0.113.7'").fetchone()[0]
        r = await signed_in.delete("/hub/api/auth/sessions", params={"id": hers}, headers=ORIGIN)
        assert r.status_code == 404 and (await maria.get("/hub/api/models")).status_code == 200


async def test_failed_sign_ins_are_written_down_without_the_password(signed_in, app, caplog):
    async with outside(app) as c:
        await sign_in(c, "soren", "a wrong password")
        await sign_in(c, "My secret password 1", "x")                              # typed in the wrong box
    got = (await signed_in.get("/hub/api/auth/sessions")).json()
    assert got["failed"] == 2
    assert [(f["username"], f["ip"], f["away"]) for f in got["failures"]] == \
        [("", "203.0.113.7", True), ("soren", "203.0.113.7", True)]
    with db.connect() as con:
        everything = repr([tuple(r) for r in con.execute("SELECT * FROM sign_ins")]) + caplog.text
    assert "secret" not in everything and "wrong password" not in everything
    assert "FAILED: soren from 203.0.113.7 (outside the home network)" in caplog.text


async def test_many_failures_from_outside_are_said(signed_in, app, monkeypatch):
    hub = app.state.hub
    monkeypatch.setattr(H, "LOW", 0)
    for i in range(H.MANY_FAILED - 1):
        auth.note_sign_in(None, f"203.0.113.{i}", True, "", ok=False)
    for i in range(20):
        auth.note_sign_in(None, "30.11.0.9", False, "", ok=False)                  # somebody at home who forgot it
    assert H.notices(hub) == []
    auth.note_sign_in(None, "203.0.113.99", True, "", ok=False)
    (n,) = H.notices(hub)
    assert n["id"] == "sign-ins" and "10 sign-ins" in n["text"]
    with db.connect() as con:
        con.execute("UPDATE sign_ins SET at='2026-01-01T00:00:00+00:00'")
    assert H.notices(hub) == []


async def test_a_hundred_guesses_at_once_are_not_all_let_through(signed_in, app):
    async with outside(app) as c:
        answers = await asyncio.gather(*(sign_in(c, "soren", f"guess number {i}") for i in range(30)))
        assert sorted(r.status_code for r in answers) == [401] * 8 + [429] * 22
        assert (await sign_in(c, "soren", OWNER)).status_code == 429               # ten minutes
    async with client_from(app, "10.9.9.9", "203.0.113.8") as other:
        for _ in range(7):
            await sign_in(other, "soren", "wrong")
        assert (await sign_in(other, "soren", OWNER)).status_code == 200           # right: the count starts again
        for _ in range(7):
            assert (await sign_in(other, "soren", "wrong")).status_code == 401


def test_the_list_is_cut(app, monkeypatch):
    monkeypatch.setattr(auth, "KEEP_SIGN_INS", 5)
    for i in range(12):
        auth.note_sign_in(None, str(i), True, "", ok=False)
    with db.connect() as con:
        assert [r[0] for r in con.execute("SELECT ip FROM sign_ins ORDER BY id")] == [str(i) for i in range(7, 12)]


def test_addresses_that_failed_long_ago_are_forgotten():
    t = auth.Throttle(window=0)
    for i in range(50):
        t.attempt(str(i))
    assert len(t._fails) <= 2


async def test_a_runs_events_are_streamed_without_going_through_all_of_them():
    from app.agent.runs import Run
    run = Run(1)
    for i in range(3000):
        run.emit("text", n=i)

    class Counted(list):
        looked = 0

        def __getitem__(self, i):
            Counted.looked += 1
            return super().__getitem__(i)

        def __iter__(self):
            Counted.looked += len(self)
            return super().__iter__()
    run.events = Counted(run.events)
    got = []

    async def read():
        async for ev in run.stream(after=2990):
            got.append(ev["seq"])
    task = asyncio.create_task(read())
    for i in range(50):
        run.emit("text", n=i)
        await asyncio.sleep(0)
    run.emit("done")
    await asyncio.wait_for(task, 5)
    assert got == list(range(2991, 3052)) and Counted.looked < 200                # once each, not 3,000 each time
    assert [e["seq"] async for e in run.stream(after=9999)] == []
