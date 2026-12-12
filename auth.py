from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone
import bcrypt as _bcrypt
from database import get_db
import models
import os
from dotenv import load_dotenv

# Load .env before reading env vars so SECRET_KEY is always the real key
load_dotenv()

_PLACEHOLDER_SECRETS = frozenset({
    "change-me-in-production", "changeme", "placeholder", "secret", "password",
    "your-secret-key", "your_secret_key", "test", "demo", "fake",
})

SECRET_KEY = (os.getenv("SECRET_KEY") or "").strip()
ALGORITHM = "HS256"
# Default 24h (was 30 days). Override with ACCESS_TOKEN_EXPIRE_MINUTES.
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24)))
PASSWORD_RESET_EXPIRE_MINUTES = 60  # 1 hour

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _signing_secret() -> str:
    if not SECRET_KEY or SECRET_KEY.casefold() in _PLACEHOLDER_SECRETS:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Auth not configured.",
        )
    return SECRET_KEY


def hash_password(password: str) -> str:
    return _bcrypt.hashpw(password.encode("utf-8"), _bcrypt.gensalt(12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    if not hashed:
        return False
    # Bcrypt hashes start with $2a$ / $2b$ / $2y$. Legacy plaintext rows are refused
    # unless ALLOW_LEGACY_PLAINTEXT_PASSWORDS is explicitly enabled for migration.
    if not hashed.startswith("$2"):
        if os.getenv("ALLOW_LEGACY_PLAINTEXT_PASSWORDS", "").strip().lower() in {"1", "true", "yes", "on"}:
            return plain == hashed
        return False
    try:
        return _bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_password_reset_token(people_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": str(people_id), "type": "pwd_reset", "exp": expire},
        _signing_secret(),
        algorithm=ALGORITHM,
    )


def verify_password_reset_token(token: str) -> int:
    """Decode a password-reset JWT and return the PeopleID, or raise 400."""
    try:
        payload = jwt.decode(token, _signing_secret(), algorithms=[ALGORITHM])
        if payload.get("type") != "pwd_reset":
            raise ValueError("wrong token type")
        return int(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, _signing_secret(), algorithm=ALGORITHM)

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, _signing_secret(), algorithms=[ALGORITHM])
        # A token with a type is an emailed link (password reset), not a sign-in.
        if payload.get("type"):
            raise credentials_exception
        sub = payload.get("sub")
        if sub is None:
            raise credentials_exception
        people_id = int(sub)
    except (JWTError, ValueError):
        raise credentials_exception

    user = db.query(models.People).filter(
        models.People.PeopleID == people_id,
        models.People.PeopleActive == 1,
    ).first()

    if user is None:
        raise credentials_exception

    return user
