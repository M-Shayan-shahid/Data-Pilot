"""
auth.py - Accounts, password hashing and bearer sessions.

No extra packages are needed: passwords use PBKDF2-HMAC-SHA256 from the standard
library, and sessions are random tokens stored in SQLite. The API sends the token as
``Authorization: Bearer <token>``; the browser keeps it in localStorage.

This module only deals with credentials. Ownership checks live in storage.py, which
requires a user_id for every dataset, conversation and dashboard.
"""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

import storage

PBKDF2_ROUNDS = 240_000
SESSION_DAYS = 30
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Used when an email is unknown so a failed login costs the same as a real one
# (makes it harder to enumerate which emails have accounts).
_DUMMY_HASH = (
    f"pbkdf2_sha256${PBKDF2_ROUNDS}$"
    + "00" * 16
    + "$"
    + "00" * 32
)


def hash_password(password: str) -> str:
    """Return ``pbkdf2_sha256$rounds$salt$digest`` for a plain-text password."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time check of a password against a stored hash."""
    try:
        algorithm, rounds, salt, digest = (encoded or "").split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        rounds = int(rounds)
        salt_bytes = bytes.fromhex(salt)
    except (AttributeError, TypeError, ValueError):
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", (password or "").encode("utf-8"), salt_bytes, rounds
    ).hex()
    return hmac.compare_digest(candidate, digest)


def _clean_email(email: str) -> str:
    return (email or "").strip().lower()


def _clean_name(name: str, email: str) -> str:
    display = " ".join((name or "").split())[:60]
    return display or email.split("@")[0][:60]


def _validate_password(password: str) -> None:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters for your password.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"That password is too long (maximum {MAX_PASSWORD_LENGTH} characters).")


def public_user(user: dict) -> dict:
    """The fields safe to send to the browser (never the password hash)."""
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "created_at": user.get("created_at", ""),
    }


def create_user(email: str, name: str, password: str) -> dict:
    """Register an account and return its public fields."""
    email = _clean_email(email)
    if not _EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address.")
    _validate_password(password)
    row = storage.create_user(email, _clean_name(name, email), hash_password(password))
    return public_user(row)


def authenticate(email: str, password: str) -> dict | None:
    """Return the public user for valid credentials, otherwise None."""
    row = storage.find_user_by_email(_clean_email(email))
    if row is None:
        verify_password(password or "", _DUMMY_HASH)  # equalise timing
        return None
    if not verify_password(password or "", row["password_hash"]):
        return None
    return public_user(row)


def issue_token(user_id: int) -> str:
    """Create a session token that stays valid for SESSION_DAYS."""
    token = secrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    return storage.create_session(user_id, token, expires)


def user_for_token(token: str | None) -> dict | None:
    """Resolve a bearer token to the signed-in user."""
    return storage.session_user(token or "")


def revoke_token(token: str | None) -> None:
    if token:
        storage.delete_session(token)
