from __future__ import annotations

from ..state import Hub


def install(hub: Hub) -> None:
    from . import character_routes, routes
    from .characters import Characters
    from .studio import Studio
    hub.extras["movies"] = Studio(hub)                 # 0.72.0: short films shot by shot (0.111.0: everyone's)
    hub.extras["characters"] = Characters(hub)         # 0.111.0: the library of characters and their LoRAs
    hub.extras["routers"].append(routes.router)
    hub.extras["routers"].append(character_routes.router)
    hub.extras["startup_hooks"].append(hub.extras["movies"].sweep_after_start)
    hub.extras["startup_hooks"].append(hub.extras["characters"].start_schedule)
