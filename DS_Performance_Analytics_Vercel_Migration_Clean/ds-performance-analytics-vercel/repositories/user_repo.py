"""User and role repository queries."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from models import Faculty, Role, Student, User


def get_user_by_identifier(session: Session, identifier: str) -> User | None:
    """Fetch a user by username or email (case-insensitive trimmed)."""
    clean = identifier.strip()
    if not clean:
        return None
    stmt = (
        select(User)
        .options(
            joinedload(User.role),
            joinedload(User.student_profile).joinedload(Student.current_division),
            joinedload(User.faculty_profile),
        )
        .where(or_(User.username == clean, User.email == clean.lower()))
    )
    return session.scalar(stmt)


def get_user_context(session: Session, user_id: int) -> dict[str, Any] | None:
    """Build a serializable session context dict for an authenticated user."""
    stmt = (
        select(User)
        .options(
            joinedload(User.role),
            joinedload(User.student_profile).joinedload(Student.current_division),
            joinedload(User.faculty_profile),
        )
        .where(User.id == user_id)
    )
    user = session.scalar(stmt)
    if user is None:
        return None

    display_name = user.username
    student_id: int | None = None
    faculty_id: int | None = None
    division_code: str | None = None
    roll_number: str | None = None
    designation: str | None = None

    if user.student_profile is not None:
        display_name = user.student_profile.full_name
        student_id = user.student_profile.id
        roll_number = user.student_profile.roll_number
        if user.student_profile.current_division is not None:
            division_code = user.student_profile.current_division.division_code
    elif user.faculty_profile is not None:
        display_name = user.faculty_profile.full_name
        faculty_id = user.faculty_profile.id
        designation = user.faculty_profile.designation
    elif user.role.name == "Admin":
        display_name = "System Administrator"

    return {
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role.name,
        "display_name": display_name,
        "student_id": student_id,
        "faculty_id": faculty_id,
        "division_code": division_code,
        "roll_number": roll_number,
        "designation": designation,
    }


def update_last_login(session: Session, user_id: int) -> None:
    """Record the latest login timestamp for a user."""
    user = session.get(User, user_id)
    if user is not None:
        user.last_login = datetime.now(timezone.utc)
        session.flush()


def list_all_roles(session: Session) -> list[Role]:
    """Return all configured RBAC roles."""
    return list(session.scalars(select(Role).order_by(Role.id)).all())
