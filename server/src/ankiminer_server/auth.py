import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_session
from .models import Invite, RefreshToken, User
from .security import (ACCESS_TTL, INVITE_TTL, REFRESH_TTL, LoginLimiter, access_token, hash_password,
                       needs_rehash, new_secret, sha256, user_id_from, verify_password)

router = APIRouter(prefix="/auth", tags=["auth"])
SessionDep = Annotated[Session, Depends(get_session)]
limiter = LoginLimiter()

Username = Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
                     Field(pattern=r"^[a-z0-9_]{3,32}$")]


class Credentials(BaseModel):
    username: Username
    password: str = Field(min_length=8, max_length=256)


class Register(Credentials):
    invite: str


class RefreshIn(BaseModel):
    refresh_token: str


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = int(ACCESS_TTL.total_seconds())


class Me(BaseModel):
    username: str
    created_at: datetime


def client_ip(request: Request) -> str:
    # Cloudflare puts the visitor's IP in this header. Trusting it is safe only because in
    # production the API is reachable through the tunnel alone (no published port).
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")


def issue_tokens(session: Session, user_id: uuid.UUID, family_id: uuid.UUID | None = None) -> Tokens:
    now = datetime.now(UTC)
    session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.expires_at < now))
    refresh = new_secret()
    session.add(RefreshToken(user_id=user_id, family_id=family_id or uuid.uuid4(), token_hash=sha256(refresh),
                             expires_at=now + REFRESH_TTL))
    session.commit()
    return Tokens(access_token=access_token(user_id), refresh_token=refresh)


def revoke_family(session: Session, family_id: uuid.UUID) -> None:
    session.execute(update(RefreshToken)
                    .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(UTC)))


@router.post("/register", status_code=201)
def register(body: Register, session: SessionDep) -> Tokens:
    invite = session.get(Invite, body.invite, with_for_update=True)  # locked: two sign-ups can't share it
    if invite is None or invite.used_by is not None or invite.created_at < datetime.now(UTC) - INVITE_TTL:
        raise HTTPException(400, "invalid or used invite")
    user = User(username=body.username, password_hash=hash_password(body.password))
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "username taken")
    invite.used_by, invite.used_at = user.id, datetime.now(UTC)
    return issue_tokens(session, user.id)


@router.post("/login")
def login(body: Credentials, request: Request, session: SessionDep) -> Tokens:
    ip = client_ip(request)
    if limiter.blocked(ip):
        raise HTTPException(429, "too many failed logins, try again later")
    user = session.scalar(select(User).where(User.username == body.username))
    if not verify_password(user.password_hash if user else None, body.password):
        limiter.fail(ip)
        raise HTTPException(401, "wrong username or password")
    if needs_rehash(user.password_hash):  # argon2 parameters got stronger since this hash was made
        user.password_hash = hash_password(body.password)
    return issue_tokens(session, user.id)


@router.post("/refresh")
def refresh(body: RefreshIn, session: SessionDep) -> Tokens:
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(body.refresh_token))
                         .with_for_update())
    if row is None or row.expires_at < datetime.now(UTC):
        raise HTTPException(401, "invalid refresh token")
    if row.revoked_at is not None:
        # An already used token came back: someone holds a copy. End that whole login.
        # shortcut: a client whose refresh response got lost is logged out too; add a short grace
        # period for the previous token if that shows up in practice.
        revoke_family(session, row.family_id)
        session.commit()
        raise HTTPException(401, "invalid refresh token")
    row.revoked_at = datetime.now(UTC)
    return issue_tokens(session, row.user_id, row.family_id)


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, session: SessionDep) -> Response:
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(body.refresh_token)))
    if row is not None:
        revoke_family(session, row.family_id)
        session.commit()
    return Response(status_code=204)


_bearer = HTTPBearer(auto_error=False)


def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
                 session: SessionDep) -> User:
    user_id = user_id_from(credentials.credentials) if credentials else None
    user = session.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "not logged in", headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]


@router.get("/me")
def me(user: CurrentUser) -> Me:
    return Me(username=user.username, created_at=user.created_at)
