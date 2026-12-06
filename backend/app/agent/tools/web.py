"""web_search (SearXNG) and web_fetch (SSRF-guarded, readable text)."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpx

from ... import netfetch
from ...chats import store as chats
from .base import Tool, ToolContext, ToolResult, clip, obj, register


async def web_search(ctx: ToolContext, args: dict) -> ToolResult:
    q = (args.get("query") or "").strip()
    if not q:
        return ToolResult("query is required", is_error=True)
    n = max(1, min(int(args.get("max_results") or ctx.settings.get("web", "search_results") or 8), 20))
    params = {"q": q, "format": "json"}
    if args.get("time_range") in ("day", "week", "month", "year"):
        params["time_range"] = args["time_range"]
    try:
        async with httpx.AsyncClient(timeout=20, transport=ctx.hub.transports.web) as c:
            r = await c.get(ctx.hub.env.searxng_url + "/search", params=params)
        r.raise_for_status()
        results = r.json().get("results") or []
    except (httpx.HTTPError, ValueError) as exc:
        return ToolResult(f"Search is not available ({exc.__class__.__name__}).", is_error=True)
    if not results:
        return ToolResult(f"No results for {q!r}.")
    lines = []
    for i, res in enumerate(results[:n], 1):
        snippet = re.sub(r"\s+", " ", res.get("content") or "").strip()[:300]
        date = f" ({res['publishedDate'][:10]})" if res.get("publishedDate") else ""
        lines.append(f"{i}. {res.get('title', '').strip()}{date}\n   {res.get('url')}\n   {snippet}")
    ctx.emit("sources", items=[{"title": r.get("title"), "url": r.get("url")} for r in results[:n]])
    return ToolResult(f"Results for {q!r}:\n" + "\n".join(lines) +
                      "\n\nFetch the pages that matter with web_fetch before relying on them.")


def html_to_text(html: str, url: str) -> str:
    try:
        import trafilatura
        text = trafilatura.extract(html, url=url, include_links=False, include_tables=True,
                                   output_format="markdown", favor_recall=True)
        if text and len(text) > 200:
            return text
    except Exception:  # noqa: BLE001 - fall back to plain stripping
        pass
    html = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    text = re.sub(r"&nbsp;", " ", text)
    return re.sub(r"\s+\n", "\n", re.sub(r"[ \t]+", " ", text)).strip()


# 0.130.4 (chat 366): a platform for under a boot from its shop page - the page's text says "rund snude", its pictures
# show the sole rising at the toe, and the model saw only the text: the pictures' addresses went with the HTML. A page
# now names the pictures it shows of its subject - its share picture (og:image) first - so one can be fetched and seen.
PICTURES = 8
PICTURE_FILE = re.compile(r"\.(?:jpe?g|png|webp|avif|gif)(?:$|[?#])", re.I)
NOT_A_PICTURE = re.compile(r"logo|icon|sprite|favicon|placeholder|spinner|loader|pixel|blank|badge|flag|rating|"
                           r"trust|payment|avatar|emoji|header|banner|e-?maerket", re.I)
# 0.130.5 (chat 367, dansk.dk): its list began with the e-maerket header banner, named each photo twice (the
# <picture>'s .webp and the <img>'s .png) and filled up with 80 x 80 thumbnails of the other colours.
THUMB = re.compile(r"/(\d{2,4})/\1/|[_/-](\d{2,4})x(\d{2,4})[._/-]", re.I)
SAME_PICTURE = re.compile(r"(?:_(?:png|jpe?g|webp|avif))?\.(?:png|jpe?g|webp|avif|gif)$", re.I)


def _small(url: str) -> bool:
    """A thumbnail by its address: /80/80/ or _150x150. - both sides under 200 px."""
    m = THUMB.search(url.split("?", 1)[0])
    if not m:
        return False
    sides = [int(v) for v in m.groups() if v]
    return max(sides) < 200


class _Pictures(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.shared: list[str] = []                   # og:image, twitter:image, image_src: what the page shows first
        self.shown: list[str] = []                    # <img>, <source>: in the page's order

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta" and (a.get("property") or a.get("name") or "").lower() in (
                "og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src"):
            self.shared.append(a.get("content", ""))
        elif tag == "link" and a.get("rel", "").lower() == "image_src":
            self.shared.append(a.get("href", ""))
        elif tag in ("img", "source"):
            if any(a.get(k, "").isdigit() and int(a[k]) < 80 for k in ("width", "height")):
                return                                # an icon by its own measure
            for key in ("data-zoom-image", "data-large", "data-src", "src", "data-srcset", "srcset"):
                v = a.get(key, "").strip()
                if v and not v.startswith("data:"):     # a srcset's last is its largest: "a.jpg 320w, b.jpg 1500w"
                    self.shown.append(re.split(r",\s+", v)[-1].strip().split(" ")[0] if "srcset" in key else v)
                    break


def page_pictures(html: str, url: str, limit: int = PICTURES) -> list[str]:
    """The pictures a page shows: its own share picture first, then the pictures in it - absolute addresses, each
    once, photos only (no SVG, no data: addresses, no logos, icons or payment badges), at most `limit`."""
    p = _Pictures()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001 - a page too broken to read for pictures still has its text
        pass
    out: list[str] = []
    seen: dict[str, int] = {}
    for raw in p.shared + p.shown:
        if not raw:
            continue
        full = urljoin(url, raw.strip())
        name = full.split("?", 1)[0].rsplit("/", 1)[-1]
        # one picture whatever its host's www. or its format: a.png, www.../a.png and a_png.webp are the same
        same = SAME_PICTURE.sub("", re.sub(r"^https?://(?:www\.)?", "", full.split("?", 1)[0]))
        if same in seen:                              # the same photo again: a PNG or JPEG over a WebP or AVIF
            at = seen[same]
            if re.search(r"\.(?:webp|avif)$", out[at].split("?", 1)[0], re.I) and \
                    re.search(r"\.(?:png|jpe?g)$", full.split("?", 1)[0], re.I):
                out[at] = full
            continue
        if not full.startswith(("http://", "https://")) or NOT_A_PICTURE.search(name):
            continue
        if not PICTURE_FILE.search(full) and raw not in p.shared:
            continue                                  # an <img> of a script or an SVG; a share picture is one
        if _small(full):
            continue                                  # a thumbnail: the same photos come bigger, or other things
        if len(out) >= limit:
            continue                                  # full, but a PNG of one already in may still come
        seen[same] = len(out)
        out.append(full)
    return out


async def web_fetch(ctx: ToolContext, args: dict) -> ToolResult:
    url = (args.get("url") or "").strip()
    max_chars = max(1000, min(int(args.get("max_chars") or ctx.settings.get("web", "fetch_max_chars") or 30000),
                              150_000))
    extra = netfetch.blocked_networks(ctx.hub)
    from .. import internet
    from ..loop import always_allowed
    owner = getattr(ctx.engine, "device", None) is None
    rule = internet.redirect_rule(ctx.settings, url, always_allowed if owner else (lambda key: False))
    try:
        data, ctype, final = await netfetch.fetch(url, extra_blocked=extra, transport=ctx.hub.transports.web,
                                                  skip_check=ctx.hub.transports.web is not None, redirect_ok=rule)
    except netfetch.Redirected as r:
        return ToolResult(f"{url} redirects to {r.url}, on another site. The user is asked before each site, so it "
                          f"was not followed: fetch {r.url} with web_fetch if you need that page.")
    except netfetch.FetchError as exc:
        return ToolResult(str(exc), is_error=True)
    except httpx.HTTPError as exc:
        return ToolResult(f"Could not fetch {url} ({exc.__class__.__name__}).", is_error=True)
    ctype = ctype.lower()
    if ctype.startswith("image/"):
        up = chats.save_upload(data, final.rsplit("/", 1)[-1][:80] or "image", ctype.split(";")[0])
        return ToolResult(f"The image at {final} is shown below.", images=[{"sha": up["sha"], "mime": up["mime"]}])
    pictures: list[str] = []
    if "pdf" in ctype or final.lower().endswith(".pdf"):
        import pymupdf
        doc = pymupdf.open(stream=data, filetype="pdf")
        text = "\n".join(f"--- page {i + 1} ---\n{p.get_text()}" for i, p in enumerate(doc))
    elif "html" in ctype or data.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        html = data.decode("utf-8", "replace")
        text = html_to_text(html, final)
        pictures = page_pictures(html, final)
    else:
        text = data.decode("utf-8", "replace")
    text, cut = clip(text, max_chars)
    shown = ("\n\nPictures on the page (web_fetch one to see it):\n" + "\n".join(pictures)) if pictures else ""
    return ToolResult(f"Content of {final}:\n\n{text}" + ("\n\n(cut to fit; ask for more with max_chars)" if cut else "")
                      + shown)


SEARCH_TEXT = ("Search the web (SearXNG). Returns titles, URLs and snippets. Use it for anything current or that "
               "you are not sure of; then read the best pages with web_fetch. Cite the URLs you used in your answer.")
FETCH_TEXT = ("Fetch a public web page, PDF or image and return its readable text and the addresses of the pictures a "
              "page shows (or show the image). Local network addresses are refused.")
ASKS = (" The user has the assistant ask before it goes online, so each call may wait for their answer: search and "
        "fetch what the task needs, not more.")
SEARCH_PARAMS = obj({"query": {"type": "string"}, "max_results": {"type": "integer"},
                     "time_range": {"type": "string", "enum": ["day", "week", "month", "year"]}}, ["query"])
FETCH_PARAMS = obj({"url": {"type": "string"}, "max_chars": {"type": "integer"}}, ["url"])


def _asks(text: str, params: dict):
    def dynamic(ctx: ToolContext) -> tuple[str, dict]:
        from .. import internet
        return (text + ASKS if internet.asking(ctx.settings) else text), params
    return dynamic


register(Tool("web_search", SEARCH_TEXT, SEARCH_PARAMS, web_search, group="web", read_only=True,
              dynamic=_asks(SEARCH_TEXT, SEARCH_PARAMS)))
register(Tool("web_fetch", FETCH_TEXT, FETCH_PARAMS, web_fetch, group="web", read_only=True,
              dynamic=_asks(FETCH_TEXT, FETCH_PARAMS)))
