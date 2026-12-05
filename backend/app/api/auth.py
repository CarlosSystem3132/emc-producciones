"""Autenticación `/v1/auth` (`docs/04` §6.2).

Fase 0: `login`, `refresh`, `logout`, `me` y `password/change`.
`password/forgot` y `password/reset` se implementan con el envío por n8n (Fase 3).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.deps import (
    CurrentUser,
    DbSession,
    client_ip,
    client_user_agent,
)
from app.config import get_settings
from app.schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse, UserOut
from app.security import AuthError, check_password_policy
from app.services.auth_service import (
    LoginDeniedError,
    authenticate,
    change_password,
    issue_tokens,
    revoke_refresh,
    rotate_refresh,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=raw_token,
        max_age=settings.refresh_days * 24 * 60 * 60,
        path="/v1/auth",
        domain=settings.refresh_cookie_domain or None,
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path="/v1/auth",
        domain=settings.refresh_cookie_domain or None,
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def _raw_refresh_from_request(request: Request) -> str | None:
    return request.cookies.get(get_settings().refresh_cookie_name)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> TokenResponse:
    try:
        user = await authenticate(db, payload.email, payload.password)
    except LoginDeniedError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc

    access, expires_in, raw_refresh = await issue_tokens(
        db, user, client_user_agent(request), client_ip(request)
    )
    _set_refresh_cookie(response, raw_refresh)
    return TokenResponse(
        access_token=access, expires_in=expires_in, user=UserOut.model_validate(user)
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, db: DbSession) -> TokenResponse:
    raw_refresh = _raw_refresh_from_request(request)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="missing_refresh_token"
        )
    try:
        user, access, expires_in, new_raw = await rotate_refresh(db, raw_refresh)
    except AuthError as exc:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.code) from exc

    _set_refresh_cookie(response, new_raw)
    return TokenResponse(
        access_token=access, expires_in=expires_in, user=UserOut.model_validate(user)
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: DbSession) -> None:
    """Revoca el refresco presentado y limpia la cookie (204 sin cuerpo)."""
    await revoke_refresh(db, _raw_refresh_from_request(request))
    _clear_refresh_cookie(response)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/password/change", response_model=UserOut)
async def password_change(
    payload: ChangePasswordRequest,
    request: Request,
    user: CurrentUser,
    db: DbSession,
) -> UserOut:
    error = check_password_policy(payload.new_password)
    if error is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=error)
    try:
        await change_password(
            db,
            user,
            payload.current_password,
            payload.new_password,
            _raw_refresh_from_request(request),
        )
    except LoginDeniedError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
    return UserOut.model_validate(user)
