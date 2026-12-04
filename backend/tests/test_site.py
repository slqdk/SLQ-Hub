"""A page the assistant made, run in a new tab (0.117.0): Søren could read and download his Wolfenstein clone
(wolfenstein/index.html in the chat's folder) but not play it - the raw route's bare `sandbox` stops scripts. A
signed link serves the folder as a site: scripts on, in an opaque origin, no sign-in needed, never the Hub's."""
from __future__ import annotations

import time

import httpx
import pytest

from app.projects import routes as folder_routes

from .test_agent import new_chat


@pytest.fixture
async def anon(app):
    """A browser without the Hub's session - what a sandboxed page's own requests are (no cookie from an opaque
    origin). `client` is `signed_in` itself."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://hub") as c:
        yield c


async def _game(signed_in, app):
    c = await new_chat(signed_in)
    folder = app.state.hub.env.workspace_dir / "chats" / str(c["id"])
    (folder / "wolfenstein" / "js").mkdir(parents=True, exist_ok=True)
    (folder / "wolfenstein" / "index.html").write_text('<!DOCTYPE html><script src="js/game.js"></script>')
    (folder / "wolfenstein" / "js" / "game.js").write_text("console.log('ray cast')")
    (folder / "wolfenstein" / "style.css").write_text("body{background:#000}")
    (folder / "notes.md").write_text("# notes")
    return c, folder


async def test_a_page_runs_from_a_signed_link_with_scripts_but_not_as_the_hub(signed_in, anon, app):
    c, _ = await _game(signed_in, app)
    r = await signed_in.get(f"/hub/api/folders/chat/{c['id']}/site")
    assert r.status_code == 200 and r.json()["hours"] == 12
    base = r.json()["base"]
    assert base.startswith(f"/hub/media/site/chat/{c['id']}/") and base.endswith("/")
    # the page and what it links to, without a session (an opaque page sends no cookie with its own requests)
    page = await anon.get(base + "wolfenstein/index.html")
    assert page.status_code == 200 and page.text.startswith("<!DOCTYPE html>")
    assert page.headers["content-type"] == "text/html; charset=utf-8"
    policy = page.headers["content-security-policy"]
    assert policy.startswith("sandbox ") and "allow-scripts" in policy and "allow-pointer-lock" in policy
    assert "allow-same-origin" not in policy and "allow-top-navigation" not in policy
    assert page.headers["referrer-policy"] == "no-referrer" and page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["cache-control"] == "no-store" and page.headers["access-control-allow-origin"] == "*"
    js = await anon.get(base + "wolfenstein/js/game.js")
    assert js.status_code == 200 and js.headers["content-type"] == "text/javascript; charset=utf-8"
    css = await anon.get(base + "wolfenstein/style.css")
    assert css.headers["content-type"] == "text/css; charset=utf-8"
    # a folder is its index.html
    assert (await anon.get(base + "wolfenstein/")).text == page.text
    assert (await anon.get(base + "wolfenstein")).text == page.text


async def test_a_site_link_that_is_not_the_hubs_or_has_run_out_is_refused(signed_in, anon, app):
    c, _ = await _game(signed_in, app)
    base = (await signed_in.get(f"/hub/api/folders/chat/{c['id']}/site")).json()["base"]
    parts = base.strip("/").split("/")                   # hub media site chat <id> <exp> <sig>
    forged = "/" + "/".join(parts[:-1] + ["0" * 32]) + "/"
    assert (await anon.get(forged + "wolfenstein/index.html")).status_code == 403
    other = "/" + "/".join(parts[:4] + [str(int(parts[4]) + 1)] + parts[5:]) + "/"     # another chat, same signature
    assert (await anon.get(other + "wolfenstein/index.html")).status_code in (403, 404)
    old = folder_routes.site_base(app.state.hub.env.secret_key, "chat", c["id"], now=time.time() - 13 * 3600)
    r = await anon.get(old + "wolfenstein/index.html")
    assert r.status_code == 403 and "run out" in r.json()["detail"]


async def test_a_site_link_stays_in_its_folder_and_follows_no_link(signed_in, anon, app):
    c, folder = await _game(signed_in, app)
    secret = app.state.hub.env.workspace_dir / "secret.txt"
    secret.write_text("not yours")
    (folder / "wolfenstein" / "leak.txt").symlink_to(secret)
    base = (await signed_in.get(f"/hub/api/folders/chat/{c['id']}/site")).json()["base"]
    assert (await anon.get(base + "wolfenstein/leak.txt")).status_code in (400, 404)     # a link: refused
    for sneaky in ("../secret.txt", "wolfenstein/%2e%2e/%2e%2e/secret.txt", "wolfenstein/..%2f..%2fsecret.txt"):
        r = await anon.get(base + sneaky)
        assert r.status_code != 200 and "not yours" not in r.text, sneaky
    assert (await anon.get(base + "nothing-here.html")).status_code == 404
    # asking for a link is the owner's, like every folder route
    assert (await anon.get(f"/hub/api/folders/chat/{c['id']}/site")).status_code == 401
