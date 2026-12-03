"""
GR Sarthi – Authentication, Registration, OTP, Google OAuth 2.0, Password Reset & Session Endpoints.
"""

from __future__ import annotations

import logging
import secrets
import urllib.parse
from datetime import datetime, timedelta
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    _extract_token_from_request,
    check_auth_rate_limit,
    clear_auth_cookies,
    create_user_session,
    decode_access_token,
    get_current_user,
    hash_password,
    hash_secret_token,
    mask_destination,
    normalize_email,
    normalize_phone_number,
    revoke_all_user_sessions,
    revoke_session_by_id,
    validate_email_format,
    validate_password_strength,
    verify_password,
)
from app.core.config import settings
from app.core.otp_service import (
    issue_and_deliver_otp,
    send_password_reset_email,
    verify_otp_code,
)
from app.core.security import get_client_ip
from app.database import crud
from app.database.engine import get_session
from app.database.models import PasswordResetToken, User

logger = logging.getLogger("gr_sarthi.api.auth")

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

OAUTH_STATE_COOKIE = "gr_sarthi_oauth_state"


# ── Request Schemas ──────────────────────────────────────────────────

class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    phone_number: str = Field(..., min_length=6, max_length=24)
    country_code: str = Field(default="+91", max_length=8)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class OTPRequestSchema(BaseModel):
    identifier: str = Field(..., min_length=5, max_length=255)
    channel: str = Field(..., pattern="^(email|sms)$")
    country_code: str = Field(default="+91", max_length=8)


class OTPVerifySchema(BaseModel):
    identifier: str = Field(..., min_length=5, max_length=255)
    channel: str = Field(..., pattern="^(email|sms)$")
    country_code: str = Field(default="+91", max_length=8)
    otp_code: str = Field(..., min_length=4, max_length=10)
    remember_me: bool = False


class GoogleLoginSchema(BaseModel):
    id_token: str = Field(..., min_length=20)
    remember_me: bool = True


class ForgotPasswordSchema(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordSchema(BaseModel):
    token: str = Field(..., min_length=10, max_length=255)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class UpdateProfileSchema(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    preferences: Optional[dict] = None


# ── Auth Capabilities Config (Public, No Secrets) ────────────────────

@router.get("/config")
async def auth_capabilities():
    """Return public authentication capabilities for the login/signup UI."""
    return {
        "google_enabled": bool(settings.google_client_id),
        "google_client_id": settings.google_client_id or None,
        "google_oauth_code_enabled": bool(settings.google_client_id and settings.google_client_secret),
        "email_otp_enabled": bool(settings.smtp_host and settings.smtp_user and settings.smtp_password),
        "sms_otp_enabled": bool(settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from_number),
        "otp_expiry_minutes": settings.otp_expiry_minutes,
        "otp_resend_cooldown_seconds": settings.otp_resend_cooldown_seconds,
    }


# ── Sign Up ──────────────────────────────────────────────────────────

@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(
    req: SignupRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    check_auth_rate_limit("signup", ip, max_attempts=15, window_seconds=300)

    full_name = " ".join(req.full_name.strip().split())
    if len(full_name) < 2:
        raise HTTPException(status_code=422, detail="Please enter your full name.")

    email = validate_email_format(req.email)
    phone = normalize_phone_number(req.phone_number, req.country_code)

    if req.password != req.confirm_password:
        raise HTTPException(status_code=422, detail="Passwords do not match.")
    validate_password_strength(req.password)

    # Prevent duplicate account registration by email or phone
    existing = await session.execute(
        select(User).where(or_(User.email == email, User.phone_number == phone))
    )
    dup = existing.scalars().first()
    if dup:
        if dup.email == email:
            raise HTTPException(status_code=409, detail="An account with this email address already exists.")
        raise HTTPException(status_code=409, detail="An account with this mobile number already exists.")

    username = await crud.generate_unique_username(session, email.split("@")[0])
    pw_hash = hash_password(req.password)

    user = User(
        username=username,
        email=email,
        phone_number=phone,
        full_name=full_name,
        password_hash=pw_hash,
        auth_provider="local",
        is_email_verified=False,
        is_phone_verified=False,
        is_active=True,
    )
    session.add(user)
    await session.flush()

    access_token, csrf_token = await create_user_session(session, user, request, response, remember_me=False)
    await session.commit()

    logger.info(f"New user registered: id={user.id} email={mask_destination(email)}")
    return {
        "status": "success",
        "user": user.to_dict(),
        "access_token": access_token,
        "csrf_token": csrf_token,
        "message": "Account created successfully.",
    }


# ── Email & Password Login ───────────────────────────────────────────

@router.post("/login")
async def login_with_password(
    req: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    email = validate_email_format(req.email)
    check_auth_rate_limit("login_ip", ip, max_attempts=20, window_seconds=300)
    check_auth_rate_limit("login_email", email, max_attempts=10, window_seconds=300)

    res = await session.execute(select(User).where(User.email == email))
    user = res.scalar_one_or_none()

    if not user or not user.password_hash or not verify_password(req.password, user.password_hash):
        logger.warning(f"Failed password login attempt for {mask_destination(email)} from {ip}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    access_token, csrf_token = await create_user_session(
        session, user, request, response, remember_me=req.remember_me
    )
    await session.commit()

    logger.info(f"Password login success: user_id={user.id} email={mask_destination(email)}")
    return {
        "status": "success",
        "user": user.to_dict(),
        "access_token": access_token,
        "csrf_token": csrf_token,
    }


# ── OTP Authentication (Email & Mobile SMS) ──────────────────────────

@router.post("/otp/request")
async def request_otp(
    req: OTPRequestSchema,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    check_auth_rate_limit("otp_req_ip", ip, max_attempts=15, window_seconds=300)

    if req.channel == "email":
        destination = validate_email_format(req.identifier)
        user_res = await session.execute(select(User).where(User.email == destination))
    else:
        destination = normalize_phone_number(req.identifier, req.country_code)
        user_res = await session.execute(select(User).where(User.phone_number == destination))

    check_auth_rate_limit("otp_req_dest", destination, max_attempts=8, window_seconds=300)
    user = user_res.scalar_one_or_none()

    await issue_and_deliver_otp(session, destination, req.channel, user, purpose="login")
    await session.commit()

    # Non-enumerating generic response
    return {
        "status": "success",
        "channel": req.channel,
        "masked_destination": mask_destination(destination),
        "expires_in_seconds": settings.otp_expiry_minutes * 60,
        "cooldown_seconds": settings.otp_resend_cooldown_seconds,
        "message": "If an account matches this destination, a 6-digit verification code has been sent.",
    }


@router.post("/otp/verify")
async def verify_otp_login(
    req: OTPVerifySchema,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    check_auth_rate_limit("otp_verify_ip", ip, max_attempts=20, window_seconds=300)

    if req.channel == "email":
        destination = validate_email_format(req.identifier)
    else:
        destination = normalize_phone_number(req.identifier, req.country_code)

    check_auth_rate_limit("otp_verify_dest", destination, max_attempts=10, window_seconds=300)

    user = await verify_otp_code(session, destination, req.channel, req.otp_code, purpose="login")
    access_token, csrf_token = await create_user_session(
        session, user, request, response, remember_me=req.remember_me
    )
    await session.commit()

    return {
        "status": "success",
        "user": user.to_dict(),
        "access_token": access_token,
        "csrf_token": csrf_token,
    }


# ── Google OAuth 2.0 / OpenID Connect ────────────────────────────────

async def _authenticate_google_claims(
    claims: dict,
    request: Request,
    response: Response,
    session: AsyncSession,
    remember_me: bool = True,
) -> tuple[User, str, str]:
    """Validate verified Google OIDC claims, link or create User, and start session."""
    google_sub = claims.get("sub")
    email = normalize_email(claims.get("email", ""))
    email_verified = bool(claims.get("email_verified", False))
    full_name = (claims.get("name") or email.split("@")[0] or "Google User").strip()
    avatar_url = claims.get("picture")

    if not google_sub or not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account must have a verified email address.",
        )

    # 1. Lookup by verified Google subject first
    res = await session.execute(select(User).where(User.google_sub == google_sub))
    user = res.scalar_one_or_none()

    # 2. Safe email linking when email is verified
    if not user:
        res_email = await session.execute(select(User).where(User.email == email))
        user = res_email.scalar_one_or_none()
        if user:
            user.google_sub = google_sub
            user.is_email_verified = True
            if not user.avatar_url and avatar_url:
                user.avatar_url = avatar_url
            user.auth_provider = "hybrid" if user.password_hash else "google"

    # 3. Auto-create account for new Google user
    if not user:
        username = await crud.generate_unique_username(session, email.split("@")[0])
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            auth_provider="google",
            google_sub=google_sub,
            avatar_url=avatar_url,
            is_email_verified=True,
            is_active=True,
        )
        session.add(user)
        await session.flush()

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    access_token, csrf_token = await create_user_session(
        session, user, request, response, remember_me=remember_me
    )
    await session.commit()
    logger.info(f"Google OAuth login success: user_id={user.id} email={mask_destination(email)}")
    return user, access_token, csrf_token


def _verify_google_id_token_sync(raw_id_token: str) -> dict:
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    if not settings.google_client_id:
        raise RuntimeError("Google OAuth is not configured on this server (missing GOOGLE_CLIENT_ID).")

    claims = google_id_token.verify_oauth2_token(
        raw_id_token,
        google_requests.Request(),
        settings.google_client_id,
    )
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise ValueError("Invalid Google token issuer.")
    return claims


@router.post("/google")
async def login_with_google_id_token(
    req: GoogleLoginSchema,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    """Authenticate via Google Identity Services ID token (verified on backend)."""
    ip = get_client_ip(request)
    check_auth_rate_limit("google_login", ip, max_attempts=20, window_seconds=300)

    if not settings.google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Login is not configured. Set GOOGLE_CLIENT_ID in backend .env.",
        )

    try:
        import asyncio
        claims = await asyncio.to_thread(_verify_google_id_token_sync, req.id_token)
    except Exception as exc:
        logger.warning(f"Google ID token verification failed: {type(exc).__name__}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google credential.",
        )

    user, access_token, csrf_token = await _authenticate_google_claims(
        claims, request, response, session, remember_me=req.remember_me
    )
    return {
        "status": "success",
        "user": user.to_dict(),
        "access_token": access_token,
        "csrf_token": csrf_token,
    }


@router.get("/google/login")
async def google_oauth_redirect(request: Request):
    """Initiate Authorization Code OAuth 2.0 redirect to Google."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth redirect flow requires GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
        )

    state = secrets.token_urlsafe(24)
    params = urllib.parse.urlencode({
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{params}"
    redirect = RedirectResponse(url=auth_url, status_code=302)
    is_https = settings.cookie_secure or request.url.scheme == "https"
    redirect.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=state,
        httponly=True,
        secure=is_https,
        samesite="lax",
        max_age=600,
        path="/",
    )
    return redirect


@router.get("/google/callback")
async def google_oauth_callback(
    request: Request,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    """Handle Google OAuth 2.0 callback, verify state + id_token, set cookies, and redirect."""
    if error:
        err_url = f"{settings.frontend_url}/login?error={urllib.parse.quote(error)}"
        return RedirectResponse(url=err_url, status_code=302)

    expected_state = request.cookies.get(OAUTH_STATE_COOKIE)
    if not code or not state or not expected_state or state != expected_state:
        err_url = f"{settings.frontend_url}/login?error={urllib.parse.quote('Invalid OAuth state. Please try again.')}"
        return RedirectResponse(url=err_url, status_code=302)

    if not settings.google_client_id or not settings.google_client_secret:
        err_url = f"{settings.frontend_url}/login?error={urllib.parse.quote('Google OAuth credentials missing on server.')}"
        return RedirectResponse(url=err_url, status_code=302)

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            tok_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            tok_resp.raise_for_status()
            tok_data = tok_resp.json()
            raw_id_token = tok_data.get("id_token")
            if not raw_id_token:
                raise ValueError("Missing id_token in Google OAuth response")

        import asyncio
        claims = await asyncio.to_thread(_verify_google_id_token_sync, raw_id_token)
        redirect = RedirectResponse(url=f"{settings.frontend_url}/chat", status_code=302)
        redirect.delete_cookie(key=OAUTH_STATE_COOKIE, path="/")
        await _authenticate_google_claims(claims, request, redirect, session, remember_me=True)
        return redirect
    except Exception as exc:
        logger.error(f"Google OAuth callback error: {type(exc).__name__}")
        err_url = f"{settings.frontend_url}/login?error={urllib.parse.quote('Google authentication failed.')}"
        return RedirectResponse(url=err_url, status_code=302)


# ── Forgot Password & Password Reset ─────────────────────────────────

@router.post("/forgot-password")
async def forgot_password(
    req: ForgotPasswordSchema,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    email = validate_email_format(req.email)
    check_auth_rate_limit("forgot_ip", ip, max_attempts=10, window_seconds=300)
    check_auth_rate_limit("forgot_email", email, max_attempts=5, window_seconds=300)

    if not settings.smtp_host or not settings.smtp_user or not settings.smtp_password:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery provider is not configured. Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD in .env.",
        )

    res = await session.execute(select(User).where(User.email == email))
    user = res.scalar_one_or_none()

    if user and user.is_active:
        # Invalidate previous unused reset tokens for this user
        await session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.is_used == False,
            )
            .values(is_used=True)
        )

        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_secret_token(raw_token)
        expires_at = datetime.utcnow() + timedelta(minutes=settings.password_reset_expiry_minutes)

        reset_rec = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            is_used=False,
            expires_at=expires_at,
        )
        session.add(reset_rec)
        await session.flush()

        reset_url = (
            f"{settings.frontend_url}/reset-password?token={urllib.parse.quote(raw_token)}"
        )
        await send_password_reset_email(email, reset_url)
        await session.commit()
        logger.info(f"Password reset link sent to {mask_destination(email)}")
    else:
        logger.info(f"Password reset requested for unregistered/inactive {mask_destination(email)}")

    return {
        "status": "success",
        "message": "If an account exists for that email, a password reset link has been sent.",
    }


@router.post("/reset-password")
async def reset_password(
    req: ResetPasswordSchema,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    ip = get_client_ip(request)
    check_auth_rate_limit("reset_pw", ip, max_attempts=10, window_seconds=300)

    if req.new_password != req.confirm_password:
        raise HTTPException(status_code=422, detail="Passwords do not match.")
    validate_password_strength(req.new_password)

    token_hash = hash_secret_token(req.token.strip())
    res = await session.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.is_used == False,
        )
    )
    reset_rec = res.scalar_one_or_none()

    if not reset_rec or reset_rec.expires_at < datetime.utcnow():
        if reset_rec:
            reset_rec.is_used = True
            await session.commit()
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired password reset token. Please request a new reset link.",
        )

    user_res = await session.execute(select(User).where(User.id == reset_rec.user_id))
    user = user_res.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")

    user.password_hash = hash_password(req.new_password)
    if user.auth_provider == "google":
        user.auth_provider = "hybrid"
    user.is_email_verified = True

    # Invalidate this token and all other unused reset tokens + active sessions
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id)
        .values(is_used=True)
    )
    await revoke_all_user_sessions(session, user.id)
    await session.commit()

    logger.info(f"Password reset completed for user_id={user.id}")
    return {"status": "success", "message": "Password updated successfully. Please log in with your new password."}


# ── Current User Session, Profile & Logout ───────────────────────────

@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    stats = await crud.get_document_stats(session, user_id=current_user.id)
    return {
        "user": current_user.to_dict(),
        "stats": {
            "total_documents": stats["total_documents"],
            "indexed_documents": stats["indexed_documents"],
            "total_conversations": stats["total_conversations"],
        },
    }


@router.patch("/me")
async def update_me(
    req: UpdateProfileSchema,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if req.full_name is not None:
        cleaned_name = " ".join(req.full_name.strip().split())
        if len(cleaned_name) < 2:
            raise HTTPException(status_code=422, detail="Full name must be at least 2 characters.")
        current_user.full_name = cleaned_name

    if req.preferences is not None:
        import json
        try:
            existing_prefs = json.loads(current_user.preferences_json or "{}")
        except Exception:
            existing_prefs = {}
        existing_prefs.update(req.preferences)
        current_user.preferences_json = json.dumps(existing_prefs, ensure_ascii=False)

    await session.commit()
    return {"status": "success", "user": current_user.to_dict()}


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    token, _ = _extract_token_from_request(request)
    if token:
        try:
            payload = decode_access_token(token)
            sid = payload.get("sid")
            if sid:
                await revoke_session_by_id(session, sid)
                await session.commit()
        except HTTPException:
            pass
    clear_auth_cookies(response)
    return {"status": "success", "message": "Logged out successfully."}
