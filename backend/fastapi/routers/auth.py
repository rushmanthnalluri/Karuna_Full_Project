import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from models import AuditLog, RefreshToken, User, VerificationToken
from schemas import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    GoogleAuthRequest,
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenPair,
    VerifyEmailRequest,
)
from services.jwt_service import (
    create_access_token,
    create_refresh_token,
    get_current_user,
    revoke_refresh_tokens_for_user,
    rotate_refresh_token,
    store_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

VALID_ROLES = {"CITIZEN", "NGO", "VOLUNTEER", "VET", "ADMIN"}
VERIFICATION_TOKEN_TTL_MINUTES = 60


def _hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def _verify_password(plain: str, hashed: str) -> bool:
    try:
        return pwd_context.verify(plain, hashed)
    except Exception:
        return False


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _client_context(request: Request) -> tuple[str, Optional[str]]:
    forwarded = request.headers.get("x-forwarded-for")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)
    return ip or "unknown", request.headers.get("user-agent")


async def _audit(db: AsyncSession, event: str, email: Optional[str], request: Request, success: bool = True, details: str = "") -> None:
    ip, ua = _client_context(request)
    db.add(AuditLog(actor_email=email, event_type=event, ip_address=ip, user_agent=ua, details=details, success=success))


def _auth_response(user: User, access_token: str, refresh_token: str) -> AuthResponse:
    return AuthResponse(
        token=access_token,
        refreshToken=refresh_token,
        userId=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    role = (body.role or "CITIZEN").upper()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid role: {role}")

    user = User(
        name=body.name,
        email=body.email,
        password_hash=_hash_password(body.password),
        role=role,
        phone_number=body.phone,
        email_verified=True,
        active=True,
    )
    db.add(user)
    await db.flush()

    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, user.role)
    await store_refresh_token(user.id, refresh_token, db)
    await _audit(db, "REGISTER", user.email, request)

    return _auth_response(user, access_token, refresh_token)


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if user is None or not _verify_password(body.password, user.password_hash):
        await _audit(db, "LOGIN_FAILED", body.email, request, success=False)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, user.role)
    await store_refresh_token(user.id, refresh_token, db)
    await _audit(db, "LOGIN", user.email, request)

    return _auth_response(user, access_token, refresh_token)


@router.post("/google", response_model=AuthResponse)
async def google_login(body: GoogleAuthRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """Google ID-token sign-in.

    When no Google client ID is configured the endpoint runs in a local/dev
    mode: the idToken is treated as an opaque identity of the form
    ``email`` or ``email:name`` so mobile development keeps working without
    external calls. Configure GOOGLE_CLIENT_ID to enable real verification.
    """
    google_client_id = getattr(settings, "GOOGLE_CLIENT_ID", "") or ""
    email: Optional[str] = None
    name: Optional[str] = None

    if google_client_id:
        try:
            from google.oauth2 import id_token as google_id_token
            from google.auth.transport import requests as google_requests

            info = google_id_token.verify_oauth2_token(body.idToken, google_requests.Request(), google_client_id)
            email = info.get("email")
            name = info.get("name") or email
        except Exception as exc:  # pragma: no cover - network/verification failure
            await _audit(db, "GOOGLE_LOGIN_FAILED", None, request, success=False, details=str(exc))
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google ID token") from exc
    else:
        # Dev mode: accept opaque tokens like "user@example.com" or "user@example.com:Full Name"
        raw = body.idToken.strip()
        if "@" not in raw:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Google ID token")
        email_part, _, name_part = raw.partition(":")
        email, name = email_part.strip().lower(), (name_part.strip() or None)

    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google token has no email claim")

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        role = (body.role or "CITIZEN").upper()
        if role not in VALID_ROLES:
            role = "CITIZEN"
        user = User(
            name=name or email.split("@")[0],
            email=email,
            password_hash=_hash_password(hashlib.uuid4().hex),  # random password, like Spring Boot
            role=role,
            email_verified=True,
            active=True,
        )
        db.add(user)
        await db.flush()

    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    access_token = create_access_token(user.id, user.role)
    refresh_token = create_refresh_token(user.id, user.role)
    await store_refresh_token(user.id, refresh_token, db)
    await _audit(db, "GOOGLE_LOGIN", user.email, request)

    return _auth_response(user, access_token, refresh_token)


@router.post("/refresh", response_model=AuthResponse)
async def refresh(body: RefreshRequest, request: Request, db: AsyncSession = Depends(get_db)):
    user, new_access, new_refresh = await rotate_refresh_token(body.refreshToken, db)
    await _audit(db, "REFRESH", user.email, request)
    return _auth_response(user, new_access, new_refresh)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    body: Optional[RefreshRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if body and body.refreshToken:
        result = await db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == _sha256(body.refreshToken),
                RefreshToken.revoked_at == None,
            )
        )
        token = result.scalar_one_or_none()
        if token:
            token.revoked_at = datetime.now(tz=timezone.utc)
    else:
        await revoke_refresh_tokens_for_user(current_user.id, db)
    return MessageResponse(message="Logged out successfully")


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(body: ForgotPasswordRequest, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    # Always return the same message to avoid account enumeration.
    message = "If an account exists for this email, password reset instructions have been sent."
    if user and user.active:
        raw_token = hashlib.uuid4().hex + hashlib.uuid4().hex
        vt = VerificationToken(
            user_id=user.id,
            type="PASSWORD_RESET",
            token_hash=_sha256(raw_token),
            expires_at=datetime.now(tz=timezone.utc) + timedelta(minutes=VERIFICATION_TOKEN_TTL_MINUTES),
            created_by_ip=_client_context(request)[0],
        )
        db.add(vt)
        await _audit(db, "PASSWORD_RESET_REQUESTED", user.email, request)
        # Email delivery is intentionally not wired here; in dev the raw token
        # is logged so the flow can be completed end-to-end.
        print(f"[karuna] password reset token for {user.email}: {raw_token}")
    return MessageResponse(message=message)


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(body: ResetPasswordRequest, request: Request, db: AsyncSession = Depends(get_db)):
    if body.newPassword != body.confirmPassword:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Passwords do not match")

    result = await db.execute(
        select(VerificationToken).where(
            VerificationToken.token_hash == _sha256(body.token),
            VerificationToken.type == "PASSWORD_RESET",
            VerificationToken.used_at == None,
            VerificationToken.revoked_at == None,
        )
    )
    vt = result.scalar_one_or_none()
    now = datetime.now(tz=timezone.utc)
    if vt is None or vt.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user_result = await db.execute(select(User).where(User.id == vt.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user.password_hash = _hash_password(body.newPassword)
    vt.used_at = now
    await revoke_refresh_tokens_for_user(user.id, db)
    await _audit(db, "PASSWORD_RESET_COMPLETED", user.email, request)
    return MessageResponse(message="Password has been reset successfully")


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if body.newPassword != body.confirmPassword:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Passwords do not match")
    if not _verify_password(body.currentPassword, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    current_user.password_hash = _hash_password(body.newPassword)
    await revoke_refresh_tokens_for_user(current_user.id, db)
    await _audit(db, "PASSWORD_CHANGED", current_user.email, request)
    return MessageResponse(message="Password changed successfully")


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(body: VerifyEmailRequest, request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(VerificationToken).where(
            VerificationToken.token_hash == _sha256(body.token),
            VerificationToken.type == "EMAIL_VERIFICATION",
            VerificationToken.used_at == None,
            VerificationToken.revoked_at == None,
        )
    )
    vt = result.scalar_one_or_none()
    now = datetime.now(tz=timezone.utc)
    if vt is None or vt.expires_at.replace(tzinfo=timezone.utc) < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification token")

    user_result = await db.execute(select(User).where(User.id == vt.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification token")

    user.email_verified = True
    vt.used_at = now
    await _audit(db, "EMAIL_VERIFIED", user.email, request)
    return MessageResponse(message="Email verified successfully")


@router.get("/health")
async def auth_health():
    return {"status": "ok", "service": "karuna-auth"}
