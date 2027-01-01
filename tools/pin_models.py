#!/usr/bin/env python3
"""Pin the catalog's model files (0.133.1): which commit of its repository each one comes from, its exact size and its
SHA-256, asked of Hugging Face and written to backend/app/catalog/pins.json. The Hub and tools/models.py download that
commit and check what came against it.

    python3 tools/pin_models.py            what is new in the catalog, and files that have no pin yet
    python3 tools/pin_models.py --check    say what has changed on Hugging Face since; write nothing
    python3 tools/pin_models.py --move ID  take the newest version of one model's files (after trying it)

Run it on a machine that reaches huggingface.co, after the catalog got a model. A file the catalog takes from a fixed
revision ("url") is pinned there. A model's files do not move by themselves: --move is a decision. Standard library
only; HF_TOKEN is sent along when it is set.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "backend" / "app" / "catalog" / "models.json"
PINS = CATALOG.with_name("pins.json")
HF = "https://huggingface.co"
URL = re.compile(r"^https://huggingface\.co/(?P<repo>[^/]+/[^/]+)/resolve/(?P<rev>[0-9a-f]{40})/(?P<path>[^?]+)")
SMALL = 64 * 1024 * 1024            # a file without a stored SHA-256 (not in LFS) is fetched and hashed, up to this


def get(url: str) -> bytes:
    headers = {"User-Agent": "slq-hub-pins/1"}
    if os.environ.get("HF_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['HF_TOKEN']}"
    for wait in (20, 40, 80, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
                return r.read(SMALL + 1)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or not wait:                 # 429: asked too often, which a first run does
                raise
            time.sleep(wait)
    raise AssertionError("not reached")


def wanted(catalog: dict) -> list[dict]:
    """Every file of the catalog that is on Hugging Face: {model, repo, path, rev: the one its url names}."""
    out = []
    for entries in catalog.values():
        for e in entries if isinstance(entries, list) else []:
            for f in e.get("files", []):
                m = URL.match(f.get("url") or "")
                if m:
                    out.append({"model": e["id"], "repo": m["repo"], "path": m["path"], "rev": m["rev"]})
                elif f.get("repo") and not f.get("url"):
                    out.append({"model": e["id"], "repo": f["repo"], "path": f["path"], "rev": None})
    return out


def listing(repo: str, rev: str | None) -> tuple[str, dict[str, dict]]:
    """A repository at a commit (its newest without one): the commit, and its files with size and SHA-256 (None for one
    that is not in LFS)."""
    d = json.loads(get(f"{HF}/api/models/{repo}{f'/revision/{rev}' if rev else ''}?blobs=true"))
    return d["sha"], {s["rfilename"]: {"size": s.get("size"), "sha256": (s.get("lfs") or {}).get("sha256")}
                      for s in d["siblings"]}


def pin(repo: str, rev: str, path: str, found: dict) -> dict:
    if found["sha256"]:
        return {"rev": rev, "size": found["size"], "sha256": found["sha256"]}
    data = get(f"{HF}/{repo}/resolve/{rev}/{urllib.parse.quote(path)}")
    if len(data) != found["size"]:
        raise SystemExit(f"{repo}/{path}: {len(data)} bytes came, {found['size']} are there")
    return {"rev": rev, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--check", action="store_true")
    p.add_argument("--move", metavar="ID", action="append", default=[])
    args = p.parse_args(argv)
    files = wanted(json.loads(CATALOG.read_text(encoding="utf-8")))
    unknown = set(args.move) - {f["model"] for f in files}
    if unknown:
        raise SystemExit(f"not in the catalog: {', '.join(sorted(unknown))}")
    old = json.loads(PINS.read_text(encoding="utf-8"))["files"] if PINS.is_file() else {}
    new: dict[str, dict] = {}
    seen: dict[tuple, tuple] = {}
    bad = 0
    for f in files:
        key = f"{f['repo']}/{f['path']}"
        if key in new:                                      # another model's too
            continue
        have = old.get(key) if not f["rev"] or (old.get(key) or {}).get("rev") == f["rev"] else None
        if have and not args.check and f["model"] not in args.move:
            new[key] = have
            continue
        at = (f["repo"], f["rev"])
        try:
            if at not in seen:
                seen[at] = listing(*at)
            rev, there = seen[at]
            if f["path"] not in there:
                raise KeyError(f"no {f['path']} there any more")
            now = pin(f["repo"], rev, f["path"], there[f["path"]])
        except (urllib.error.URLError, KeyError, ValueError) as exc:
            print(f"  [FAIL] {key}: {exc}")
            bad += 1
            if have:
                new[key] = have
            continue
        if have and have["sha256"] != now["sha256"]:
            print(f"  {'changed' if args.check else 'moved  '} {key} ({f['model']}): {have['size']} -> {now['size']} bytes")
        elif not have:
            print(f"  new     {key} ({f['model']}): {now['size']} bytes at {now['rev'][:10]}")
        # the same file in a later commit: the pin stays where it was tried
        new[key] = have if have and have["sha256"] == now["sha256"] else now
    if args.check:
        print(f"{len(files)} files looked at, {bad} could not be")
        return 1 if bad else 0
    PINS.write_text(json.dumps({"made": date.today().isoformat(), "files": dict(sorted(new.items()))}, indent=1) + "\n",
                    encoding="utf-8")
    print(f"{len(new)} files pinned in {PINS.name}, {bad} could not be")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
