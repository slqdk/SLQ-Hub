"""Once a night: what nothing uses any more, to the trash and from it - and what the owner hears of (0.133.0)."""
import hashlib
import json
import os
import re
import time
from types import SimpleNamespace

import pytest

from app import db
from app import housekeeping as H
from app.chats import store as chats
from app.projects import blobs
from app.projects import store as projects

DAY = 86400


@pytest.fixture
def hub(app):
    return app.state.hub


def old(sha: str, days: float = 10) -> str:
    """As if it was stored that long ago."""
    t = time.time() - days * DAY
    os.utime(blobs.path(sha), (t, t))
    return sha


def upload(text: str, days: float = 10) -> str:
    return old(chats.save_upload(text.encode(), f"{text}.txt", "text/plain")["sha"], days)


def trashed(hub) -> list[str]:
    return sorted(p.name for p in (hub.env.data_dir / "trash").glob("*")) if (hub.env.data_dir / "trash").is_dir() else []


# ---------------------------------------------------------------- what is still named

def test_what_something_names_stays(hub):
    data = hub.env.data_dir
    chat = chats.create_chat()
    kept = {name: upload(name) for name in ("in a message", "in a result", "a movie's", "a project's file", "a note",
                                             "over the edge", "a library's page", "history")}
    chats.add_message(chat["id"], "user", [{"type": "image", "sha": kept["in a message"]}])
    chats.add_message(chat["id"], "assistant", [{"type": "tool_use", "id": "1", "name": "x", "input": {},
                                                 "result": {"text": f"see /hub/media/blob/{kept['in a result']}?exp=1"}}])
    (data / "movies" / "s1").mkdir(parents=True)
    (data / "movies" / "s1" / "series.json").write_text(json.dumps({"cover": kept["a movie's"]}))
    p = projects.create_project("P")
    folder = projects.make_folders(hub.env.workspace_dir, p)
    (folder / "page.html").write_text(f'<img src="{kept["a project" + chr(39) + "s file"]}">')
    (folder / ".hub").mkdir(exist_ok=True)
    (folder / ".hub" / "notes").write_text(kept["a note"])                               # no ending, and still text
    (folder / "big.csv").write_text("x," * ((8000 + H.PIECE) // 2 - 16) + kept["over the edge"] + "," + "y" * 100)
    with db.connect() as con:
        con.execute("INSERT INTO libraries (id, name, created_at, updated_at) VALUES (1, 'L', '', '')")
        con.execute("INSERT INTO library_docs (id, library_id, filename, sha, mime, created_at)"
                    " VALUES (1, 1, 'a.pdf', 'x', 'application/pdf', '')")
        con.execute("INSERT INTO library_pages (doc_id, page, image) VALUES (1, 1, ?)", (kept["a library's page"],))
        con.execute("INSERT INTO sync_changes (project_id, rev, path, sha) VALUES (?, 1, 'a', ?)",
                    (p["id"], kept["history"]))
    gone, fresh = upload("nobody's"), upload("attached to a message not yet sent", days=6)
    done = H.sweep(hub)
    assert done["files"] == 1 and done["bytes"] == len("nobody's")
    assert all(blobs.exists(sha) for sha in kept.values()), [n for n, sha in kept.items() if not blobs.exists(sha)]
    assert blobs.exists(fresh) and not blobs.exists(gone)
    assert chats.get_upload(gone) is None and chats.get_upload(fresh)


def test_a_deleted_chats_files_go_to_the_trash_and_can_come_back(hub):
    chat, other = chats.create_chat(), chats.create_chat()
    only, both = upload("only here"), upload("in both")
    chats.add_message(chat["id"], "user", [{"type": "file", "sha": only}, {"type": "file", "sha": both}])
    chats.add_message(other["id"], "user", [{"type": "file", "sha": both}])
    assert H.sweep(hub)["files"] == 0
    chats.delete_chat(chat["id"])
    assert H.sweep(hub)["files"] == 1 and blobs.exists(both) and not blobs.exists(only)
    (box,) = trashed(hub)
    assert re.fullmatch(r"\d{8}-\d{6}-files", box)
    entry, = H.trash(hub)["entries"]
    assert entry["kind"] == "files" and entry["files"] == 1 and 29 * DAY < entry["goes"] - time.time() <= 30 * DAY
    assert H.put_back(hub, box) == 1
    assert blobs.read(only) == b"only here" and chats.get_upload(only)["filename"] == "only here.txt"
    assert trashed(hub) == [] and H.sweep(hub)["files"] == 0                         # a week from now, not tonight again


def test_a_file_used_again_while_the_night_looks_stays(hub, monkeypatch):
    sha = upload("again")
    monkeypatch.setattr(H, "named", lambda data: (blobs.store(b"again"), set())[1])
    assert H.sweep(hub)["files"] == 0 and blobs.exists(sha) and trashed(hub) == []


def test_nothing_goes_when_something_cannot_be_read(hub, monkeypatch):
    sha = upload("unsure")
    (hub.env.data_dir / "movies").mkdir()
    real = os.scandir

    def closed(path="."):
        if str(path).endswith("/movies"):
            raise PermissionError(13, "closed", str(path))
        return real(path)
    monkeypatch.setattr(os, "scandir", closed)
    with pytest.raises(PermissionError):
        H.sweep(hub)
    assert blobs.exists(sha) and trashed(hub) == []
    H._save(hub.env.data_dir, {"since": time.time() - 3 * DAY})
    H._tonight(hub)                                                                  # said, and not tried all night
    assert "closed" in H.trash(hub)["last"]["error"] and not H.due(hub.env.data_dir, time.time() + 3600)


def test_a_closed_folder_in_the_workspace_does_not_stop_the_night(hub, monkeypatch):
    sha = upload("nobody's")
    folder = projects.make_folders(hub.env.workspace_dir, projects.create_project("P"))
    (folder / "closed").mkdir()
    os.mkfifo(folder / "pipe")
    (folder / "link").symlink_to("/etc/passwd")
    real = os.scandir

    def closed(path="."):
        if str(path).endswith("/closed"):
            raise PermissionError(13, "closed", str(path))
        return real(path)
    monkeypatch.setattr(os, "scandir", closed)
    assert H.sweep(hub)["files"] == 1 and not blobs.exists(sha)


# ---------------------------------------------------------------- the trash

def test_the_trash_is_kept_for_thirty_days(hub):
    data = hub.env.data_dir
    now = time.time()
    H._save(data, {"since": now - 40 * DAY})
    for name in ("20200101-030000-project-7", "20200101-030000-chat-9", "notes I put here"):
        (data / "trash" / name).mkdir(parents=True)
        (data / "trash" / name / "a.txt").write_text("a")
    late = time.strftime("%Y%m%d-%H%M%S", time.localtime(now - 5 * DAY)) + "-project-8"
    (data / "trash" / late).mkdir()
    assert H.sweep(hub)["deleted"] == 2
    assert trashed(hub) == sorted([late, "notes I put here"])                        # the owner's own thing stays
    by = {e["name"]: e for e in H.trash(hub)["entries"]}
    assert by["notes I put here"]["goes"] is None and by[late]["goes"] > now


def test_what_was_there_before_the_rule_counts_from_its_first_night(hub):
    data, now = hub.env.data_dir, time.time()
    (data / "trash" / "20200101-030000-project-7").mkdir(parents=True)
    assert not H.due(data, now)                                                      # the rule begins
    assert H.sweep(hub, now + 2 * DAY)["deleted"] == 0
    assert H.sweep(hub, now + 31 * DAY)["deleted"] == 1


def test_a_deleted_projects_history_goes_with_its_folder(hub):
    p = projects.create_project("P")
    projects.make_folders(hub.env.workspace_dir, p)
    sha = upload("an old version")
    with db.connect() as con:
        con.execute("INSERT INTO sync_changes (project_id, rev, path, sha) VALUES (?, 1, 'a', ?)", (p["id"], sha))
        con.execute("INSERT INTO sync_revs (project_id, rev, author, origin, created_at) VALUES (?, 1, '', '', '')",
                    (p["id"],))
    projects.delete_project(p["id"], hub.env.workspace_dir, hub.env.data_dir / "trash")
    assert H.sweep(hub)["files"] == 0 and blobs.exists(sha)                          # its folder can still be put back
    assert H.empty(hub) == 1
    assert H.sweep(hub)["files"] == 1 and not blobs.exists(sha)


async def test_the_trash_in_settings(hub, signed_in):
    data = hub.env.data_dir
    upload("nobody's")
    H.sweep(hub)
    (data / "trash" / "20200101-030000-project-7").mkdir()
    (data / "trash" / "20200101-030000-project-7" / "a.txt").write_text("12345")
    got = (await signed_in.get("/hub/api/trash")).json()
    assert [(e["kind"], e["files"]) for e in got["entries"]] == [("project", 1), ("files", 1)]
    assert got["bytes"] >= 5 and got["days"] == 30 and got["last"]["files"] == 1
    assert [e["holds"] for e in got["entries"]] == [["a.txt"], ["nobody's.txt"]]
    box = got["entries"][1]["name"]
    assert (await signed_in.post(f"/hub/api/trash/{box}/back")).json() == {"files": 1}
    assert (await signed_in.post(f"/hub/api/trash/{box}/back")).status_code == 404
    assert (await signed_in.post("/hub/api/trash/20200101-030000-project-7/back")).status_code == 404
    assert (await signed_in.delete("/hub/api/trash", params={"name": "nothing"})).status_code == 404
    assert (await signed_in.delete("/hub/api/trash", params={"name": "20200101-030000-project-7"})).json() == {"deleted": 1}
    assert (await signed_in.get("/hub/api/trash")).json()["entries"] == []


def test_once_a_night(hub, monkeypatch):
    data = hub.env.data_dir
    at = lambda day, hour: time.mktime((2027, 1, day, hour, 10, 0, 0, 0, -1))         # noqa: E731
    assert not H.due(data, at(1, 18))                                                 # the rule begins
    assert not H.due(data, at(2, 3)) and not H.due(data, at(2, 18)) and H.due(data, at(3, 3))
    H.sweep(hub, at(3, 3))
    assert not H.due(data, at(3, 4)) and not H.due(data, at(3, 12)) and H.due(data, at(4, 3))
    assert not H.due(data, at(4, 12)) and H.due(data, at(5, 12))                      # off for two nights


# ---------------------------------------------------------------- what the owner hears of

def test_a_full_disk_is_said(hub, monkeypatch):
    free = [20]
    monkeypatch.setattr(H.shutil, "disk_usage", lambda p: SimpleNamespace(free=free[0] * 1024 ** 3))
    assert H.notices(hub) == []
    free[0] = 12
    (n,) = H.notices(hub)
    assert n["id"] == "disk" and n["level"] == "act" and "12.0 GB" in n["text"] and "No update" not in n["text"]
    free[0] = 3
    (n,) = H.notices(hub)
    assert n["level"] == "fault" and "No update can be installed" in n["text"]


def test_a_backup_that_was_not_made_is_said(hub, monkeypatch):
    monkeypatch.setattr(H, "LOW", 0)
    data, now = hub.env.data_dir, time.time()

    def word(**kw):
        day = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(now - kw.pop("days", 0) * DAY))
        (data / "backups.json").write_text(json.dumps({
            "at": day, "dir": "/srv/slq-hub/backups", "same_disk": True, "keep_daily": 3, "problem": "",
            "backups": [{"name": "b", "kind": "daily", "version": "0.133.0", "size": 5, "created": day}], **kw}))
    assert H.notices(hub) == [] and H.backups(data) is None                           # no word yet
    word()
    assert H.notices(hub) == []
    b = H.backups(data)
    assert b["count"] == 1 and b["same_disk"] and abs(b["newest"]["at"] - now) < 2 and b["newest"]["kind"] == "daily"
    word(problem="only 2.0 GB is free")
    assert "only 2.0 GB is free" in H.notices(hub)[0]["text"] and H.notices(hub)[0]["level"] == "fault"
    word(days=5)
    assert "5 days old" in H.notices(hub)[0]["text"]
    word(days=5, keep_daily=0)                                                        # turned off: nothing to say
    assert H.notices(hub) == []
    (data / "backups.json").write_text("{")
    assert H.notices(hub) == [] and H.backups(data) is None


async def test_notices_are_the_owners(client, signed_in, hub, monkeypatch):
    monkeypatch.setattr(H, "LOW", 1024 ** 5)
    got = (await signed_in.get("/hub/api/notices")).json()["notices"]
    assert [n["id"] for n in got] == ["disk"]
    s = (await signed_in.get("/hub/api/system")).json()
    assert s["backups"] is None and {"dialogue", "trainer"} <= set(s["services"])


# ---------------------------------------------------------------- settings.json

def test_a_damaged_settings_file_does_not_cost_the_settings(tmp_path):
    from app.config import Settings
    path = tmp_path / "settings.json"
    s = Settings(path)
    assert s.problem == "" and not path.exists()
    s.update("tokens", {"huggingface": "hf_secret"})
    assert os.stat(path).st_mode & 0o777 == 0o600
    path.write_text(path.read_text()[:-20])                                           # cut off
    again = Settings(path)
    assert again.get("tokens", "huggingface") == "hf_secret"
    (aside,) = tmp_path.glob("settings.damaged-*.json")
    assert aside.name in again.problem and "could not be read" in again.problem
    assert Settings(path).problem == ""                                               # put right: no more to say
    again.update("queue", {"aging_s": 60})
    assert Settings(path).get("tokens", "huggingface") == "hf_secret"


def test_a_settings_file_put_right_by_hand_is_the_good_one(tmp_path):
    from app.config import Settings
    path = tmp_path / "settings.json"
    Settings(path).update("queue", {"aging_s": 60})
    data = json.loads(path.read_text())
    data["queue"]["aging_s"] = 77
    path.write_text(json.dumps(data))
    assert Settings(path).get("queue", "aging_s") == 77
    path.write_bytes(b"\0" * 300)                                                     # what a power cut leaves
    assert Settings(path).get("queue", "aging_s") == 77


def test_damaged_settings_without_a_copy_are_said_too(tmp_path):
    from app.config import DEFAULTS, Settings
    path = tmp_path / "settings.json"
    path.write_text('["not", "settings"]')
    s = Settings(path)
    assert s.all() == DEFAULTS and "default settings" in s.problem and len(list(tmp_path.glob("settings.damaged-*"))) == 1


def test_a_setting_that_cannot_be_saved_is_not_half_changed(tmp_path, monkeypatch):
    from app.config import Settings
    s = Settings(tmp_path / "settings.json")
    s.update("queue", {"aging_s": 60})
    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(OSError):
        s.update("queue", {"aging_s": 90})
    assert s.get("queue", "aging_s") == 60 and Settings(tmp_path / "settings.json").get("queue", "aging_s") == 60


def test_two_at_once_store_the_same_file(hub):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:
        shas = set(pool.map(lambda _: blobs.store(b"the same" * 100_000), range(40)))
    assert shas == {hashlib.sha256(b"the same" * 100_000).hexdigest()}
    assert [p.name for p in blobs.path(*shas).parent.iterdir()] == [*shas]
