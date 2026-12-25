"""Database-backed analytical query builders returning clean DataFrames.

Handles empty academic states (missing marks, attendance, or unassigned divisions)
without inventing placeholder numbers.
"""

from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from models import (
    AcademicYear,
    Attendance,
    Division,
    Enrollment,
    ExamScheme,
    Faculty,
    FacultySubjectAssignment,
    Mark,
    Semester,
    Student,
    Subject,
)
from services.exam_engine import compute_sgpa


def get_filter_options(session: Session) -> dict[str, Any]:
    """Return available academic years, semesters, divisions, and subjects for UI filters."""
    years = session.scalars(select(AcademicYear).order_by(AcademicYear.year_label.desc())).all()
    semesters = session.scalars(
        select(Semester).options(joinedload(Semester.academic_year)).order_by(Semester.sem_number)
    ).all()
    divisions = session.scalars(
        select(Division).options(joinedload(Division.academic_year)).order_by(Division.division_code)
    ).all()
    subjects = session.scalars(select(Subject).order_by(Subject.semester_id, Subject.subject_code)).all()

    return {
        "academic_years": [{"id": y.id, "label": y.year_label, "is_current": y.is_current} for y in years],
        "semesters": [
            {
                "id": s.id,
                "sem_number": s.sem_number,
                "term_type": s.term_type,
                "academic_year_id": s.academic_year_id,
                "year_label": s.academic_year.year_label,
                "is_active": s.is_active,
                "label": f"Sem {s.sem_number} ({s.academic_year.year_label})",
            }
            for s in semesters
        ],
        "divisions": [
            {
                "id": d.id,
                "division_code": d.division_code,
                "academic_year_id": d.academic_year_id,
                "year_label": d.academic_year.year_label,
                "program_year": d.program_year,
                "label": f"{d.division_code} ({d.academic_year.year_label})",
            }
            for d in divisions
        ],
        "subjects": [
            {
                "id": sub.id,
                "subject_code": sub.subject_code,
                "subject_name": sub.subject_name,
                "semester_id": sub.semester_id,
                "label": f"{sub.subject_code} — {sub.subject_name}",
            }
            for sub in subjects
        ],
    }


def get_department_summary_kpis(session: Session) -> dict[str, Any]:
    """Fetch top-level department entity counts without assuming division assignments."""
    total_students = (
        session.scalar(select(func.count(Student.id)).where(Student.status == "ACTIVE")) or 0
    )
    unassigned_students = (
        session.scalar(
            select(func.count(Student.id)).where(
                Student.status == "ACTIVE", Student.current_division_id.is_(None)
            )
        )
        or 0
    )
    total_faculty = (
        session.scalar(select(func.count(Faculty.id)).where(Faculty.is_active.is_(True))) or 0
    )
    active_sem = session.scalar(select(Semester).where(Semester.is_active.is_(True)))
    active_divisions = 0
    if active_sem is not None:
        active_divisions = (
            session.scalar(
                select(func.count(Division.id)).where(
                    Division.academic_year_id == active_sem.academic_year_id
                )
            )
            or 0
        )
    return {
        "total_students": int(total_students),
        "unassigned_students": int(unassigned_students),
        "total_faculty": int(total_faculty),
        "active_divisions": int(active_divisions),
        "active_sem_number": active_sem.sem_number if active_sem else None,
    }


def get_performance_records_df(
    session: Session,
    *,
    academic_year_id: int | None = None,
    semester_id: int | None = None,
    division_code: str | None = None,
    subject_id: int | None = None,
) -> pd.DataFrame:
    """Return flattened enrollment + mark + attendance DataFrame without inventing missing metrics."""
    att_subq = (
        select(
            Attendance.enrollment_id.label("enrollment_id"),
            func.sum(Attendance.lectures_conducted).label("conducted"),
            func.sum(Attendance.lectures_attended).label("attended"),
        )
        .group_by(Attendance.enrollment_id)
        .subquery()
    )

    stmt = (
        select(
            Enrollment.id.label("enrollment_id"),
            Student.id.label("student_id"),
            Student.student_uid.label("student_uid"),
            Student.roll_number.label("roll_number"),
            Student.full_name.label("student_name"),
            Student.email.label("email"),
            Student.lab_batch.label("lab_batch"),
            Division.id.label("division_id"),
            func.coalesce(Division.division_code, "Unassigned").label("division_code"),
            AcademicYear.id.label("academic_year_id"),
            AcademicYear.year_label.label("year_label"),
            Semester.id.label("semester_id"),
            Semester.sem_number.label("sem_number"),
            Subject.id.label("subject_id"),
            Subject.subject_code.label("subject_code"),
            Subject.subject_name.label("subject_name"),
            ExamScheme.credits.label("credits"),
            Mark.ia1_marks.label("ia1_marks"),
            Mark.ia2_marks.label("ia2_marks"),
            Mark.ia_final.label("ia_final"),
            Mark.ese_marks.label("ese_marks"),
            Mark.tw_marks.label("tw_marks"),
            Mark.pr_or_marks.label("pr_or_marks"),
            Mark.total_marks.label("total_marks"),
            Mark.percentage.label("percentage"),
            Mark.grade_letter.label("grade_letter"),
            Mark.grade_point.label("grade_point"),
            func.coalesce(Mark.result_status, "PENDING").label("result_status"),
            func.coalesce(att_subq.c.conducted, 0).label("lectures_conducted"),
            func.coalesce(att_subq.c.attended, 0).label("lectures_attended"),
        )
        .join(Student, Enrollment.student_id == Student.id)
        .outerjoin(Division, Enrollment.division_id == Division.id)
        .join(Semester, Enrollment.semester_id == Semester.id)
        .join(AcademicYear, Semester.academic_year_id == AcademicYear.id)
        .join(Subject, Enrollment.subject_id == Subject.id)
        .join(ExamScheme, Subject.exam_scheme_id == ExamScheme.id)
        .outerjoin(Mark, Mark.enrollment_id == Enrollment.id)
        .outerjoin(att_subq, att_subq.c.enrollment_id == Enrollment.id)
    )

    if academic_year_id is not None:
        stmt = stmt.where(AcademicYear.id == academic_year_id)
    if semester_id is not None:
        stmt = stmt.where(Semester.id == semester_id)
    if division_code and division_code != "All":
        if division_code == "Unassigned":
            stmt = stmt.where(Enrollment.division_id.is_(None))
        else:
            stmt = stmt.where(Division.division_code == division_code)
    if subject_id is not None:
        stmt = stmt.where(Subject.id == subject_id)

    rows = session.execute(stmt).mappings().all()
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame([dict(r) for r in rows])
    numeric_cols = [
        "ia1_marks",
        "ia2_marks",
        "ia_final",
        "ese_marks",
        "tw_marks",
        "pr_or_marks",
        "total_marks",
        "percentage",
        "grade_point",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["lectures_conducted"] = df["lectures_conducted"].astype(int)
    df["lectures_attended"] = df["lectures_attended"].astype(int)
    # Leave attendance_pct as NaN when no lectures have been conducted/recorded yet
    df["attendance_pct"] = (
        (df["lectures_attended"] / df["lectures_conducted"].replace(0, pd.NA)) * 100.0
    ).astype("Float64").round(2)
    return df


def compute_student_sgpa_table(perf_df: pd.DataFrame) -> pd.DataFrame:
    """Compute per-student per-semester SGPA, KT count, avg %, and attendance % when data exists."""
    if perf_df.empty:
        return pd.DataFrame()

    records: list[dict[str, Any]] = []
    grouped = perf_df.groupby(
        [
            "student_id",
            "student_uid",
            "roll_number",
            "student_name",
            "division_code",
            "semester_id",
            "sem_number",
            "year_label",
        ],
        dropna=False,
    )
    for keys, grp in grouped:
        pairs = [
            (int(row["credits"]), float(row["grade_point"]))
            for _, row in grp.iterrows()
            if pd.notna(row["grade_point"])
        ]
        sgpa: float | None = compute_sgpa(pairs) if pairs else None
        kt_count = int((grp["result_status"] == "FAIL_KT").sum())
        cond = int(grp["lectures_conducted"].sum())
        att = int(grp["lectures_attended"].sum())
        att_pct: float | None = round((att / cond * 100.0), 2) if cond > 0 else None
        avg_pct: float | None = (
            round(float(grp["percentage"].mean()), 2) if grp["percentage"].notna().any() else None
        )
        records.append(
            {
                "student_id": keys[0],
                "student_uid": keys[1],
                "roll_number": keys[2] or "—",
                "student_name": keys[3],
                "division_code": keys[4] or "Unassigned",
                "semester_id": keys[5],
                "sem_number": int(keys[6]),
                "year_label": keys[7],
                "subjects_count": len(grp),
                "sgpa": sgpa,
                "avg_percentage": avg_pct,
                "kt_count": kt_count,
                "attendance_pct": att_pct,
            }
        )
    return pd.DataFrame(records)


def get_student_directory_df(
    session: Session, *, division_code: str | None = None, search: str | None = None
) -> pd.DataFrame:
    """Return student directory preserving Unassigned division/semester and empty academics."""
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
    perf_df = get_performance_records_df(session)

    metrics_by_student: dict[int, tuple[float | None, int, float | None]] = {}
    if not perf_df.empty:
        for stu_id, grp in perf_df.groupby("student_id"):
            pairs = [
                (int(r["credits"]), float(r["grade_point"]))
                for _, r in grp.iterrows()
                if pd.notna(r["grade_point"])
            ]
            cgpa: float | None = compute_sgpa(pairs) if pairs else None
            kt_total = int((grp["result_status"] == "FAIL_KT").sum())
            cond = int(grp["lectures_conducted"].sum())
            att = int(grp["lectures_attended"].sum())
            att_pct: float | None = round(att / cond * 100.0, 2) if cond > 0 else None
            metrics_by_student[int(stu_id)] = (cgpa, kt_total, att_pct)

    rows = []
    q = (search or "").strip().lower()
    for stu in students:
        div = stu.current_division.division_code if stu.current_division else "Unassigned"
        sem_label = (
            f"Sem {stu.current_semester.sem_number} ({stu.current_semester.academic_year.year_label})"
            if stu.current_semester and stu.current_semester.academic_year
            else "Unassigned"
        )
        if division_code and division_code != "All" and div != division_code:
            continue
        if q and not (
            q in stu.full_name.lower()
            or q in stu.student_uid.lower()
            or (stu.roll_number and q in stu.roll_number.lower())
            or q in stu.email.lower()
            or (stu.sr_no is not None and q == str(stu.sr_no))
        ):
            continue
        cgpa, kt_total, att_pct = metrics_by_student.get(stu.id, (None, 0, None))
        rows.append(
            {
                "Sr. No": stu.sr_no if stu.sr_no is not None else "—",
                "Student ID": stu.student_uid,
                "Roll No": stu.roll_number or "—",
                "First Name": stu.first_name,
                "Last Name": stu.last_name,
                "Full Name": stu.full_name,
                "Email": stu.email,
                "Division": div,
                "Semester": sem_label,
                "Lab Batch": stu.lab_batch or "—",
                "Admission Batch": stu.admission_year.year_label if stu.admission_year else "—",
                "CGPA": cgpa,
                "Attendance %": att_pct,
                "Total KTs": kt_total,
                "Status": stu.status,
            }
        )
    return pd.DataFrame(rows)


def get_monthly_attendance_df(
    session: Session,
    *,
    semester_id: int | None = None,
    division_code: str | None = None,
    student_id: int | None = None,
) -> pd.DataFrame:
    """Return monthly attendance trend DataFrame."""
    stmt = (
        select(
            Attendance.year_month.label("year_month"),
            func.coalesce(Division.division_code, "Unassigned").label("division_code"),
            Subject.subject_code.label("subject_code"),
            Subject.subject_name.label("subject_name"),
            Semester.sem_number.label("sem_number"),
            func.sum(Attendance.lectures_conducted).label("conducted"),
            func.sum(Attendance.lectures_attended).label("attended"),
        )
        .join(Enrollment, Attendance.enrollment_id == Enrollment.id)
        .outerjoin(Division, Enrollment.division_id == Division.id)
        .join(Subject, Enrollment.subject_id == Subject.id)
        .join(Semester, Enrollment.semester_id == Semester.id)
    )
    if semester_id is not None:
        stmt = stmt.where(Semester.id == semester_id)
    if division_code and division_code != "All":
        if division_code == "Unassigned":
            stmt = stmt.where(Enrollment.division_id.is_(None))
        else:
            stmt = stmt.where(Division.division_code == division_code)
    if student_id is not None:
        stmt = stmt.where(Enrollment.student_id == student_id)

    stmt = stmt.group_by(
        Attendance.year_month,
        Division.division_code,
        Subject.subject_code,
        Subject.subject_name,
        Semester.sem_number,
    ).order_by(Attendance.year_month)

    rows = session.execute(stmt).mappings().all()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame([dict(r) for r in rows])
    df["conducted"] = df["conducted"].astype(int)
    df["attended"] = df["attended"].astype(int)
    df["attendance_pct"] = (
        (df["attended"] / df["conducted"].replace(0, pd.NA)) * 100.0
    ).astype("Float64").round(2)
    return df


def get_faculty_assignments_df(session: Session, faculty_id: int | None = None) -> pd.DataFrame:
    """Return teaching assignments scoped to a faculty member or all faculty."""
    stmt = (
        select(
            FacultySubjectAssignment.id.label("assignment_id"),
            Faculty.id.label("faculty_id"),
            Faculty.employee_code.label("employee_code"),
            Faculty.full_name.label("faculty_name"),
            Subject.id.label("subject_id"),
            Subject.subject_code.label("subject_code"),
            Subject.subject_name.label("subject_name"),
            Division.id.label("division_id"),
            Division.division_code.label("division_code"),
            Semester.id.label("semester_id"),
            Semester.sem_number.label("sem_number"),
            FacultySubjectAssignment.assignment_type.label("assignment_type"),
        )
        .join(Faculty, FacultySubjectAssignment.faculty_id == Faculty.id)
        .join(Subject, FacultySubjectAssignment.subject_id == Subject.id)
        .join(Division, FacultySubjectAssignment.division_id == Division.id)
        .join(Semester, FacultySubjectAssignment.semester_id == Semester.id)
        .order_by(Semester.sem_number, Subject.subject_code, Division.division_code)
    )
    if faculty_id is not None:
        stmt = stmt.where(Faculty.id == faculty_id)

    rows = session.execute(stmt).mappings().all()
    return pd.DataFrame([dict(r) for r in rows])
