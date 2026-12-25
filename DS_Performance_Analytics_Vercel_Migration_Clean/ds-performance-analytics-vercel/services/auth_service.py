"""Authentication and role-based access control services."""

from typing import Any

import bcrypt
from sqlalchemy.orm import Session

from repositories.user_repo import get_user_by_identifier, get_user_context, update_last_login


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def authenticate_user(
    session: Session, identifier: str, plain_password: str
) -> tuple[bool, dict[str, Any] | str]:
    """Authenticate user credentials and return (True, user_context) or (False, error_msg)."""
    user = get_user_by_identifier(session, identifier)
    if user is None:
        return False, "Invalid username/email or password."
    if not user.is_active:
        return False, "This account is deactivated. Please contact the department admin."
    if not verify_password(plain_password, user.password_hash):
        return False, "Invalid username/email or password."

    update_last_login(session, user.id)
    context = get_user_context(session, user.id)
    if context is None:
        return False, "Unable to load user profile."
    return True, context


def is_authorized(user_ctx: dict[str, Any] | None, allowed_roles: tuple[str, ...] | list[str]) -> bool:
    """Check whether the user context holds one of the allowed roles."""
    if not user_ctx:
        return False
    return user_ctx.get("role") in allowed_roles
