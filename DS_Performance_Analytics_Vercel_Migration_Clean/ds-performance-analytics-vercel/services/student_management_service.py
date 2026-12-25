"""Student search, profile inspection, division assignment, and semester enrollment services."""

from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from models import Division, Enrollment, Semester, Student, Subject
from repositories.audit_repo import log_audit_event


def search_students_df(
    session: Session,
    *,
    query: str = "",
    division_filter: str = "All",
    semester_filter: str = "All",
    status_filter: str = "All",
) -> pd.DataFrame:
    """Search and filter student roster preserving Unassigned division/semester states."""
    stmt = (
        select(Student)
        .options(
            joinedload(Student.current_division),
            joinedload(Student.current_semester).joinedload(Semester.academic_year),
            joinedload(Student.admission_year),
        )
        .order_by(Student.sr_no.asc().nullslast(), Student.student_uid.asc())
    )
    students = session.scalars(stmt).all()

    q = query.strip().lower()
    rows: list[dict[str, Any]] = []
    for stu in students:
        div_label = stu.current_division.division_code if stu.current_division else "Unassigned"
        sem_label = (
            f"Sem {stu.current_semester.sem_number} ({stu.current_semester.academic_year.year_label})"
            if stu.current_semester and stu.current_semester.academic_year
            else "Unassigned"
        )
        if division_filter != "All" and div_label != division_filter:
            continue
        if semester_filter != "All" and sem_label != semester_filter:
            continue
        if status_filter != "All" and stu.status != status_filter:
            continue
        if q and not (
            q in stu.full_name.lower()
            or q in stu.student_uid.lower()
            or q in stu.email.lower()
            or (stu.roll_number and q in stu.roll_number.lower())
            or (stu.sr_no is not None and q == str(stu.sr_no))
        ):
            continue

        rows.append(
            {
                "id": stu.id,
                "Sr. No": stu.sr_no if stu.sr_no is not None else "—",
                "Student ID": stu.student_uid,
                "First Name": stu.first_name,
                "Last Name": stu.last_name,
                "Full Name": stu.full_name,
                "Email": stu.email,
                "Division": div_label,
                "Roll No": stu.roll_number or "—",
                "Lab Batch": stu.lab_batch or "—",
                "Semester": sem_label,
                "Admission Batch": stu.admission_year.year_label if stu.admission_year else "—",
                "Status": stu.status,
            }
        )
    return pd.DataFrame(rows)


def assign_division_to_students(
    session: Session,
    *,
    student_ids: list[int],
    division_id: int | None,
    actor_user_id: int,
    auto_assign_roll_numbers: bool = False,
    roll_start_index: int = 1,
    lab_batch: str | None = None,
    reason: str = "Admin division configuration",
) -> int:
    """Assign (or clear) A1/A2/A3 division and optional roll numbers for selected students."""
    if not student_ids:
        return 0

    div_obj: Division | None = None
    if division_id is not None:
        div_obj = session.get(Division, division_id)
        if div_obj is None:
            raise ValueError("Selected division does not exist.")

    students = list(
        session.scalars(
            select(Student)
            .where(Student.id.in_(student_ids))
            .order_by(Student.sr_no.asc().nullslast(), Student.student_uid.asc())
        ).all()
    )

    updated = 0
    for idx, stu in enumerate(students):
        old_state = {
            "current_division_id": stu.current_division_id,
            "roll_number": stu.roll_number,
            "lab_batch": stu.lab_batch,
        }
        stu.current_division_id = division_id
        if division_id is None:
            stu.roll_number = None
            stu.lab_batch = None
        else:
            if auto_assign_roll_numbers and div_obj is not None:
                stu.roll_number = f"{div_obj.division_code}-{roll_start_index + idx:02d}"
            if lab_batch is not None:
                stu.lab_batch = lab_batch.strip() or None

        # Keep active enrollments synchronized with student's configured division
        enrollments = session.scalars(
            select(Enrollment).where(Enrollment.student_id == stu.id)
        ).all()
        for enr in enrollments:
            enr.division_id = division_id

        session.flush()
        log_audit_event(
            session,
            actor_user_id=actor_user_id,
            entity_type="STUDENT",
            entity_id=stu.id,
            action="UPDATE",
            old_value=old_state,
            new_value={
                "current_division_id": stu.current_division_id,
                "roll_number": stu.roll_number,
                "lab_batch": stu.lab_batch,
            },
            reason=reason,
        )
        updated += 1

    return updated


def assign_semester_and_subjects(
    session: Session,
    *,
    student_ids: list[int],
    semester_id: int,
    subject_ids: list[int],
    actor_user_id: int,
    reason: str = "Admin semester enrollment assignment",
) -> dict[str, int]:
    """Assign semester and optional subject enrollments (leaving marks & attendance empty)."""
    if not student_ids:
        return {"students_updated": 0, "enrollments_created": 0}

    sem = session.get(Semester, semester_id)
    if sem is None:
        raise ValueError("Selected semester not found.")

    valid_subjects = (
        list(session.scalars(select(Subject).where(Subject.id.in_(subject_ids))).all())
        if subject_ids
        else []
    )
    for sub in valid_subjects:
        if sub.semester_id != semester_id:
            raise ValueError(f"Subject {sub.subject_code} does not belong to Semester {sem.sem_number}.")

    students = list(session.scalars(select(Student).where(Student.id.in_(student_ids))).all())
    students_updated = 0
    enrollments_created = 0

    for stu in students:
        old_sem = stu.current_semester_id
        if old_sem != semester_id:
            stu.current_semester_id = semester_id
            session.flush()
            log_audit_event(
                session,
                actor_user_id=actor_user_id,
                entity_type="STUDENT",
                entity_id=stu.id,
                action="UPDATE",
                old_value={"current_semester_id": old_sem},
                new_value={"current_semester_id": semester_id},
                reason=reason,
            )
        students_updated += 1

        for sub in valid_subjects:
            exists = session.scalar(
                select(Enrollment).where(
                    Enrollment.student_id == stu.id,
                    Enrollment.subject_id == sub.id,
                    Enrollment.semester_id == semester_id,
                    Enrollment.attempt_no == 1,
                )
            )
            if exists is None:
                session.add(
                    Enrollment(
                        student_id=stu.id,
                        subject_id=sub.id,
                        semester_id=semester_id,
                        division_id=stu.current_division_id,
                        attempt_no=1,
                        is_backlog_attempt=False,
                    )
                )
                enrollments_created += 1

    session.flush()
    return {
        "students_updated": students_updated,
        "enrollments_created": enrollments_created,
    }


def update_student_details(
    session: Session,
    *,
    student_id: int,
    first_name: str,
    last_name: str,
    email: str,
    roll_number: str | None,
    lab_batch: str | None,
    status: str,
    is_dse: bool,
    actor_user_id: int,
    reason: str = "Admin profile update",
) -> Student:
    """Update editable profile metadata for a single student with audit logging."""
    stu = session.get(Student, student_id)
    if stu is None:
        raise ValueError("Student not found.")

    old_val = {
        "first_name": stu.first_name,
        "last_name": stu.last_name,
        "email": stu.email,
        "roll_number": stu.roll_number,
        "lab_batch": stu.lab_batch,
        "status": stu.status,
        "is_dse": stu.is_dse,
    }

    stu.first_name = " ".join(first_name.strip().split())
    stu.last_name = " ".join(last_name.strip().split())
    stu.full_name = f"{stu.first_name} {stu.last_name}".strip()
    stu.email = email.strip().lower()
    stu.roll_number = roll_number.strip() if roll_number and roll_number.strip() else None
    stu.lab_batch = lab_batch.strip() if lab_batch and lab_batch.strip() else None
    stu.status = status
    stu.is_dse = is_dse

    if stu.user is not None:
        stu.user.email = stu.email

    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="STUDENT",
        entity_id=stu.id,
        action="UPDATE",
        old_value=old_val,
        new_value={
            "first_name": stu.first_name,
            "last_name": stu.last_name,
            "email": stu.email,
            "roll_number": stu.roll_number,
            "lab_batch": stu.lab_batch,
            "status": stu.status,
            "is_dse": stu.is_dse,
        },
        reason=reason,
    )
    return stu
