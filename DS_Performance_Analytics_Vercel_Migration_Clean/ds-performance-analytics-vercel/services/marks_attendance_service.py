"""Transactional marks and monthly attendance update services with audit logging."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from models import Attendance, Enrollment, Mark, Subject
from repositories.audit_repo import log_audit_event
from services.exam_engine import compute_subject_result, load_grading_scale


def update_enrollment_mark(
    session: Session,
    *,
    enrollment_id: int,
    actor_user_id: int,
    ia1: float | None,
    ia2: float | None,
    ese: float | None,
    tw: float | None,
    pr_or: float | None,
    reason: str,
) -> Mark:
    """Validate, recompute via ExamScheme, persist Mark, and record an immutable audit log."""
    enr = session.scalar(
        select(Enrollment)
        .options(
            joinedload(Enrollment.subject).joinedload(Subject.exam_scheme),
            joinedload(Enrollment.mark),
        )
        .where(Enrollment.id == enrollment_id)
    )
    if enr is None:
        raise ValueError(f"Enrollment {enrollment_id} not found.")

    scheme = enr.subject.exam_scheme
    grading_scale = load_grading_scale(session)

    # Bound checks against configured scheme maxima
    checks = [
        ("IA1", ia1, scheme.ia1_max),
        ("IA2", ia2, scheme.ia2_max),
        ("ESE", ese, scheme.ese_max),
        ("TW", tw, scheme.tw_max),
        ("PR/OR", pr_or, scheme.pr_or_max),
    ]
    for label, val, max_val in checks:
        if val is not None and (val < 0 or val > max_val):
            raise ValueError(f"{label} marks ({val}) must be between 0 and {max_val}.")

    calc = compute_subject_result(
        scheme,
        grading_scale,
        ia1=ia1,
        ia2=ia2,
        ese=ese,
        tw=tw,
        pr_or=pr_or,
    )

    mark = enr.mark
    old_snapshot: dict[str, Any] | None = None
    action = "CREATE"
    if mark is None:
        mark = Mark(enrollment_id=enr.id)
        session.add(mark)
        session.flush()
    else:
        if mark.is_locked:
            raise ValueError("This mark record is locked for the completed semester.")
        action = "UPDATE"
        old_snapshot = {
            "ia1_marks": str(mark.ia1_marks),
            "ia2_marks": str(mark.ia2_marks),
            "ese_marks": str(mark.ese_marks),
            "tw_marks": str(mark.tw_marks),
            "pr_or_marks": str(mark.pr_or_marks),
            "total_marks": str(mark.total_marks),
            "result_status": mark.result_status,
        }

    mark.ia1_marks = Decimal(str(ia1)) if ia1 is not None and scheme.ia1_max > 0 else None
    mark.ia2_marks = Decimal(str(ia2)) if ia2 is not None and scheme.ia2_max > 0 else None
    mark.ia_final = calc["ia_final"]
    mark.ese_marks = Decimal(str(ese)) if ese is not None and scheme.ese_max > 0 else None
    mark.tw_marks = Decimal(str(tw)) if tw is not None and scheme.tw_max > 0 else None
    mark.pr_or_marks = Decimal(str(pr_or)) if pr_or is not None and scheme.pr_or_max > 0 else None
    mark.total_marks = calc["total_marks"]
    mark.percentage = calc["percentage"]
    mark.grade_letter = calc["grade_letter"]
    mark.grade_point = calc["grade_point"]
    mark.result_status = calc["result_status"]
    mark.updated_by = actor_user_id
    session.flush()

    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="MARK",
        entity_id=mark.id,
        action=action,
        old_value=old_snapshot,
        new_value={
            "ia1_marks": str(mark.ia1_marks),
            "ia2_marks": str(mark.ia2_marks),
            "ese_marks": str(mark.ese_marks),
            "tw_marks": str(mark.tw_marks),
            "pr_or_marks": str(mark.pr_or_marks),
            "total_marks": str(mark.total_marks),
            "result_status": mark.result_status,
        },
        reason=reason.strip() or "Faculty marks update",
    )
    return mark


def upsert_monthly_attendance(
    session: Session,
    *,
    enrollment_id: int,
    year_month: str,
    lectures_conducted: int,
    lectures_attended: int,
    actor_user_id: int,
    reason: str,
) -> Attendance:
    """Create or update monthly attendance counts with bounds validation and audit logging."""
    if lectures_conducted < 0 or lectures_attended < 0:
        raise ValueError("Lecture counts cannot be negative.")
    if lectures_attended > lectures_conducted:
        raise ValueError("Lectures attended cannot exceed lectures conducted.")

    att = session.scalar(
        select(Attendance).where(
            Attendance.enrollment_id == enrollment_id,
            Attendance.year_month == year_month,
        )
    )
    old_snapshot: dict[str, Any] | None = None
    action = "CREATE"
    if att is None:
        att = Attendance(
            enrollment_id=enrollment_id,
            year_month=year_month,
            lectures_conducted=lectures_conducted,
            lectures_attended=lectures_attended,
            updated_by=actor_user_id,
        )
        session.add(att)
        session.flush()
    else:
        action = "UPDATE"
        old_snapshot = {
            "year_month": att.year_month,
            "lectures_conducted": att.lectures_conducted,
            "lectures_attended": att.lectures_attended,
        }
        att.lectures_conducted = lectures_conducted
        att.lectures_attended = lectures_attended
        att.updated_by = actor_user_id
        session.flush()

    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="ATTENDANCE",
        entity_id=att.id,
        action=action,
        old_value=old_snapshot,
        new_value={
            "year_month": att.year_month,
            "lectures_conducted": att.lectures_conducted,
            "lectures_attended": att.lectures_attended,
        },
        reason=reason.strip() or "Monthly attendance update",
    )
    return att
