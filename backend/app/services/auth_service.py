import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import case, delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.models import LoginSession, LoginThrottle, User


password_hasher = PasswordHash.recommended()
# A dummy hash keeps unknown-account checks on the same password verification path.
_dummy_hash = password_hasher.hash(secrets.token_urlsafe(32))
_token_pattern = re.compile(r"[A-Za-z0-9_-]{43}")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    try:
        valid = password_hasher.verify(password, stored_hash or _dummy_hash)
    except (UnknownHashError, ValueError):
        password_hasher.verify(password, _dummy_hash)
        return False
    return bool(stored_hash) and valid


def valid_session_token(token: str | None) -> bool:
    return bool(token and _token_pattern.fullmatch(token))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_for_session(token: str) -> str:
    return hmac.new(token.encode(), b"procureai-csrf-v1", hashlib.sha256).hexdigest()


def utc_now():
    return datetime.now(timezone.utc)


def is_expired(expires_at: datetime) -> bool:
    # SQLite returns naive datetimes even when timezone=True.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= utc_now()


def throttle_key(kind: str, value: str) -> str:
    return f"{kind}:{hashlib.sha256(value.encode()).hexdigest()}"


def throttle_statement(dialect: str, key: str, now: int, limit: int, window: int):
    if dialect not in ("sqlite", "postgresql"):
        raise RuntimeError("Unsupported database for login throttling")
    insert = sqlite_insert if dialect == "sqlite" else postgres_insert
    expired = LoginThrottle.window_started <= now - window
    statement = insert(LoginThrottle).values(key=key, window_started=now, attempts=1)
    return statement.on_conflict_do_update(
        index_elements=[LoginThrottle.key],
        set_={
            "window_started": case((expired, now), else_=LoginThrottle.window_started),
            "attempts": case((expired, 1), (LoginThrottle.attempts >= limit + 1, limit + 1),
                             else_=LoginThrottle.attempts + 1),
        },
    ).returning(LoginThrottle.attempts, LoginThrottle.window_started)


def reserve_login_attempt(db: Session, email: str, client_ip: str) -> None:
    """Atomically count attempts across workers before hashing a password."""
    dialect = db.get_bind().dialect.name
    now = int(time.time())
    policies = [
        (throttle_key("email", email), settings.login_email_limit, settings.login_email_window_seconds),
        (throttle_key("ip", client_ip), settings.login_ip_limit, settings.login_ip_window_seconds),
    ]
    retry_after = 0
    for key, limit, window in policies:
        statement = throttle_statement(dialect, key, now, limit, window)
        attempts, started = db.execute(statement).one()
        if attempts > limit:
            retry_after = max(retry_after, max(1, started + window - now))
    retention = max(settings.login_email_window_seconds, settings.login_ip_window_seconds) * 2
    db.execute(delete(LoginThrottle).where(LoginThrottle.window_started < now - retention))
    db.commit()
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(password, user.password_hash if user else None)
    if not user or not user.active or not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return user


def create_session(db: Session, user: User, email: str, previous_token: str | None) -> str:
    token = secrets.token_urlsafe(32)
    now = utc_now()
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    if valid_session_token(previous_token):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(previous_token)))
    db.execute(delete(LoginThrottle).where(LoginThrottle.key == throttle_key("email", email)))
    db.add(LoginSession(
        user_id=user.id, token_hash=token_hash(token),
        expires_at=now + timedelta(minutes=settings.session_minutes),
    ))
    db.commit()
    return token
