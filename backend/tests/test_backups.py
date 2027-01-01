"""Backups and the way back (0.133.0, tools/hub_update.py). The check of 2026-12-25 read in the code that a rollback
whose safety copy failed left the Hub stopped, that the data was deleted before the backup was unpacked, and that there
was a backup only when there was an update. docker and git are faked; the archives, the database and the files are real."""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import tarfile
import threading

import pytest

from .test_hub_update import args, hu  # noqa: F401 - the updater with git and the disk faked

NOW, THEN = "b" * 40, "a" * 40


@pytest.fixture
def hub(hu, monkeypatch):  # noqa: F811
    """A Hub with data in it, and docker and git that note what they are asked."""
    hu.services_up = True
    hu.images = {"now": {"hub": "sha256:new", "llm": "sha256:llm"}, "here": {"sha256:new", "sha256:old", "sha256:llm"}}
    hu.tags = {"hub": "sha256:new", "llm": "sha256:llm"}
    hu.head = NOW
    hu.fail = set()

    def git(*a):
        hu.calls.append(("git", *a))
        if a[:2] == ("reset", "--hard"):
            hu.head = a[2]
        return subprocess.CompletedProcess(a, 0, hu.head + "\n" if a[0] == "rev-parse" else "", "")

    def compose(*a, check=False, **k):
        hu.calls.append(("compose", *a))
        bad = a[0] in hu.fail
        if a[0] == "stop":
            hu.services_up = False
        if a[0] == "up" and not bad:
            hu.services_up = True
        if a[0] == "build" and not bad:
            hu.tags.update({svc: f"built:{hu.head[0]}" for svc in a[1:]})
        if bad and check:
            raise hu.Stop(f"compose {a[0]} failed")
        return subprocess.CompletedProcess(a, 1 if bad else 0, "", "")

    def run(cmd, check=False, **k):
        hu.calls.append(("run", *cmd))
        if cmd[:2] == ["docker", "tag"]:
            hu.tags[cmd[3].removeprefix("slq-hub-").removeprefix("docker.io/searxng/").split(":")[0]] = cmd[2]
        ok = cmd[:3] != ["docker", "image", "inspect"] or cmd[3] in hu.images["here"]
        return subprocess.CompletedProcess(cmd, 0 if ok else 1, "", "")
    monkeypatch.setattr(hu, "git", git)
    monkeypatch.setattr(hu, "compose", compose)
    monkeypatch.setattr(hu, "run", run)
    monkeypatch.setattr(hu, "image_id", lambda svc, tag: hu.tags.get(svc) if tag == "latest" else None)
    monkeypatch.setattr(hu, "preflight", lambda *a, **k: "main")
    monkeypatch.setattr(hu, "wait_healthy", lambda t: hu.services_up)
    monkeypatch.setattr(hu, "show_log", lambda *a: None)
    monkeypatch.setattr(hu, "quiet_signals", lambda: None)
    monkeypatch.setattr(hu, "read_version_at", lambda ref="HEAD": "0.133.0" if hu.head == NOW else "0.132.0")
    monkeypatch.setattr(hu, "LOCK_MARK", b"pytest")
    monkeypatch.setattr(hu.os, "geteuid", lambda: 0)
    fill(hu, "then")
    return hu


def fill(hu, when: str) -> None:  # noqa: F811
    data = hu.HUB_ROOT / "data"
    (data / "workspace" / "chats" / "1").mkdir(parents=True, exist_ok=True)
    (data / "logs").mkdir(exist_ok=True)
    (data / "workspace" / "chats" / "1" / f"{when}.txt").write_text(when)
    (data / "settings.json").write_text(json.dumps({"when": when}))
    (data / "logs" / "hub.log").write_text(when)
    con = sqlite3.connect(data / "hub.db")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS notes (t TEXT)")
    con.execute("DELETE FROM notes")
    con.execute("INSERT INTO notes VALUES (?)", (when,))
    con.commit()
    con.close()


def state(hu) -> tuple:  # noqa: F811
    """What the data says: the settings, the database, the chat's files, and the log that is never replaced."""
    data = hu.HUB_ROOT / "data"
    con = sqlite3.connect(data / "hub.db")
    try:
        note = con.execute("SELECT t FROM notes").fetchone()[0]
    finally:
        con.close()
    return (json.loads((data / "settings.json").read_text())["when"], note,
            sorted(p.name for p in (data / "workspace" / "chats" / "1").iterdir()), (data / "logs" / "hub.log").read_text())


def backup_then(hu) -> str:  # noqa: F811
    """An update's backup of the older version; the data has moved on since."""
    hu.make_backup("2026-12-01_120000_0.132.0", {"commit": THEN, "version": "0.132.0", "created": "2026-12-01T12:00:00",
                                                 "images": {"hub": "sha256:old", "llm": "sha256:llm"}})
    fill(hu, "now")
    (hu.HUB_ROOT / "data" / "workspace" / "chats" / "1" / "then.txt").unlink()
    hu.calls.clear()
    return "2026-12-01_120000_0.132.0"


def as_it_was(hu) -> bool:  # noqa: F811
    left = [p.name for p in (hu.HUB_ROOT / "data").iterdir() if p.name.startswith(".re")]
    return (hu.services_up and hu.head == NOW and hu.tags == hu.images["now"] and not left
            and state(hu) == ("now", "now", ["now.txt"], "now") and not hu.lock_file().exists())


# ---------------------------------------------------------------- the way back

def test_a_rollback_brings_back_code_images_and_data(hub, capsys):
    backup_then(hub)
    assert hub.cmd_rollback(args(backup=None)) == 0
    assert hub.head == THEN and hub.tags == {"hub": "sha256:old", "llm": "sha256:llm"} and hub.services_up
    assert state(hub) == ("then", "then", ["then.txt"], "now")                    # (the logs are not in a backup)
    assert not [p.name for p in (hub.HUB_ROOT / "data").iterdir() if p.name.startswith(".re")]
    order = [c[1] if c[0] == "compose" else c[0] for c in hub.calls if c[0] == "compose" or c[:2] == ("git", "reset")]
    assert order == ["git", "stop", "up"]                                         # stopped only for the change itself
    # the state from before is a backup too, and the way back to it
    safety = next(b["name"] for b in hub.list_backups(hub.backup_dir()) if b["name"].endswith("-before-rollback"))
    assert safety in capsys.readouterr().out
    assert hub.cmd_rollback(args(backup=None)) == 0                               # (without a name: the newest of them)
    assert hub.head == NOW and hub.tags == hub.images["now"] and state(hub) == ("now", "now", ["now.txt"], "now")


def test_a_rollback_whose_safety_copy_fails_starts_the_hub_again(hub, monkeypatch, capsys):
    """A full disk: the Hub was stopped, the copy failed, and that was it - no Hub."""
    backup_then(hub)
    real = hub.make_backup

    def full(name, info, running=False):
        if name.endswith("-before-rollback"):
            raise hub.Stop("the backup of /srv/slq-hub/data failed: [Errno 28] No space left on device")
        return real(name, info, running)
    monkeypatch.setattr(hub, "make_backup", full)
    with pytest.raises(hub.Stop, match="started again as it was"):
        hub.cmd_rollback(args(backup=None))
    assert as_it_was(hub) and "No space left" in capsys.readouterr().out


@pytest.mark.parametrize("damage", ["cut", "a byte", "not a backup", "no database"])
def test_a_damaged_backup_is_found_before_anything_is_stopped(hub, damage):
    name = backup_then(hub)
    path = hub.backup_dir() / f"{name}.tar.gz"
    whole = path.read_bytes()
    if damage == "cut":
        path.write_bytes(whole[: len(whole) // 2])
    elif damage == "a byte":
        path.write_bytes(whole[:-6] + bytes([whole[-6] ^ 255]) + whole[-5:])      # (in the checksum at its end)
    elif damage == "not a backup":
        path.write_bytes(b"hello")
    else:
        with tarfile.open(path, "w:gz") as tar:
            tar.add(hub.HUB_ROOT / "data" / "settings.json", arcname="./settings.json")
    with pytest.raises(hub.Stop, match="Nothing was changed"):
        hub.cmd_rollback(args(backup=name))
    assert as_it_was(hub) and not [c for c in hub.calls if c[0] == "compose" or c[:2] == ("git", "reset")]


def test_a_backup_that_cannot_be_unpacked_leaves_the_data(hub, monkeypatch):
    name = backup_then(hub)
    real = tarfile.TarFile.extractall

    def cut(self, path, *a, **k):
        real(self, path, members=[m for m in self.getmembers() if m.name in (".", "./settings.json")], filter="tar")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(tarfile.TarFile, "extractall", cut)
    with pytest.raises(hub.Stop, match="started again as it was"):
        hub.cmd_rollback(args(backup=name))
    assert as_it_was(hub)
    monkeypatch.setattr(tarfile.TarFile, "extractall", real)
    rename, n = os.rename, []

    def once(a, b):                                          # ... nor one that cannot be put in place
        n.append(a)
        if len(n) == 3:
            raise OSError(5, "Input/output error")
        rename(a, b)
    with monkeypatch.context() as m:
        m.setattr(hub.os, "rename", once)
        with pytest.raises(hub.Stop, match="data is as it was"):
            hub.restore_data(name)
    assert len(n) == 5 and state(hub) == ("now", "now", ["now.txt"], "now")          # (two moved, and moved back)
    hub.restore_data(name)                                   # what it left in the way is no hindrance
    assert state(hub) == ("then", "then", ["then.txt"], "now")


def test_no_room_to_go_back_is_said_while_the_hub_runs(hub, monkeypatch):
    name = backup_then(hub)
    monkeypatch.setattr(hub, "free_space", lambda path=None: 1024 ** 3)
    with pytest.raises(hub.Stop, match="Nothing was changed"):
        hub.cmd_rollback(args(backup=name))
    assert as_it_was(hub) and not [c for c in hub.calls if c[0] == "compose"]


def test_an_old_image_that_is_gone_is_built_while_the_hub_runs(hub):
    name = backup_then(hub)
    hub.images["here"].discard("sha256:old")
    hub.fail = {"build"}
    with pytest.raises(hub.Stop, match="Nothing was stopped"):
        hub.cmd_rollback(args(backup=name))
    assert as_it_was(hub) and not [c for c in hub.calls if c[:2] == ("compose", "stop")]
    hub.fail, hub.calls[:] = set(), []
    assert hub.cmd_rollback(args(backup=name)) == 0
    compose = [c[1:] for c in hub.calls if c[0] == "compose"]
    assert compose[:2] == [("build", "hub"), ("stop",)] and hub.tags["hub"] == "built:a"        # only the one that is gone


def test_no_rollback_while_an_update_is_at_work(hub):
    backup_then(hub)
    hub.write_lock({"new_version": "0.134.0", "old": NOW, "old_version": "0.133.0"}, "building")
    with pytest.raises(hub.Stop, match="an update to 0.134.0 is building"):
        hub.cmd_rollback(args(backup=None))


def test_after_a_version_that_does_not_start_the_old_one_does_in_any_case(hub, monkeypatch, capsys):
    """put_back, after a failed update: with a damaged backup the old version starts on the data there is; with no room
    to unpack it beside the data, over it."""
    name = backup_then(hub)
    images = {"hub": "sha256:old", "llm": "sha256:llm"}
    path = hub.backup_dir() / f"{name}.tar.gz"
    whole = path.read_bytes()
    path.write_bytes(whole[:200])
    assert hub.put_back(THEN, images, name, 5)
    assert hub.head == THEN and hub.services_up and state(hub)[0] == "now" and "is damaged" in capsys.readouterr().out
    path.write_bytes(whole)
    monkeypatch.setattr(hub, "free_space", lambda path=None: 1000)
    assert hub.put_back(THEN, images, name, 5) and state(hub) == ("then", "then", ["then.txt"], "now")


# ---------------------------------------------------------------- one while the Hub runs

def test_a_backup_while_the_hub_works_is_whole(hub):
    """Rows written and files made, changed and deleted all the while: the archive unpacks, its database is sound and of
    one moment, and nothing in the data was touched."""
    data = hub.HUB_ROOT / "data"
    con = sqlite3.connect(data / "hub.db")
    con.execute("CREATE TABLE pairs (a INTEGER, b INTEGER)")
    con.commit()
    con.close()
    for i in range(300):
        (data / "workspace" / f"f{i:03}.bin").write_bytes(os.urandom(20_000))
    stop, going = threading.Event(), threading.Event()

    def busy():
        con = sqlite3.connect(data / "hub.db", timeout=30)
        i = 0
        while not stop.is_set():
            i += 1
            con.execute("INSERT INTO pairs VALUES (?, 0)", (i,))           # two steps of one change: never half of it
            con.execute("UPDATE pairs SET b = ? WHERE a = ?", (i, i))
            con.commit()
            f = data / "workspace" / f"f{i % 300:03}.bin"
            (f.write_bytes(os.urandom(i % 9000)) if i % 3 else f.unlink(missing_ok=True))
            if i == 20:
                going.set()
        con.close()
    worker = threading.Thread(target=busy)
    worker.start()
    going.wait(20)
    try:
        tar = hub.make_backup("n1-daily", {"version": "0.133.0"}, running=True)
    finally:
        stop.set()
        worker.join()
    assert hub.check_archive("n1-daily") > 0
    out = hub.HUB_ROOT / "out"
    with tarfile.open(tar) as t:
        names = t.getnames()
        t.extractall(out, filter="tar")
    assert names.count("./hub.db") == 1 and not [n for n in names if "hub.db-" in n or "/logs" in n or ".part" in n]
    con = sqlite3.connect(out / "hub.db")
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    rows, half = con.execute("SELECT COUNT(*), SUM(a != b) FROM pairs").fetchone()
    con.close()
    assert rows and not half
    assert (out / "settings.json").is_file() and (out / "workspace" / "chats" / "1" / "then.txt").read_text() == "then"


def test_the_nightly_ones_do_not_push_out_an_updates(hub, monkeypatch):
    (hub.HUB_ROOT / ".env").write_text("HUB_BACKUP_DAILY=2\n")
    monkeypatch.setattr(hub, "ENV_FILE", hub.HUB_ROOT / ".env")
    backup_then(hub)
    stamps = iter(f"2026-12-{d:02}_042000" for d in range(2, 20))
    monkeypatch.setattr(hub, "stamp", lambda now=None: next(stamps))
    for _ in range(4):
        assert hub.cmd_backup(args(nightly=True)) == 0
    assert hub.cmd_backup(args(nightly=False)) == 0                                            # one by hand
    names = [b["name"] for b in hub.list_backups(hub.backup_dir())]
    assert names == ["2026-12-06_042000_0.133.0-by-hand", "2026-12-05_042000_0.133.0-daily",
                     "2026-12-04_042000_0.133.0-daily", "2026-12-01_120000_0.132.0"]
    assert hub.services_up and not [c for c in hub.calls if c[0] == "compose"]                 # the Hub ran on
    assert hub.prune_backups(1) == []
    # without a name, a rollback goes back to the version before the update - not to last night
    assert hub.cmd_rollback(args(backup=None)) == 0 and hub.head == THEN
    # what Settings -> System reads
    note = json.loads((hub.HUB_ROOT / "data" / "backups.json").read_text())
    assert note["same_disk"] is True and note["problem"] == "" and note["keep_daily"] == 2
    assert [b["kind"] for b in note["backups"]] == ["before a rollback", "by hand", "daily", "daily", "update"] or \
        sorted(b["kind"] for b in note["backups"]) == ["before a rollback", "by hand", "daily", "daily", "update"]


def test_a_nightly_backup_that_cannot_be_made_says_why_and_keeps_the_others(hub, monkeypatch):
    name = backup_then(hub)
    monkeypatch.setattr(hub, "free_space", lambda path=None: 5 * 1024 ** 3)
    with pytest.raises(hub.Stop, match="only 5.0 GB is free"):
        hub.cmd_backup(args(nightly=True))
    assert "only 5.0 GB" in json.loads((hub.HUB_ROOT / "data" / "backups.json").read_text())["problem"]
    left = [10 ** 12] + [5 * 1024 ** 3] * 50                         # the disk fills while it is written
    monkeypatch.setattr(hub, "free_space", lambda path=None: left.pop(0))
    (hub.HUB_ROOT / "data" / "film.bin").write_bytes(os.urandom(70 * 1024 ** 2))
    with pytest.raises(hub.Stop, match="would be left for the Hub"):
        hub.cmd_backup(args(nightly=True))
    monkeypatch.setattr(hub, "free_space", lambda path=None: 10 ** 12)
    data = hub.HUB_ROOT / "data" / "hub.db"
    data.write_bytes(data.read_bytes()[:4096] + b"\x55" * 8192)      # a damaged database is said, not backed up
    with pytest.raises(hub.Stop):
        hub.cmd_backup(args(nightly=True))
    assert [b["name"] for b in hub.list_backups(hub.backup_dir())] == [name]
    assert sorted(p.name for p in hub.backup_dir().iterdir()) == [f"{name}.json", f"{name}.tar.gz"]
    monkeypatch.setattr(hub, "read_env", lambda path=None: {"HUB_BACKUP_DAILY": "0"})
    hub.calls.clear()
    assert hub.cmd_backup(args(nightly=True)) == 0 and not hub.calls                            # off


def test_a_backup_is_for_root_alone(hub):
    """settings.json in it has the tokens; it was made 0644 in a folder anybody could open."""
    hub.make_backup("b1", {"version": "0.133.0"})
    where = hub.backup_dir()
    assert stat.S_IMODE(where.stat().st_mode) == 0o700
    assert {stat.S_IMODE(p.stat().st_mode) for p in where.iterdir()} == {0o600}


def test_the_timer_comes_with_an_update(hub, monkeypatch, tmp_path):
    units = tmp_path / "units"
    units.mkdir()
    monkeypatch.setattr(hub.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert hub.sync_timer(units).startswith("every night, the last 3 kept")
    service = (units / "slq-hub-backup.service").read_text()
    assert f"ExecStart=/usr/bin/python3 {hub.ROOT}/tools/hub_update.py backup --nightly" in service and "@" not in service
    asked = [c[1:] for c in hub.calls if c[0] == "run"]
    assert asked == [("systemctl", "daemon-reload"), ("systemctl", "enable", "--now", "slq-hub-backup.timer")]
    hub.calls.clear()
    hub.sync_timer(units)                                                                       # nothing new: no reload
    assert [c[1:] for c in hub.calls if c[0] == "run"] == [("systemctl", "enable", "--now", "slq-hub-backup.timer")]
    monkeypatch.setattr(hub, "read_env", lambda path=None: {"HUB_BACKUP_DAILY": "0"})
    hub.calls.clear()
    assert hub.sync_timer(units).startswith("off")
    assert [c[1:] for c in hub.calls if c[0] == "run"] == [("systemctl", "disable", "--now", "slq-hub-backup.timer")]
    parsed = {}
    monkeypatch.setattr(hub, "cmd_backup", lambda a: parsed.setdefault("a", a) and 0)
    hub.main(["backup", "--nightly"])
    assert parsed["a"].nightly is True


def test_status_names_every_service(hub, monkeypatch, capsys):
    monkeypatch.setattr(hub, "compose", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, "sandbox\nhub\ndialogue\nllm\ntrainer\nsearxng\nspeech\ncomfyui\n" if a[:2] == ("config", "--services") else "",
        ""))
    assert hub.services() == ["hub", "llm", "comfyui", "speech", "dialogue", "trainer", "searxng", "sandbox"]
    monkeypatch.setattr(hub, "container_state", lambda svc="hub": "running")
    monkeypatch.setattr(hub, "answers", lambda: True)
    monkeypatch.setattr(hub, "report_ways_out", lambda: True)
    assert hub.cmd_status(args()) == 0
    said = capsys.readouterr().out
    assert "dialogue: running" in said and "trainer : running" in said and "on the same disk as the data" in said


def test_root_reading_the_database_leaves_the_hub_its_files(hub):
    """The nightly backup opens hub.db as root while the Hub, uid 1000, writes it: the -wal and -shm that appear are the
    Hub's, or it could not write again."""
    if os.getuid() != 0:
        pytest.skip("needs root")
    data = hub.HUB_ROOT / "data"
    for p in (data, *data.iterdir()):
        os.chown(p, 1000, 1000)
    for p in hub.HUB_ROOT.parents:
        if str(p).startswith("/tmp/"):
            p.chmod(0o755)
    hub.HUB_ROOT.chmod(0o755)
    seen = []
    real = sqlite3.connect

    def watched(*a, **k):
        con = real(*a, **k)
        if "mode=ro" in str(a[0]):
            con.execute("SELECT COUNT(*) FROM notes").fetchone()
            seen.extend((p.name, p.stat().st_uid) for p in data.glob("hub.db-*"))
        return con
    hub.sqlite3.connect, was = watched, hub.sqlite3.connect
    try:
        hub.make_backup("n-daily", {}, running=True)
    finally:
        hub.sqlite3.connect = was
    assert seen and {uid for _, uid in seen} == {1000}
    code = ("import sqlite3, sys; c = sqlite3.connect(sys.argv[1]); c.execute(\"INSERT INTO notes VALUES ('hub')\"); "
            "c.commit()")
    r = subprocess.run(["python3", "-c", code, str(data / "hub.db")], user=1000, group=1000, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- SearXNG, which is pulled and not built (0.133.1)

def test_a_searxng_that_does_not_answer_gives_way_to_the_one_before(hub, monkeypatch, capsys):
    monkeypatch.setattr(hub, "POLL", 0)
    here = {"latest": "sha256:newest", "rollback": "sha256:before"}
    monkeypatch.setattr(hub, "image_id", lambda svc, tag: here[tag] if svc == "searxng" else None)
    answers = [1, 1, 0]                                                         # it needs a moment to start
    real = hub.compose
    monkeypatch.setattr(hub, "compose", lambda *a, **k: subprocess.CompletedProcess(a, answers.pop(0), "", "")
                        if a[0] == "exec" else real(*a, **k))
    hub.check_search()
    assert not answers and capsys.readouterr().out == "" and not [c for c in hub.calls if c[:2] == ("run", "docker")]
    answers[:] = [1] * 1000
    hub.check_search(timeout=0.01)
    assert hub.tags["searxng"] == "sha256:before" and ("compose", "up", "-d", "searxng") in hub.calls
    assert "the one from before is back" in capsys.readouterr().out
    hub.calls.clear()
    here["latest"] = "sha256:before"                                            # no other to go back to
    hub.check_search(timeout=0.01)
    assert "does not answer" in capsys.readouterr().out and not [c for c in hub.calls if c[0] == "run"]


def test_searxngs_image_is_kept_as_the_built_ones_are(hub, monkeypatch, capsys):
    monkeypatch.setattr(hub, "read_env", lambda: {"SEARXNG_TAG": "2026.12.29-66aa12c6f"})
    assert hub.image_ref("searxng", "latest") == "docker.io/searxng/searxng:2026.12.29-66aa12c6f"
    assert hub.image_ref("searxng", "rollback") == "slq-hub-searxng:rollback"
    assert hub.image_ref("hub", "latest") == "slq-hub-hub:latest"
    name = backup_then(hub)
    info = json.loads((hub.backup_dir() / f"{name}.json").read_text())
    info["images"]["searxng"] = "sha256:gone"                                   # nobody can build that one
    (hub.backup_dir() / f"{name}.json").write_text(json.dumps(info))
    assert hub.cmd_rollback(args(backup=name)) == 0
    assert not [c for c in hub.calls if c[:2] == ("compose", "build")] and "searxng" not in hub.tags
    assert "the one that is here stays" in capsys.readouterr().out
