from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import RefreshToken, User
from src.auth.otp import otp_store
from src.auth.schemas import (
    AuthTokenResponse,
    DemoSwitchRequest,
    LoginRequest,
    OtpRequestPayload,
    OtpRequestResponse,
    OtpVerifyPayload,
    PasswordResetPayload,
    ProfileSummaryResponse,
    RegisterRequest,
    ReviewResponse,
    UserResponse,
)
from src.auth.service import (
    authenticate_user,
    clear_refresh_cookie,
    find_user_by_identifier,
    get_current_user,
    issue_refresh_token,
    issue_user_token,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
    set_refresh_cookie,
)
from src.core.config import settings
from src.core.database import get_db
from src.core.ratelimit import limiter
from src.core.security import hash_secret, utc_now
from src.moderation.models import RatingAndReport

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def register(
    request: Request,
    response: Response,
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    user = await register_user(db, payload)
    token = issue_user_token(user)
    raw_refresh = await issue_refresh_token(db, user)
    set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=AuthTokenResponse)
@limiter.limit("10/minute")
async def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    user = await authenticate_user(db, payload.email, payload.password)
    token = issue_user_token(user)
    raw_refresh = await issue_refresh_token(db, user)
    set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/otp/request", response_model=OtpRequestResponse)
@limiter.limit("10/minute")
async def request_otp(
    request: Request,
    payload: OtpRequestPayload,
    db: AsyncSession = Depends(get_db),
):
    user = await find_user_by_identifier(db, payload.identifier)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found for identifier")
    if user.is_suspended:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")

    code = await otp_store.create_and_send_otp(payload.purpose, payload.identifier)
    return OtpRequestResponse(
        message="6-digit OTP sent. Valid for 5 minutes.",
        expires_in_seconds=settings.OTP_TTL_SECONDS,
        dev_otp=code if settings.is_development else None,
    )


@router.post("/otp/verify", response_model=AuthTokenResponse)
@limiter.limit("15/minute")
async def verify_otp(
    request: Request,
    response: Response,
    payload: OtpVerifyPayload,
    db: AsyncSession = Depends(get_db),
):
    user = await find_user_by_identifier(db, payload.identifier)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    if user.is_suspended:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account suspended")

    await otp_store.verify_otp(payload.purpose, payload.identifier, payload.otp, consume=True)
    user.is_verified = True
    await db.commit()
    await db.refresh(user)

    token = issue_user_token(user)
    raw_refresh = await issue_refresh_token(db, user)
    set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token cookie")
    user, new_raw = await rotate_refresh_token(db, raw_refresh)
    set_refresh_cookie(response, new_raw)
    return AuthTokenResponse(access_token=issue_user_token(user), user=UserResponse.model_validate(user))


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if raw_refresh:
        await revoke_refresh_token(db, raw_refresh)
    clear_refresh_cookie(response)
    return {"message": "Logged out"}


@router.post("/password-reset")
@limiter.limit("10/minute")
async def password_reset(
    request: Request,
    response: Response,
    payload: PasswordResetPayload,
    db: AsyncSession = Depends(get_db),
):
    user = await find_user_by_identifier(db, payload.identifier)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    await otp_store.verify_otp("reset_password", payload.identifier, payload.otp, consume=True)
    user.password_hash = hash_secret(payload.new_password)
    user.token_version += 1
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
    await db.commit()
    clear_refresh_cookie(response)
    return {"message": "Password reset successfully. Please sign in with your new password."}


@router.post("/demo-session", response_model=AuthTokenResponse)
async def demo_session(
    response: Response,
    payload: DemoSwitchRequest,
    db: AsyncSession = Depends(get_db),
):
    """Issue a live JWT for the seeded demo user matching role & city (development only)."""
    if not settings.is_development:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo session endpoint is disabled outside development.",
        )
    stmt = select(User).where(User.role == payload.role)
    if payload.role == "ngo":
        stmt = stmt.where(User.city == payload.city)
    user = await db.scalar(stmt.order_by(User.id.asc()).limit(1))
    if not user:
        user = await db.scalar(select(User).where(User.role == payload.role).limit(1))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo user not found")
    if user.is_suspended:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo account is suspended")
    raw_refresh = await issue_refresh_token(db, user)
    set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(access_token=issue_user_token(user), user=UserResponse.model_validate(user))


@router.get("/me", response_model=ProfileSummaryResponse)
async def get_me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(RatingAndReport, User.full_name)
            .join(User, User.id == RatingAndReport.reporter_id)
            .where(
                RatingAndReport.target_user_id == user.id,
                RatingAndReport.is_abuse_report.is_(False),
                RatingAndReport.stars.is_not(None),
            )
            .order_by(RatingAndReport.created_at.desc())
        )
    ).all()

    reviews = [
        ReviewResponse(
            id=r.id,
            ngo=reporter_name,
            score=r.stars or 5,
            comment=r.description,
            created_at=r.created_at.isoformat(),
        )
        for r, reporter_name in rows
    ]
    return ProfileSummaryResponse(user=UserResponse.model_validate(user), reviews=reviews)
