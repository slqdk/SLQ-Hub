"""Sign-in, sign-out, status, first-time setup, password change, and where the owner is signed in."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from .. import auth, netguard
from ..state import get_hub

router = APIRouter()


class Login(BaseModel):
    username: str
    password: str


class PasswordChange(BaseModel):
    current: str
    new: str


def _set_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(auth.SESSION_COOKIE, token, max_age=auth.SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=bool(request.state.https), path="/")


@router.get("/hub/api/health")
async def health(request: Request):
    hub = get_hub(request)
    return {"ok": True, "version": hub.env.version}


@router.get("/hub/api/auth/status")
async def status(request: Request):
    hub = get_hub(request)
    user = getattr(request.state, "user", None)
    # internetAsks: the UI then shows pictures from the web in answers as links (agent/internet.py)
    return {"signedIn": user is not None, "user": user, "version": hub.env.version,
            "setupNeeded": auth.user_count() == 0,
            "internetAsks": user is not None and hub.settings.get("web", "access") == "ask"}


WRONG = "Wrong user name or password."
WRONG_AWAY = "Wrong user name or password - or this account works only on the home network."


@router.post("/hub/api/auth/login")
async def login(body: Login, request: Request, response: Response):
    """From outside the home network every refusal is the same one (0.133.1), for a person limited to the home network
    too: neither the words nor the time they take say which names there are, or that a password was right."""
    ip, agent, hub = request.state.client_ip, request.headers.get("user-agent", ""), get_hub(request)
    away = not netguard.is_lan(ip, hub.env.lan_networks, hub.env.sandbox_ip)
    if not auth.throttle.attempt(ip):
        raise HTTPException(429, "Too many failed sign-ins - wait ten minutes.")
    user = auth.get_user(body.username.strip())
    home_only = user is not None and user.get("role") == auth.MEMBER and not user.get("away")
    right = await asyncio.to_thread(auth.check_password, user, body.password)      # 0.1 s of work, off the loop
    if not right or (home_only and away):
        auth.note_sign_in(user, ip, away, agent, ok=False)
        raise HTTPException(401, WRONG_AWAY if away else WRONG)
    auth.throttle.reset(ip)
    auth.note_sign_in(user, ip, away, agent, ok=True)
    _set_cookie(response, request, auth.create_session(user["id"], agent, ip))
    return {"user": auth.public_user(user)}


@router.get("/hub/api/auth/sessions")
async def sessions(request: Request):
    """Where the owner is signed in, and the sign-ins that failed in the last 30 days, anybody's (0.133.1)."""
    since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
    count, newest = auth.failed_sign_ins(since)
    return {"sessions": auth.list_sessions(request.state.user["id"], request.cookies.get(auth.SESSION_COOKIE)),
            "failed": count, "failures": newest}


@router.delete("/hub/api/auth/sessions")
async def sign_out_elsewhere(request: Request, id: str | None = None):
    """Signs the owner out of one of them, or of every one but this."""
    n = auth.end_sessions(request.state.user["id"], id, but=request.cookies.get(auth.SESSION_COOKIE))
    if id is not None and not n:
        raise HTTPException(404, "That one is signed out already.")
    return {"signed_out": n}


@router.post("/hub/api/auth/logout")
async def logout(request: Request, response: Response):
    auth.delete_session(request.cookies.get(auth.SESSION_COOKIE))
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.post("/hub/api/auth/setup")
async def setup(body: Login, request: Request, response: Response):
    """Only when there is no account yet (install.sh normally creates it),
    and only from the LAN."""
    hub = get_hub(request)
    if auth.user_count() > 0:
        raise HTTPException(409, "The admin account exists already.")
    if not netguard.is_lan(request.state.client_ip, hub.env.lan_networks, hub.env.sandbox_ip):
        raise HTTPException(403, "Set up the account from the LAN.")
    if len(body.password) < 10:
        raise HTTPException(400, "Use at least 10 characters.")
    auth.create_user(body.username.strip() or "admin", body.password)
    user = auth.get_user(body.username.strip() or "admin")
    token = auth.create_session(user["id"], request.headers.get("user-agent", ""), request.state.client_ip)
    _set_cookie(response, request, token)
    return {"user": auth.public_user(user)}


@router.post("/hub/api/auth/password")
async def change_password(body: PasswordChange, request: Request, response: Response):
    me = request.state.user
    user = auth.get_user(me["username"])
    if not user or not auth.verify_password(body.current, user["password_hash"]):
        raise HTTPException(401, "The current password is wrong.")
    if len(body.new) < 10:
        raise HTTPException(400, "Use at least 10 characters.")
    auth.set_password(me["username"], body.new)
    token = auth.create_session(user["id"], request.headers.get("user-agent", ""), request.state.client_ip)
    _set_cookie(response, request, token)
    return {"ok": True}
