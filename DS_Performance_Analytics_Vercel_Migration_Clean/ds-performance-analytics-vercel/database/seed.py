"""Idempotent institutional reference seeder + PDF-sourced 126-student roster loader.

Strictly preserves original student IDs, serial numbers, names, and emails without
inventing divisions, roll numbers, marks, attendance, SGPA, or CGPA.
"""

from datetime import date
from decimal import Decimal
import json
from pathlib import Path

import bcrypt
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config.constants import (
    DEFAULT_ATTENDANCE_THRESHOLD_PCT,
    DEFAULT_DIVISIONS,
    DEFAULT_GRADING_SCALE,
    DEFAULT_RISK_THRESHOLDS,
    ROLE_DESCRIPTIONS,
    UserRole,
)
from database.connection import get_session, init_db
from models import (
    AcademicYear,
    AuditLog,
    Division,
    ExamScheme,
    Faculty,
    FacultySubjectAssignment,
    Role,
    Semester,
    Student,
    Subject,
    SystemConfig,
    User,
)
from services.student_import_service import (
    commit_student_import,
    validate_and_preview_student_import,
)

DEFAULT_DEMO_PASSWORD = "Apsit@2026"
ROSTER_CSV_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "samples"
    / "apsit_ds_students_roster.csv"
)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _get_or_create_role(session: Session, name: str, description: str) -> Role:
    role = session.scalar(select(Role).where(Role.name == name))
    if role is None:
        role = Role(name=name, description=description)
        session.add(role)
        session.flush()
    return role


def _get_or_create_user(
    session: Session, role: Role, username: str, email: str, password_hash_val: str
) -> User:
    user = session.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(
            role_id=role.id,
            username=username,
            email=email,
            password_hash=password_hash_val,
            is_active=True,
        )
        session.add(user)
        session.flush()
    return user


def seed_database(session: Session, *, include_roster: bool = True) -> dict[str, int]:
    """Seed reference setup and (optionally) the 126 PDF-sourced student records with empty academics."""
    demo_hash = hash_password(DEFAULT_DEMO_PASSWORD)

    # 1. Roles
    roles: dict[str, Role] = {}
    for role_enum in UserRole:
        roles[role_enum.value] = _get_or_create_role(
            session, role_enum.value, ROLE_DESCRIPTIONS[role_enum.value]
        )

    # 2. Core System Users (Admin & HOD)
    admin_user = _get_or_create_user(
        session, roles[UserRole.ADMIN.value], "admin", "admin.ds@apsit.edu.in", demo_hash
    )
    hod_user = _get_or_create_user(
        session, roles[UserRole.HOD.value], "hod_ds", "hod.ds@apsit.edu.in", demo_hash
    )

    # 3. System Configs
    configs = [
        (
            "attendance_threshold_pct",
            json.dumps({"min_required_pct": DEFAULT_ATTENDANCE_THRESHOLD_PCT}),
            "Minimum subject attendance percentage required before defaulter flagging.",
        ),
        (
            "grading_scale",
            json.dumps(DEFAULT_GRADING_SCALE),
            "Configurable CBCS 10-point percentage-to-grade mapping.",
        ),
        (
            "risk_thresholds",
            json.dumps(DEFAULT_RISK_THRESHOLDS),
            "Rule-based academic risk thresholds for attendance, IA, KTs, and SGPA delta.",
        ),
    ]
    for key, val_json, desc in configs:
        if session.scalar(select(SystemConfig).where(SystemConfig.config_key == key)) is None:
            session.add(
                SystemConfig(
                    config_key=key,
                    config_value_json=val_json,
                    description=desc,
                    updated_by=admin_user.id,
                )
            )

    # 4. Academic Years
    ay_specs = [
        ("2025-26", date(2025, 7, 14), date(2026, 5, 30), False),
        ("2026-27", date(2026, 7, 13), date(2027, 5, 29), True),
    ]
    academic_years: dict[str, AcademicYear] = {}
    for label, start_d, end_d, is_cur in ay_specs:
        ay = session.scalar(select(AcademicYear).where(AcademicYear.year_label == label))
        if ay is None:
            ay = AcademicYear(
                year_label=label, start_date=start_d, end_date=end_d, is_current=is_cur
            )
            session.add(ay)
            session.flush()
        academic_years[label] = ay

    # 5. Semesters
    sem_specs = [
        ("2025-26", 1, "ODD", False),
        ("2025-26", 2, "EVEN", False),
        ("2026-27", 3, "ODD", True),
    ]
    semesters: dict[int, Semester] = {}
    for ay_label, sem_num, term_type, is_active in sem_specs:
        ay = academic_years[ay_label]
        sem = session.scalar(
            select(Semester).where(
                Semester.academic_year_id == ay.id, Semester.sem_number == sem_num
            )
        )
        if sem is None:
            sem = Semester(
                academic_year_id=ay.id,
                sem_number=sem_num,
                term_type=term_type,
                is_active=is_active,
            )
            session.add(sem)
            session.flush()
        semesters[sem_num] = sem

    # 6. Admin-Configurable Divisions (A1, A2, A3 defined as options, NOT assigned to students)
    divisions_by_year: dict[tuple[str, str], Division] = {}
    for ay_label, prog_year in [("2025-26", 1), ("2026-27", 2)]:
        ay = academic_years[ay_label]
        for div_code in DEFAULT_DIVISIONS:
            div = session.scalar(
                select(Division).where(
                    Division.academic_year_id == ay.id, Division.division_code == div_code
                )
            )
            if div is None:
                div = Division(
                    academic_year_id=ay.id, division_code=div_code, program_year=prog_year
                )
                session.add(div)
                session.flush()
            divisions_by_year[(ay_label, div_code)] = div

    # 7. Configurable Exam Schemes
    scheme_specs = [
        ("MU_THEORY_100_LAB_50", 20, 20, "AVG", 80, 25, 25, Decimal("40.00"), True, 4),
        ("MU_THEORY_ONLY_100", 20, 20, "AVG", 80, 0, 0, Decimal("40.00"), True, 3),
        ("MU_LAB_PROJECT_50", 0, 0, "NONE", 0, 25, 25, Decimal("40.00"), True, 2),
    ]
    schemes: dict[str, ExamScheme] = {}
    for s_name, ia1, ia2, rule, ese, tw, pr, min_p, comp_req, creds in scheme_specs:
        sch = session.scalar(select(ExamScheme).where(ExamScheme.scheme_name == s_name))
        if sch is None:
            sch = ExamScheme(
                scheme_name=s_name,
                ia1_max=ia1,
                ia2_max=ia2,
                ia_agg_rule=rule,
                ese_max=ese,
                tw_max=tw,
                pr_or_max=pr,
                min_pass_pct=min_p,
                component_pass_req=comp_req,
                credits=creds,
            )
            session.add(sch)
            session.flush()
        schemes[s_name] = sch

    # 8. Subjects (CSE Data Science Sem 1, Sem 2, Sem 3)
    subject_specs = [
        (1, "FEC101", "Engineering Mathematics I", "MU_THEORY_ONLY_100", "THEORY", False),
        (1, "FEC102", "Engineering Physics I", "MU_THEORY_100_LAB_50", "THEORY_LAB", False),
        (1, "FEC105", "C Programming", "MU_THEORY_100_LAB_50", "THEORY_LAB", False),
        (1, "FEL101", "Basic Workshop Practice I", "MU_LAB_PROJECT_50", "LAB", False),
        (2, "FEC201", "Engineering Mathematics II", "MU_THEORY_ONLY_100", "THEORY", False),
        (2, "FEC204", "Engineering Graphics", "MU_THEORY_100_LAB_50", "THEORY_LAB", False),
        (2, "FEC205", "Python Programming", "MU_THEORY_100_LAB_50", "THEORY_LAB", False),
        (2, "FEL204", "Professional Communication Lab", "MU_LAB_PROJECT_50", "LAB", False),
        (3, "DSC301", "Engineering Mathematics III", "MU_THEORY_ONLY_100", "THEORY", False),
        (3, "DSC302", "Discrete Structures & Graph Theory", "MU_THEORY_ONLY_100", "THEORY", False),
        (3, "DSC303", "Data Structures", "MU_THEORY_100_LAB_50", "THEORY_LAB", False),
        (3, "DSC304", "Database Management Systems", "MU_THEORY_100_LAB_50", "THEORY_LAB", False),
        (3, "DSL305", "Data Science Mini Project 1A", "MU_LAB_PROJECT_50", "PROJECT", False),
    ]
    subjects: dict[str, Subject] = {}
    for sem_num, code, name, sch_name, stype, is_elec in subject_specs:
        sem = semesters[sem_num]
        sub = session.scalar(
            select(Subject).where(Subject.semester_id == sem.id, Subject.subject_code == code)
        )
        if sub is None:
            sub = Subject(
                subject_code=code,
                subject_name=name,
                semester_id=sem.id,
                exam_scheme_id=schemes[sch_name].id,
                subject_type=stype,
                is_elective=is_elec,
            )
            session.add(sub)
            session.flush()
        subjects[code] = sub

    # 9. Faculty (HOD + 4 teaching faculty)
    faculty_specs = [
        ("hod_ds", "FAC-DS-001", "Dr. Priya Deshmukh", "Professor & HOD", "hod.ds@apsit.edu.in", hod_user),
        ("fac_sharma", "FAC-DS-002", "Prof. Rohan Sharma", "Assistant Professor", "rohan.sharma@apsit.edu.in", None),
        ("fac_kulkarni", "FAC-DS-003", "Prof. Sneha Kulkarni", "Assistant Professor", "sneha.kulkarni@apsit.edu.in", None),
        ("fac_patil", "FAC-DS-004", "Dr. Amit Patil", "Associate Professor", "amit.patil@apsit.edu.in", None),
        ("fac_joshi", "FAC-DS-005", "Prof. Meera Joshi", "Assistant Professor", "meera.joshi@apsit.edu.in", None),
    ]
    faculty_rows: dict[str, Faculty] = {}
    for uname, emp_code, fname, desig, email, existing_user in faculty_specs:
        f_user = existing_user or _get_or_create_user(
            session, roles[UserRole.FACULTY.value], uname, email, demo_hash
        )
        fac = session.scalar(select(Faculty).where(Faculty.employee_code == emp_code))
        if fac is None:
            fac = Faculty(
                user_id=f_user.id,
                employee_code=emp_code,
                full_name=fname,
                designation=desig,
                email=email,
                department="CSE (Data Science)",
            )
            session.add(fac)
            session.flush()
        faculty_rows[emp_code] = fac

    # 10. Faculty Subject Assignments (Sem 3 across A1, A2, A3)
    sem3_assignments = [
        ("FAC-DS-002", "DSC301", "A1", "THEORY"),
        ("FAC-DS-002", "DSC301", "A2", "THEORY"),
        ("FAC-DS-002", "DSC301", "A3", "THEORY"),
        ("FAC-DS-003", "DSC302", "A1", "THEORY"),
        ("FAC-DS-003", "DSC302", "A2", "THEORY"),
        ("FAC-DS-003", "DSC302", "A3", "THEORY"),
        ("FAC-DS-004", "DSC303", "A1", "THEORY"),
        ("FAC-DS-004", "DSC303", "A2", "THEORY"),
        ("FAC-DS-004", "DSC303", "A3", "THEORY"),
        ("FAC-DS-005", "DSC304", "A1", "THEORY"),
        ("FAC-DS-005", "DSC304", "A2", "THEORY"),
        ("FAC-DS-005", "DSC304", "A3", "THEORY"),
        ("FAC-DS-005", "DSL305", "A1", "LAB"),
        ("FAC-DS-005", "DSL305", "A2", "LAB"),
        ("FAC-DS-005", "DSL305", "A3", "LAB"),
    ]
    for emp_code, sub_code, div_code, assign_type in sem3_assignments:
        fac = faculty_rows[emp_code]
        sub = subjects[sub_code]
        div = divisions_by_year[("2026-27", div_code)]
        exists = session.scalar(
            select(FacultySubjectAssignment).where(
                FacultySubjectAssignment.faculty_id == fac.id,
                FacultySubjectAssignment.subject_id == sub.id,
                FacultySubjectAssignment.division_id == div.id,
                FacultySubjectAssignment.semester_id == semesters[3].id,
                FacultySubjectAssignment.assignment_type == assign_type,
            )
        )
        if exists is None:
            session.add(
                FacultySubjectAssignment(
                    faculty_id=fac.id,
                    subject_id=sub.id,
                    division_id=div.id,
                    semester_id=semesters[3].id,
                    assignment_type=assign_type,
                )
            )

    # 11. Import the 126 PDF-sourced students with NO invented division, marks, or attendance
    students_created = 0
    if include_roster and (session.scalar(select(func.count(Student.id))) or 0) == 0:
        roster_df = pd.read_csv(ROSTER_CSV_PATH)
        preview = validate_and_preview_student_import(session, roster_df)
        result = commit_student_import(
            session,
            preview,
            admission_year_id=academic_years["2025-26"].id,
            actor_user_id=admin_user.id,
            file_name="DS Dept.pdf (verified 126-student roster)",
            default_password=DEFAULT_DEMO_PASSWORD,
        )
        students_created = result["inserted"]

    if session.scalar(select(AuditLog.id).limit(1)) is None:
        session.add(
            AuditLog(
                actor_user_id=admin_user.id,
                entity_type="SYSTEM_SEED",
                entity_id=1,
                action="CREATE",
                old_value_json=None,
                new_value_json=json.dumps({"students_created": students_created}),
                reason="Initial institutional setup (no synthetic marks, attendance, or divisions).",
            )
        )

    return {
        "students_created": students_created,
        "enrollments_created": 0,
        "marks_created": 0,
        "attendance_created": 0,
    }


def main() -> None:
    """Initialize schema and seed reference data + 126 PDF-sourced student records."""
    init_db()
    with get_session() as session:
        summary = seed_database(session, include_roster=True)
    print(f"Seed completed successfully: {summary}")


if __name__ == "__main__":
    main()
