# --- jwt_auth.py --- (JWT authentication dependency for FastAPI)
import os
from jose import JWTError, jwt
from fastapi import HTTPException, Security, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

_bearer = HTTPBearer(auto_error=False)
_bearer_optional = HTTPBearer(auto_error=False)

SECRET_KEY = (os.getenv("SECRET_KEY") or "").strip()
ALGORITHM = "HS256"


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    """
    FastAPI dependency — validates the Bearer JWT locally using the shared
    SECRET_KEY. Returns the PeopleID as a string.

    Skips auth for OPTIONS preflight requests (returns 'preflight').
    Raises 401 if the token is missing, expired, or invalid.
    """
    # Allow CORS preflight requests through without auth
    if request.method == "OPTIONS":
        return "preflight"
    if not credentials:
        raise HTTPException(status_code=401, detail="Authorization header missing.")
    if not SECRET_KEY:
        raise HTTPException(status_code=500, detail="Auth not configured.")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    # A token with a type is an emailed link (password reset, etc.), not a sign-in.
    if payload.get("type"):
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    people_id = payload.get("sub")
    if people_id is None:
        raise HTTPException(status_code=401, detail="Token missing PeopleID.")
    return str(people_id)


def get_current_user_optional(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Security(_bearer_optional),
) -> str | None:
    """
    Same as get_current_user but does NOT raise if the token is absent.
    Returns None for unauthenticated requests.
    """
    if request.method == "OPTIONS":
        return None
    if not credentials or not SECRET_KEY:
        return None
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("type"):
        return None
    people_id = payload.get("sub")
    return str(people_id) if people_id else None
