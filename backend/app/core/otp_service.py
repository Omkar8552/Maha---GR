"""
GR Sarthi – Secure OTP Generation, Hashing, Verification, Email SMTP & Twilio SMS Delivery.

Security rules:
- Cryptographically random 6-digit OTP via `secrets.randbelow`
- Never stores plaintext OTP; stores salted HMAC-SHA256 digest
- Configurable expiry, max verification attempts, and resend cooldown
- Real SMTP email and Twilio SMS delivery via environment variables (no dummy OTPs)
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import hash_secret_token, mask_destination
from app.core.config import settings
from app.database.models import OTPVerification, User

logger = logging.getLogger("gr_sarthi.otp")


def generate_secure_otp(length: int = 6) -> str:
    """Generate a cryptographically secure numeric OTP."""
    upper = 10 ** length
    return f"{secrets.randbelow(upper):0{length}d}"


def _send_email_sync(to_email: str, subject: str, text_body: str, html_body: str) -> None:
    """Send transactional email over SMTP (STARTTLS or SSL)."""
    if not settings.smtp_host or not settings.smtp_user or not settings.smtp_password:
        raise RuntimeError(
            "Email delivery provider is not configured. Please set SMTP_HOST, SMTP_USER, SMTP_PASSWORD, and SMTP_FROM_EMAIL in .env."
        )

    msg = EmailMessage()
    sender = f"{settings.smtp_from_name} <{settings.smtp_from_email or settings.smtp_user}>"
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    if settings.smtp_port == 465 and not settings.smtp_use_tls:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)


async def send_email_message(to_email: str, subject: str, text_body: str, html_body: str) -> None:
    try:
        await asyncio.to_thread(_send_email_sync, to_email, subject, text_body, html_body)
    except RuntimeError as cfg_err:
        logger.error(f"Email config error: {cfg_err}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(cfg_err),
        )
    except Exception as exc:
        logger.error(f"SMTP delivery failed for {mask_destination(to_email)}: {type(exc).__name__}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to deliver email verification code. Please check SMTP configuration or try again later.",
        )


def _send_sms_twilio_sync(to_phone: str, body: str) -> None:
    """Send transactional SMS OTP via Twilio REST API."""
    if not settings.twilio_account_sid or not settings.twilio_auth_token or not settings.twilio_from_number:
        raise RuntimeError(
            "SMS OTP provider is not configured. Please set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER in .env."
        )
    from twilio.rest import Client
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    client.messages.create(
        body=body,
        from_=settings.twilio_from_number,
        to=to_phone,
    )


async def send_sms_otp(to_phone: str, otp_code: str) -> None:
    body = (
        f"Your GR Sarthi (MahaGR) verification code is {otp_code}. "
        f"It expires in {settings.otp_expiry_minutes} minutes. Do not share it with anyone."
    )
    try:
        await asyncio.to_thread(_send_sms_twilio_sync, to_phone, body)
    except RuntimeError as cfg_err:
        logger.error(f"SMS config error: {cfg_err}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(cfg_err),
        )
    except Exception as exc:
        logger.error(f"Twilio SMS delivery failed for {mask_destination(to_phone)}: {type(exc).__name__}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to deliver SMS OTP. Please verify your phone number and Twilio configuration.",
        )


async def send_email_otp(to_email: str, otp_code: str) -> None:
    subject = "GR Sarthi (MahaGR) – Your Login Verification Code"
    text_body = (
        f"Your GR Sarthi verification code is: {otp_code}\n\n"
        f"This code is valid for {settings.otp_expiry_minutes} minutes. "
        f"If you did not request this code, please ignore this email."
    )
    html_body = (
        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;"
        f"border:1px solid #e2e8f0;border-radius:12px;'>"
        f"<h2 style='color:#ea580c;margin-top:0;'>GR Sarthi (MahaGR)</h2>"
        f"<p style='color:#334155;'>Use the one-time verification code below to continue:</p>"
        f"<div style='font-size:28px;font-weight:700;letter-spacing:6px;padding:14px 20px;"
        f"background:#fff7ed;color:#9a3412;border-radius:8px;text-align:center;margin:16px 0;'>"
        f"{otp_code}</div>"
        f"<p style='color:#64748b;font-size:13px;'>This code expires in {settings.otp_expiry_minutes} minutes. "
        f"Never share this code with anyone.</p>"
        f"</div>"
    )
    await send_email_message(to_email, subject, text_body, html_body)


async def send_password_reset_email(to_email: str, reset_url: str) -> None:
    subject = "GR Sarthi (MahaGR) – Reset Your Password"
    text_body = (
        f"We received a request to reset your GR Sarthi password.\n\n"
        f"Reset your password using this link (valid for {settings.password_reset_expiry_minutes} minutes):\n"
        f"{reset_url}\n\n"
        f"If you did not request a password reset, you can safely ignore this email."
    )
    html_body = (
        f"<div style='font-family:Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;"
        f"border:1px solid #e2e8f0;border-radius:12px;'>"
        f"<h2 style='color:#ea580c;margin-top:0;'>GR Sarthi Password Reset</h2>"
        f"<p style='color:#334155;'>Click the button below to set a new password. "
        f"This link expires in {settings.password_reset_expiry_minutes} minutes and can only be used once.</p>"
        f"<p style='margin:24px 0;text-align:center;'>"
        f"<a href='{reset_url}' style='background:#f97316;color:#ffffff;padding:12px 24px;"
        f"border-radius:8px;text-decoration:none;font-weight:600;'>Reset Password</a></p>"
        f"<p style='color:#64748b;font-size:12px;word-break:break-all;'>Or copy this link: {reset_url}</p>"
        f"</div>"
    )
    await send_email_message(to_email, subject, text_body, html_body)


async def check_resend_cooldown(
    session: AsyncSession, destination: str, channel: str, purpose: str = "login"
) -> None:
    """Prevent rapid OTP spam by enforcing a cooldown between dispatches."""
    res = await session.execute(
        select(OTPVerification)
        .where(
            OTPVerification.destination == destination,
            OTPVerification.channel == channel,
            OTPVerification.purpose == purpose,
        )
        .order_by(desc(OTPVerification.created_at))
        .limit(1)
    )
    latest = res.scalar_one_or_none()
    if latest and latest.created_at:
        elapsed = (datetime.utcnow() - latest.created_at).total_seconds()
        if elapsed < settings.otp_resend_cooldown_seconds:
            remaining = int(settings.otp_resend_cooldown_seconds - elapsed) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {remaining} seconds before requesting another OTP.",
            )


async def issue_and_deliver_otp(
    session: AsyncSession,
    destination: str,
    channel: str,
    user: Optional[User],
    purpose: str = "login",
) -> None:
    """
    Generate, hash, store, and deliver OTP ONLY when a matching active user exists.
    When user is None, performs constant-like validation without leaking existence,
    while still verifying provider readiness so misconfigured servers surface clearly.
    """
    await check_resend_cooldown(session, destination, channel, purpose)

    # Verify provider is configured before doing work
    if channel == "email" and (not settings.smtp_host or not settings.smtp_user or not settings.smtp_password):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email OTP provider is not configured. Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD in .env.",
        )
    if channel == "sms" and (not settings.twilio_account_sid or not settings.twilio_auth_token or not settings.twilio_from_number):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SMS OTP provider is not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER in .env.",
        )

    if not user or not user.is_active:
        logger.info(f"OTP requested for unregistered/inactive destination ({channel}): {mask_destination(destination)}")
        return

    # Invalidate any prior unused OTPs for this destination+purpose
    await session.execute(
        update(OTPVerification)
        .where(
            OTPVerification.destination == destination,
            OTPVerification.purpose == purpose,
            OTPVerification.is_used == False,
        )
        .values(is_used=True)
    )

    otp_code = generate_secure_otp(6)
    salt = secrets.token_hex(16)
    otp_hash = hash_secret_token(otp_code, salt)
    expires_at = datetime.utcnow() + timedelta(minutes=settings.otp_expiry_minutes)

    record = OTPVerification(
        user_id=user.id,
        destination=destination,
        channel=channel,
        purpose=purpose,
        otp_hash=otp_hash,
        salt=salt,
        attempts=0,
        max_attempts=settings.otp_max_attempts,
        is_used=False,
        expires_at=expires_at,
    )
    session.add(record)
    await session.flush()

    if channel == "email":
        await send_email_otp(destination, otp_code)
    else:
        await send_sms_otp(destination, otp_code)

    logger.info(f"OTP dispatched via {channel} to {mask_destination(destination)}")


async def verify_otp_code(
    session: AsyncSession,
    destination: str,
    channel: str,
    otp_code: str,
    purpose: str = "login",
) -> User:
    """Validate OTP digest, expiry, single-use, and attempt limit; return verified User."""
    code_clean = (otp_code or "").strip()
    if not code_clean.isdigit() or len(code_clean) != 6:
        raise HTTPException(status_code=400, detail="Please enter a valid 6-digit OTP code.")

    res = await session.execute(
        select(OTPVerification)
        .where(
            OTPVerification.destination == destination,
            OTPVerification.channel == channel,
            OTPVerification.purpose == purpose,
            OTPVerification.is_used == False,
        )
        .order_by(desc(OTPVerification.created_at))
        .limit(1)
    )
    otp_rec = res.scalar_one_or_none()

    if not otp_rec:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired verification code.",
        )

    if otp_rec.expires_at < datetime.utcnow():
        otp_rec.is_used = True
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Verification code has expired. Please request a new OTP.",
        )

    if otp_rec.attempts >= otp_rec.max_attempts:
        otp_rec.is_used = True
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Maximum OTP verification attempts exceeded. Please request a new code.",
        )

    expected_hash = otp_rec.otp_hash
    candidate_hash = hash_secret_token(code_clean, otp_rec.salt)
    if not hmac.compare_digest(expected_hash, candidate_hash):
        otp_rec.attempts += 1
        if otp_rec.attempts >= otp_rec.max_attempts:
            otp_rec.is_used = True
        await session.commit()
        logger.warning(f"Failed OTP verification attempt for {mask_destination(destination)} ({otp_rec.attempts}/{otp_rec.max_attempts})")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired verification code.",
        )

    # Mark used immediately to prevent replay
    otp_rec.is_used = True
    await session.flush()

    user_res = await session.execute(select(User).where(User.id == otp_rec.user_id))
    user = user_res.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired verification code.",
        )

    if channel == "email":
        user.is_email_verified = True
    elif channel == "sms":
        user.is_phone_verified = True

    logger.info(f"OTP verified successfully via {channel} for {mask_destination(destination)}")
    return user
