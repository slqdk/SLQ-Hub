"""What the owner should hear of, and the trash (0.133.0, app/housekeeping.py). The owner's alone."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request

from .. import housekeeping
from ..state import get_hub

router = APIRouter()


@router.get("/hub/api/notices")
async def notices(request: Request):
    return {"notices": await asyncio.to_thread(housekeeping.notices, get_hub(request))}


@router.get("/hub/api/trash")
async def trash(request: Request):
    return await asyncio.to_thread(housekeeping.trash, get_hub(request))


@router.delete("/hub/api/trash")
async def empty(request: Request, name: str | None = None):
    n = await asyncio.to_thread(housekeeping.empty, get_hub(request), name)
    if name is not None and not n:
        raise HTTPException(404, "That is not in the trash any more.")
    return {"deleted": n}


@router.post("/hub/api/trash/{name}/back")
async def put_back(name: str, request: Request):
    try:
        return {"files": await asyncio.to_thread(housekeeping.put_back, get_hub(request), name)}
    except FileNotFoundError:
        raise HTTPException(404, "That is not in the trash any more.") from None
