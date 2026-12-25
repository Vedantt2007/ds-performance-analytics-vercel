"""Admin setup CRUD services for academic structure, schemes, subjects, faculty, and users."""

from datetime import date
from decimal import Decimal
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from config.constants import UserRole
from models import (
    AcademicYear,
    Division,
    ExamScheme,
    Faculty,
    FacultySubjectAssignment,
    Role,
    Semester,
    Subject,
    SystemConfig,
    User,
)
from repositories.audit_repo import log_audit_event
from services.auth_service import hash_password


def create_academic_year(
    session: Session,
    *,
    year_label: str,
    start_date: date,
    end_date: date,
    is_current: bool,
    actor_user_id: int,
) -> AcademicYear:
    """Create a new academic year (and optionally mark it current)."""
    clean_label = year_label.strip()
    if not clean_label:
        raise ValueError("Academic year label is required (e.g., 2026-27).")
    if end_date <= start_date:
        raise ValueError("End date must be after start date.")
    if session.scalar(select(AcademicYear).where(AcademicYear.year_label == clean_label)):
        raise ValueError(f"Academic year '{clean_label}' already exists.")

    if is_current:
        for ay in session.scalars(select(AcademicYear).where(AcademicYear.is_current.is_(True))).all():
            ay.is_current = False

    ay = AcademicYear(
        year_label=clean_label, start_date=start_date, end_date=end_date, is_current=is_current
    )
    session.add(ay)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="ACADEMIC_YEAR",
        entity_id=ay.id,
        action="CREATE",
        new_value={"year_label": clean_label, "is_current": is_current},
        reason="Admin created academic year",
    )
    return ay


def create_semester(
    session: Session,
    *,
    academic_year_id: int,
    sem_number: int,
    term_type: str,
    is_active: bool,
    actor_user_id: int,
) -> Semester:
    """Create a semester under an academic year."""
    if not (1 <= sem_number <= 8):
        raise ValueError("Semester number must be between 1 and 8.")
    exists = session.scalar(
        select(Semester).where(
            Semester.academic_year_id == academic_year_id, Semester.sem_number == sem_number
        )
    )
    if exists is not None:
        raise ValueError(f"Semester {sem_number} already exists for this academic year.")

    if is_active:
        for sem in session.scalars(select(Semester).where(Semester.is_active.is_(True))).all():
            sem.is_active = False

    sem = Semester(
        academic_year_id=academic_year_id,
        sem_number=sem_number,
        term_type=term_type,
        is_active=is_active,
    )
    session.add(sem)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="SEMESTER",
        entity_id=sem.id,
        action="CREATE",
        new_value={"sem_number": sem_number, "term_type": term_type, "is_active": is_active},
        reason="Admin created semester",
    )
    return sem


def create_division(
    session: Session,
    *,
    academic_year_id: int,
    division_code: str,
    program_year: int,
    actor_user_id: int,
) -> Division:
    """Create a division (e.g., A1, A2, A3) for an academic year."""
    clean_code = division_code.strip().upper()
    if not clean_code:
        raise ValueError("Division code is required.")
    if session.scalar(
        select(Division).where(
            Division.academic_year_id == academic_year_id, Division.division_code == clean_code
        )
    ):
        raise ValueError(f"Division '{clean_code}' already exists in this academic year.")

    div = Division(
        academic_year_id=academic_year_id, division_code=clean_code, program_year=program_year
    )
    session.add(div)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="DIVISION",
        entity_id=div.id,
        action="CREATE",
        new_value={"division_code": clean_code, "program_year": program_year},
        reason="Admin created division",
    )
    return div


def create_exam_scheme(
    session: Session,
    *,
    scheme_name: str,
    ia1_max: int,
    ia2_max: int,
    ia_agg_rule: str,
    ese_max: int,
    tw_max: int,
    pr_or_max: int,
    min_pass_pct: float,
    component_pass_req: bool,
    credits: int,
    actor_user_id: int,
) -> ExamScheme:
    """Create a configurable examination assessment scheme."""
    clean_name = scheme_name.strip().upper()
    if not clean_name:
        raise ValueError("Scheme name is required.")
    if session.scalar(select(ExamScheme).where(ExamScheme.scheme_name == clean_name)):
        raise ValueError(f"Exam scheme '{clean_name}' already exists.")

    scheme = ExamScheme(
        scheme_name=clean_name,
        ia1_max=ia1_max,
        ia2_max=ia2_max,
        ia_agg_rule=ia_agg_rule,
        ese_max=ese_max,
        tw_max=tw_max,
        pr_or_max=pr_or_max,
        min_pass_pct=Decimal(str(min_pass_pct)),
        component_pass_req=component_pass_req,
        credits=credits,
    )
    session.add(scheme)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="EXAM_SCHEME",
        entity_id=scheme.id,
        action="CREATE",
        new_value={"scheme_name": clean_name, "credits": credits, "ia_agg_rule": ia_agg_rule},
        reason="Admin created configurable exam scheme",
    )
    return scheme


def create_subject(
    session: Session,
    *,
    subject_code: str,
    subject_name: str,
    semester_id: int,
    exam_scheme_id: int,
    subject_type: str,
    is_elective: bool,
    actor_user_id: int,
) -> Subject:
    """Create a subject in a semester linked to an exam scheme."""
    code = subject_code.strip().upper()
    name = " ".join(subject_name.strip().split())
    if not code or not name:
        raise ValueError("Subject code and name are required.")
    if session.scalar(
        select(Subject).where(Subject.semester_id == semester_id, Subject.subject_code == code)
    ):
        raise ValueError(f"Subject '{code}' already exists in this semester.")

    sub = Subject(
        subject_code=code,
        subject_name=name,
        semester_id=semester_id,
        exam_scheme_id=exam_scheme_id,
        subject_type=subject_type,
        is_elective=is_elective,
    )
    session.add(sub)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="SUBJECT",
        entity_id=sub.id,
        action="CREATE",
        new_value={"subject_code": code, "subject_name": name, "semester_id": semester_id},
        reason="Admin created subject",
    )
    return sub


def create_faculty_member(
    session: Session,
    *,
    employee_code: str,
    full_name: str,
    designation: str,
    email: str,
    username: str,
    password: str,
    actor_user_id: int,
) -> Faculty:
    """Create a Faculty account and profile."""
    emp_code = employee_code.strip().upper()
    clean_email = email.strip().lower()
    clean_user = username.strip()
    if not emp_code or not full_name.strip() or not clean_email or not clean_user:
        raise ValueError("Employee code, full name, email, and username are required.")

    if session.scalar(select(Faculty).where(Faculty.employee_code == emp_code)):
        raise ValueError(f"Employee code '{emp_code}' already exists.")
    if session.scalar(select(User).where((User.username == clean_user) | (User.email == clean_email))):
        raise ValueError("Username or email already exists.")

    fac_role = session.scalar(select(Role).where(Role.name == UserRole.FACULTY.value))
    if fac_role is None:
        raise ValueError("Faculty role missing.")

    user = User(
        role_id=fac_role.id,
        username=clean_user,
        email=clean_email,
        password_hash=hash_password(password),
        is_active=True,
    )
    session.add(user)
    session.flush()

    fac = Faculty(
        user_id=user.id,
        employee_code=emp_code,
        full_name=" ".join(full_name.strip().split()),
        designation=designation.strip(),
        email=clean_email,
        department="CSE (Data Science)",
        is_active=True,
    )
    session.add(fac)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="FACULTY",
        entity_id=fac.id,
        action="CREATE",
        new_value={"employee_code": emp_code, "full_name": fac.full_name},
        reason="Admin created faculty account",
    )
    return fac


def assign_faculty_subject(
    session: Session,
    *,
    faculty_id: int,
    subject_id: int,
    division_id: int,
    semester_id: int,
    assignment_type: str,
    actor_user_id: int,
) -> FacultySubjectAssignment:
    """Assign a faculty member to teach a subject in a division and semester."""
    exists = session.scalar(
        select(FacultySubjectAssignment).where(
            FacultySubjectAssignment.faculty_id == faculty_id,
            FacultySubjectAssignment.subject_id == subject_id,
            FacultySubjectAssignment.division_id == division_id,
            FacultySubjectAssignment.semester_id == semester_id,
            FacultySubjectAssignment.assignment_type == assignment_type,
        )
    )
    if exists is not None:
        raise ValueError("This faculty-subject-division assignment already exists.")

    fsa = FacultySubjectAssignment(
        faculty_id=faculty_id,
        subject_id=subject_id,
        division_id=division_id,
        semester_id=semester_id,
        assignment_type=assignment_type,
    )
    session.add(fsa)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="FACULTY_ASSIGNMENT",
        entity_id=fsa.id,
        action="CREATE",
        new_value={
            "faculty_id": faculty_id,
            "subject_id": subject_id,
            "division_id": division_id,
            "assignment_type": assignment_type,
        },
        reason="Admin assigned faculty to subject/division",
    )
    return fsa


def update_system_config_json(
    session: Session,
    *,
    config_key: str,
    new_value: dict[str, Any] | list[Any],
    actor_user_id: int,
    reason: str = "Admin updated system threshold",
) -> SystemConfig:
    """Update a configurable threshold/scale in system_configs with audit trail."""
    cfg = session.scalar(select(SystemConfig).where(SystemConfig.config_key == config_key))
    if cfg is None:
        raise ValueError(f"Config '{config_key}' not found.")

    old_val = cfg.config_value_json
    cfg.config_value_json = json.dumps(new_value)
    cfg.updated_by = actor_user_id
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="SYSTEM_CONFIG",
        entity_id=cfg.id,
        action="UPDATE",
        old_value={"json": old_val},
        new_value={"json": cfg.config_value_json},
        reason=reason,
    )
    return cfg


def toggle_user_active(
    session: Session, *, target_user_id: int, is_active: bool, actor_user_id: int
) -> User:
    """Enable or disable a user account with audit logging."""
    user = session.get(User, target_user_id)
    if user is None:
        raise ValueError("User not found.")
    if user.id == actor_user_id and not is_active:
        raise ValueError("You cannot deactivate your own active session account.")
    old_val = {"is_active": user.is_active}
    user.is_active = is_active
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="USER",
        entity_id=user.id,
        action="UPDATE",
        old_value=old_val,
        new_value={"is_active": is_active},
        reason="Admin toggled user active status",
    )
    return user
