"""FastAPI request dependencies for bearer-token authentication."""
from __future__ import annotations

from fastapi import Header, HTTPException

import auth


def bearer_token(authorization: str | None) -> str:
    """Extract the token from an ``Authorization: Bearer ...`` header."""
    scheme, _, token = (authorization or "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def require_user(authorization: str | None = Header(default=None)) -> dict:
    """Return the signed-in user or fail the request with HTTP 401."""
    user = auth.user_for_token(bearer_token(authorization))
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Please sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
