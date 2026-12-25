"""System-wide domain constants and default institutional configuration keys."""

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "Admin"
    HOD = "HOD"
    FACULTY = "Faculty"
    STUDENT = "Student"


ROLE_DESCRIPTIONS: dict[str, str] = {
    UserRole.ADMIN.value: "System administrator managing users, academic setup, and data imports.",
    UserRole.HOD.value: "Head of Department / Coordinator with full department analytics access.",
    UserRole.FACULTY.value: "Course faculty managing assigned subjects, marks, and attendance.",
    UserRole.STUDENT.value: "Student viewing personal academic performance, attendance, and risk tips.",
}

DEFAULT_DIVISIONS: tuple[str, ...] = ("A1", "A2", "A3")

# Default configurable settings stored in system_configs (never hardcoded in calculation logic)
DEFAULT_ATTENDANCE_THRESHOLD_PCT: float = 75.0

DEFAULT_GRADING_SCALE: list[dict[str, object]] = [
    {"min_pct": 80.0, "max_pct": 100.0, "grade": "O", "grade_point": 10.0, "label": "Outstanding"},
    {"min_pct": 75.0, "max_pct": 79.99, "grade": "A", "grade_point": 9.0, "label": "Excellent"},
    {"min_pct": 70.0, "max_pct": 74.99, "grade": "B", "grade_point": 8.0, "label": "Very Good"},
    {"min_pct": 60.0, "max_pct": 69.99, "grade": "C", "grade_point": 7.0, "label": "Good"},
    {"min_pct": 50.0, "max_pct": 59.99, "grade": "D", "grade_point": 6.0, "label": "Fair"},
    {"min_pct": 45.0, "max_pct": 49.99, "grade": "E", "grade_point": 5.0, "label": "Average"},
    {"min_pct": 40.0, "max_pct": 44.99, "grade": "P", "grade_point": 4.0, "label": "Pass"},
    {"min_pct": 0.0, "max_pct": 39.99, "grade": "F", "grade_point": 0.0, "label": "Fail / KT"},
]

DEFAULT_RISK_THRESHOLDS: dict[str, float | int] = {
    "attendance_watchlist_pct": 75.0,
    "attendance_critical_pct": 65.0,
    "ia_low_pct": 40.0,
    "kt_watchlist_count": 1,
    "kt_critical_count": 2,
    "sgpa_drop_threshold": 0.75,
}
