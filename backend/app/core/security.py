import hashlib
import hmac
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jose import ExpiredSignatureError, JWTError, jwt

from app.config import settings

logger = logging.getLogger(__name__)
_password_hasher = PasswordHasher()


def get_password_hash(password: str) -> str:
    """Hash a password using Argon2id (argon2-cffi)."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against an Argon2 hash."""
    if not hashed_password or not plain_password:
        return False
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode = dict(data)
    to_encode.update({"iat": now, "exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require_exp": True},
        )
    except ExpiredSignatureError:
        logger.info("Rejected expired JWT token.")
        return None
    except JWTError as exc:
        logger.warning("Rejected invalid JWT token (%s).", type(exc).__name__)
        return None


def sign_anon_session(session_id: str) -> str:
    """Creates an HMAC-SHA256 signed capability token for anonymous chat cookies."""
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), session_id.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{session_id}.{sig}"


def verify_anon_session(cookie_value: Optional[str]) -> Optional[str]:
    if not cookie_value or "." not in cookie_value:
        return None
    session_id, supplied_sig = cookie_value.rsplit(".", 1)
    if not session_id or len(session_id) > 64:
        return None
    expected = hmac.new(settings.SECRET_KEY.encode("utf-8"), session_id.encode("utf-8"), hashlib.sha256).hexdigest()
    return session_id if hmac.compare_digest(supplied_sig, expected) else None
