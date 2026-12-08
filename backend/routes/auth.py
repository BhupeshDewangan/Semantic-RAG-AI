"""Register / login with salted password hashes and JWT tokens. The username is the user_id
that isolates data in Qdrant and Redis."""
import hashlib
import hmac
import os
import re
import time

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from backend.config import settings
from backend.errors import ServiceError, friendly
from backend.services import redis_cache

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)
TOKEN_HOURS = 24


class Credentials(BaseModel):
    username: str
    password: str


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


def _token(username: str) -> str:
    return jwt.encode({"sub": username, "exp": time.time() + TOKEN_HOURS * 3600},
                      settings.jwt_secret, algorithm="HS256")


def is_admin(username: str) -> bool:
    return username in {u.strip().lower() for u in settings.admin_users.split(",") if u.strip()}


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if not creds:
        raise HTTPException(401, "Not logged in.")
    try:
        return jwt.decode(creds.credentials, settings.jwt_secret, algorithms=["HS256"])["sub"]
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired. Please log in again.")


@router.post("/register")
def register(c: Credentials):
    username = c.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,32}", username):
        raise HTTPException(400, "Username: 3-32 characters, letters, numbers or underscore.")
    if len(c.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    try:
        if redis_cache.get_user(username):
            raise HTTPException(409, "Username already taken.")
        salt = os.urandom(16)
        redis_cache.save_user(username, {"salt": salt.hex(), "hash": _hash(c.password, salt)})
    except HTTPException:
        raise
    except Exception as e:
        raise ServiceError(friendly("Redis", e).message, 503)
    return {"token": _token(username), "username": username}


@router.post("/login")
def login(c: Credentials):
    username = c.username.strip().lower()
    try:
        user = redis_cache.get_user(username)
    except Exception as e:
        raise ServiceError(friendly("Redis", e).message, 503)
    if not user or not hmac.compare_digest(user["hash"], _hash(c.password, bytes.fromhex(user["salt"]))):
        raise HTTPException(401, "Wrong username or password.")
    return {"token": _token(username), "username": username}


@router.get("/me")
def me(username: str = Depends(current_user)):
    return {"username": username, "is_admin": is_admin(username), "require_documents": settings.require_documents}
