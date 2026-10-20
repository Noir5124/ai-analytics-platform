import logging

from fastapi import APIRouter, Cookie, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import get_current_user
from app.auth.models import User
from app.auth.schemas import DeleteAccountIn, LoginIn, RegisterIn, TokenOut, UserOut
from app.core.config import get_settings
from app.core.db import get_db
from app.datasets.storage import delete_user_dir
from app.core.ratelimit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/auth"


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ua(request: Request) -> str | None:
    return request.headers.get("user-agent")


def _set_cookie(response: Response, raw: str) -> None:
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        raw,
        max_age=settings.REFRESH_TOKEN_DAYS * 86400,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="strict",
        path=COOKIE_PATH,
    )


def _clear_cookie(response: Response) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        secure=get_settings().COOKIE_SECURE,
        samesite="strict",
    )


def _token_out(user: User, access: str) -> TokenOut:
    return TokenOut(access_token=access, user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=201)
@limiter.limit("3/minute")
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user, access, refresh = service.register_user(
        db, body.email, body.password, body.full_name, _ip(request), _ua(request)
    )
    _set_cookie(response, refresh)
    return _token_out(user, access)


@router.post("/login", response_model=TokenOut)
@limiter.limit("5/minute")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user, access, refresh = service.login_user(db, body.email, body.password, _ip(request), _ua(request))
    _set_cookie(response, refresh)
    return _token_out(user, access)


@router.post("/refresh", response_model=TokenOut)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: str | None = Cookie(default=None),
):
    user, access, new_raw = service.rotate_refresh(db, refresh_token, _ip(request), _ua(request))
    _set_cookie(response, new_raw)
    return _token_out(user, access)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    db: Session = Depends(get_db),
    refresh_token: str | None = Cookie(default=None),
):
    service.logout(db, refresh_token, _ip(request))
    response = Response(status_code=204)
    _clear_cookie(response)
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.delete("/me", status_code=204)
@limiter.limit("5/minute")
def delete_me(
    body: DeleteAccountIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user_id = user.id
    service.delete_account(db, user, body.password, _ip(request))
    try:
        delete_user_dir(user_id)
    except OSError as exc:
        logger.error("Could not remove user data directory: %s", type(exc).__name__)
    response = Response(status_code=204)
    _clear_cookie(response)
    return response
