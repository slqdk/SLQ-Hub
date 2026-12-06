from __future__ import annotations

from ..state import Hub
from . import haru, routes, talk
from .pipeline import AudioPipeline


def install(hub: Hub) -> None:
    hub.extras["audio"] = AudioPipeline(hub)
    hub.extras["routers"].append(routes.router)
    hub.extras["routers"].append(talk.router)               # Talk in a chat (0.130.0)
    hub.extras["routers"].append(haru.router)               # ... with Haru (0.131.0)
