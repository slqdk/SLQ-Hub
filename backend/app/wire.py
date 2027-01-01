"""What the Hub sends holds up with any text in it (0.132.1).

* Json, utf8(): half an emoji in a tool call's arguments, or a file's name from an old archive, is something JSON can
  hold and UTF-8 cannot. One such character made the whole answer fail - a chat that would not open, a family member's
  answer whose page reconnected for ever. It goes out as "?".
* attachment(): a file's name in a Content-Disposition header, which takes only Latin-1 as it is: an en dash, a euro
  sign or an emoji in an attachment's name made its download fail (500).
"""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

from fastapi.responses import JSONResponse


def utf8(text: str) -> bytes:
    return text.encode("utf-8", "replace")


class Json(JSONResponse):
    """The app's JSON answers (main.create_app's default)."""

    def render(self, content: Any) -> bytes:
        return utf8(json.dumps(content, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":")))


def attachment(name: str) -> str:
    """Content-Disposition for a file to save under `name` (RFC 6266): the name as it is for every browser of today,
    and in plain letters for a client that reads only the old form."""
    name = "".join(c for c in name.replace("/", "_").replace("\\", "_") if c.isprintable()).strip() or "file"
    plain = "".join(c if c.isascii() and c != '"' else "_" for c in name)
    if plain == name:
        return f'attachment; filename="{name}"'
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(utf8(name), safe='')}"
