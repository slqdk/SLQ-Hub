"""What the Hub sends holds up with any text in it (0.132.1, app/wire.py): half an emoji in a tool call, a file's name
from an old archive, a dash or a euro sign in an attachment's name."""
from __future__ import annotations

import json
import re
from urllib.parse import unquote

import pytest

from app.api.common import ndjson, sse
from app.chats import store as chats
from app.wire import Json, attachment

from .test_agent import new_chat
from .test_people import add_person, client_from, sign_in, turn, user_msg


@pytest.mark.parametrize("name", ["Tilbud \u2013 pumpe.docx", "Pris 500 \u20ac.xlsx", "\U0001f384 jul.zip", "Blåbær.docx",
                                  "almindelig.zip"])
async def test_an_attachment_is_downloaded_under_its_own_name(signed_in, name):
    r = await signed_in.post("/hub/api/uploads", files={"file": (name, b"PK\x03\x04 data", "application/zip")})
    assert r.status_code == 200, r.text
    r = await signed_in.get(f"/hub/media/blob/{r.json()['sha']}", params={"download": "true"})
    assert r.status_code == 200 and r.content == b"PK\x03\x04 data"
    header = r.headers["content-disposition"]
    found = re.search(r"filename\*=UTF-8''(\S+)$", header)
    assert (unquote(found.group(1)) if found else re.search(r'filename="(.*)"$', header).group(1)) == name
    assert header.isascii() and header.startswith('attachment; filename="')


def test_a_name_cannot_end_the_header_or_name_a_folder():
    assert attachment('a"\r\nSet-Cookie: x=1/../b.txt') == \
        "attachment; filename=\"a_Set-Cookie: x=1_.._b.txt\"; filename*=UTF-8''a%22Set-Cookie%3A%20x%3D1_.._b.txt"
    assert attachment("") == 'attachment; filename="file"' and attachment("\udcf8\n") == 'attachment; filename="file"'


async def test_half_an_emoji_in_her_answer_does_not_hang_it(signed_in, app, fakes):
    """A page she asked for, with half an emoji in it: her browser lost the stream at that event, connected again and
    lost it again, for ever, and could not fetch the result either."""
    await add_person(signed_in)
    fakes.llama["replies"] = [
        {"tool_calls": [{"name": "artifact", "raw": '{"action": "create", "id": "jul", "title": "Jul \\ud83c", '
                                                    '"type": "html", "content": "<h1>Jul \\ud83c</h1>"}'}]},
        {"content": "Her er siden."}]
    async with client_from(app) as phone:
        await sign_in(phone)
        res = await turn(app, phone, {"title": "Jul", "messages": [user_msg("Lav en juleside")]})     # (its /result)
        assert res["status"] == "done" and res["artifacts"][0]["content"] == "<h1>Jul ?</h1>"
        r = await phone.get(f"/hub/api/device/turns/{res['id']}/events")
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith('data: {"')]
    assert events[-1]["type"] == "done" and any(e["type"] == "device_result" for e in events)
    assert next(e for e in events if e["type"] == "tool_call")["data"]["arguments"]["title"] == "Jul ?"


async def test_a_chat_opens_whatever_its_files_are_called(signed_in, app):
    """A turn that unpacked an old archive: its files' names are in the run's steps."""
    c = await new_chat(signed_in)
    chats.add_message(c["id"], "user", [{"type": "text", "text": "Pak den ud"}])
    chats.run_started("run_1", c["id"], "qwen3.8-27b")
    chats.run_finished("run_1", "done", [{"type": "files", "files": [{"path": "Bl\udce5b\udce6r.txt", "size": 1,
                                                                      "mime": "text/plain", "new": True}]}], {})
    r = await signed_in.get(f"/hub/api/chats/{c['id']}")
    assert r.status_code == 200 and "Bl?b?r.txt" in r.text


def test_the_model_apis_streams_too():
    assert sse({"x": "a\ud83d"}) == b'data: {"x": "a?"}\n\n' and ndjson({"x": "\udcf8"}) == b'{"x": "?"}\n'
    assert Json({"x": "\ud83d", "æ": None}).body == '{"x":"?","æ":null}'.encode()
