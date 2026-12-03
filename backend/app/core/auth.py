"""
GR Sarthi – Authentication, Password Security, JWT Sessions, CSRF, and User Authorization.

Security controls:
- Argon2id password hashing (via argon2-cffi) with strong password policy validation
- PyJWT HS256 access tokens tied to revocable DB UserSession records
- HttpOnly, SameSite=Lax session cookie + double-submit CSRF cookie/header check
- Per-endpoint auth rate limiting (login, signup, OTP request/verify, password reset)
- Privacy-safe audit logging (never logs passwords, OTPs, tokens, or raw secrets)
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import get_client_ip
from app.database.engine import get_session
from app.database.models import User, UserSession

logger = logging.getLogger("gr_sarthi.auth")

SESSION_COOKIE_NAME = "gr_sarthi_session"
CSRF_COOKIE_NAME = "gr_sarthi_csrf"

_ph = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)

# Per-IP / per-bucket auth rate limiter
_auth_rate_log: Dict[str, list[float]] = defaultdict(list)


def check_auth_rate_limit(bucket: str, identifier: str, max_attempts: int = 10, window_seconds: int = 60) -> None:
    """Enforce strict sliding-window rate limits for auth & OTP endpoints."""
    key = f"{bucket}:{identifier}"
    now = time.time()
    _auth_rate_log[key] = [t for t in _auth_rate_log[key] if now - t < window_seconds]
    if len(_auth_rate_log[key]) >= max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait before trying again.",
        )
    _auth_rate_log[key].append(now)


# ── Input Validation & Masking ───────────────────────────────────────

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_email_format(email: str) -> str:
    norm = normalize_email(email)
    if not norm or not EMAIL_REGEX.match(norm):
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")
    return norm


def normalize_phone_number(phone: str, country_code: str = "+91") -> str:
    """Normalize phone number into strict E.164 format (+<country><digits>)."""
    raw = re.sub(r"[\s\-().]", "", (phone or "").strip())
    if not raw:
        raise HTTPException(status_code=422, detail="Mobile number is required.")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if not raw.startswith("+"):
        cc = (country_code or "+91").strip()
        if not cc.startswith("+"):
            cc = "+" + re.sub(r"\D", "", cc)
        digits = re.sub(r"\D", "", raw).lstrip("0")
        raw = f"{cc}{digits}"
    if not PHONE_REGEX.match(raw):
        raise HTTPException(
            status_code=422,
            detail="Please enter a valid mobile number with country code (e.g. +919876543210).",
        )
    return raw


def validate_password_strength(password: str) -> None:
    """Enforce strong password rules: >=8 chars, upper, lower, digit, special char."""
    if not password or len(password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters long.")
    if len(password) > 128:
        raise HTTPException(status_code=422, detail="Password must not exceed 128 characters.")
    if not re.search(r"[A-Z]", password):
        raise HTTPException(status_code=422, detail="Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise HTTPException(status_code=422, detail="Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise HTTPException(status_code=422, detail="Password must include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise HTTPException(status_code=422, detail="Password must include at least one special character.")


def mask_destination(dest: str) -> str:
    """Mask email or phone number for safe security audit logs."""
    if not dest:
        return "***"
    if "@" in dest:
        local, domain = dest.split("@", 1)
        head = local[0] if local else "*"
        return f"{head}***@{domain}"
    if len(dest) > 4:
        return f"{dest[:3]}******{dest[-2:]}"
    return "***"


# ── Password Hashing ─────────────────────────────────────────────────

def hash_password(plain_password: str) -> str:
    return _ph.hash(plain_password)


def verify_password(plain_password: str, stored_hash: Optional[str]) -> bool:
    if not plain_password or not stored_hash:
        return False
    try:
        return _ph.verify(stored_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        # Fallback for bcrypt hashes if any legacy hash exists
        if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
            try:
                import bcrypt
                return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
            except Exception:
                return False
        return False
    except Exception:
        return False


def hash_secret_token(raw_value: str, salt: str = "") -> str:
    """HMAC-SHA256 keyed with server secret for storing OTPs and password reset tokens."""
    msg = f"{salt}:{raw_value}".encode("utf-8") if salt else raw_value.encode("utf-8")
    return hmac.new(settings.jwt_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


# ── JWT & DB Sessions ────────────────────────────────────────────────

def create_access_token(user_id: int, session_id: str, expires_delta: timedelta) -> str:
    now = datetime.utcnow()
    payload = {
        "sub": str(user_id),
        "sid": session_id,
        "jti": secrets.token_hex(12),
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )


async def create_user_session(
    session: AsyncSession,
    user: User,
    request: Request,
    response: Response,
    remember_me: bool = False,
) -> tuple[str, str]:
    """Create a revocable DB UserSession, issue JWT, and set HttpOnly + CSRF cookies."""
    ttl_minutes = (
        settings.jwt_remember_expiry_minutes
        if remember_me
        else settings.jwt_access_expiry_minutes
    )
    expires_delta = timedelta(minutes=ttl_minutes)
    expires_at = datetime.utcnow() + expires_delta
    session_id = secrets.token_urlsafe(24)

    ip_addr = get_client_ip(request)
    ua = (request.headers.get("user-agent") or "")[:490]

    db_sess = UserSession(
        session_id=session_id,
        user_id=user.id,
        ip_address=ip_addr,
        user_agent=ua,
        is_revoked=False,
        expires_at=expires_at,
    )
    session.add(db_sess)
    user.last_login_at = datetime.utcnow()
    await session.flush()

    access_token = create_access_token(user.id, session_id, expires_delta)
    csrf_token = secrets.token_urlsafe(24)

    max_age = int(expires_delta.total_seconds())
    is_https = settings.cookie_secure or request.url.scheme == "https"

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=is_https,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,  # Readable by frontend JS for double-submit X-CSRF-Token header
        secure=is_https,
        samesite="lax",
        max_age=max_age,
        path="/",
    )

    return access_token, csrf_token


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


async def revoke_session_by_id(session: AsyncSession, session_id: str) -> None:
    await session.execute(
        update(UserSession)
        .where(UserSession.session_id == session_id)
        .values(is_revoked=True)
    )


async def revoke_all_user_sessions(session: AsyncSession, user_id: int) -> None:
    await session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id)
        .values(is_revoked=True)
    )


def _extract_token_from_request(request: Request) -> tuple[Optional[str], bool]:
    """Return (jwt_token, came_from_cookie)."""
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.lower().startswith("bearer "):
        tok = auth_header[7:].strip()
        if tok:
            return tok, False
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok, True
    return None, False


def _enforce_csrf_if_cookie_auth(request: Request, used_cookie: bool) -> None:
    """Validate double-submit CSRF token on state-changing requests authenticated via cookie."""
    if not used_cookie:
        return
    if request.method.upper() in ("GET", "HEAD", "OPTIONS"):
        return
    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
    header_csrf = request.headers.get("X-CSRF-Token")
    if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed. Please refresh and try again.",
        )


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User:
    """FastAPI dependency enforcing authenticated, active, non-revoked user session."""
    token, used_cookie = _extract_token_from_request(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )

    _enforce_csrf_if_cookie_auth(request, used_cookie)

    payload = decode_access_token(token)
    user_id_raw = payload.get("sub")
    session_id = payload.get("sid")
    if not user_id_raw or not session_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session payload.")

    sess_res = await session.execute(
        select(UserSession).where(UserSession.session_id == session_id)
    )
    db_sess = sess_res.scalar_one_or_none()
    if not db_sess or db_sess.is_revoked or db_sess.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or logged out. Please log in again.",
        )

    user_res = await session.execute(select(User).where(User.id == int(user_id_raw)))
    user = user_res.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or unavailable.",
        )

    db_sess.last_seen_at = datetime.utcnow()
    return user
