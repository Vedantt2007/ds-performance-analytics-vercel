"""Bulk Excel/CSV import validation, preview, conflict detection, and commit for Marks & Attendance."""

from dataclasses import dataclass
from io import BytesIO
import re
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from models import Attendance, Division, Enrollment, ExamScheme, ImportBatch, Mark, Student, Subject
from repositories.audit_repo import log_audit_event
from services.marks_attendance_service import update_enrollment_mark, upsert_monthly_attendance

_YEAR_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass
class AcademicImportPreview:
    """Structured preview categorizing new, conflicting, duplicate, and invalid rows."""

    new_rows: pd.DataFrame
    conflict_rows: pd.DataFrame
    invalid_rows: pd.DataFrame
    total_rows: int
    preview_df: pd.DataFrame


def _read_tabular_bytes(file_name: str, file_bytes: bytes) -> pd.DataFrame:
    lower = file_name.lower().strip()
    if lower.endswith(".csv"):
        return pd.read_csv(BytesIO(file_bytes))
    if lower.endswith((".xlsx", ".xls")):
        return pd.read_excel(BytesIO(file_bytes))
    raise ValueError("Unsupported file format. Please upload .xlsx or .csv.")


def generate_marks_template_csv(
    session: Session, *, subject_id: int, semester_id: int, division_code: str
) -> bytes:
    """Generate a pre-filled CSV template for enrolled students matching the subject ExamScheme."""
    stmt = (
        select(Enrollment)
        .join(Student, Enrollment.student_id == Student.id)
        .outerjoin(Division, Enrollment.division_id == Division.id)
        .options(joinedload(Enrollment.student), joinedload(Enrollment.subject).joinedload(Subject.exam_scheme))
        .where(Enrollment.subject_id == subject_id, Enrollment.semester_id == semester_id)
        .order_by(Student.sr_no.asc().nullslast(), Student.student_uid.asc())
    )
    if division_code == "Unassigned":
        stmt = stmt.where(Enrollment.division_id.is_(None))
    elif division_code != "All":
        stmt = stmt.where(Division.division_code == division_code)

    enrollments = session.scalars(stmt).all()
    rows = []
    for enr in enrollments:
        sch: ExamScheme = enr.subject.exam_scheme
        row: dict[str, Any] = {
            "student_uid": enr.student.student_uid,
            "roll_number": enr.student.roll_number or "",
            "student_name": enr.student.full_name,
        }
        if sch.ia1_max > 0:
            row["ia1"] = ""
        if sch.ia2_max > 0:
            row["ia2"] = ""
        if sch.ese_max > 0:
            row["ese"] = ""
        if sch.tw_max > 0:
            row["tw"] = ""
        if sch.pr_or_max > 0:
            row["pr_or"] = ""
        rows.append(row)

    if not rows:
        rows.append({"student_uid": "25107001", "ia1": "", "ia2": "", "ese": "", "tw": "", "pr_or": ""})
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def generate_attendance_template_csv(
    session: Session, *, subject_id: int, semester_id: int, division_code: str, year_month: str = "2026-08"
) -> bytes:
    """Generate a pre-filled monthly attendance CSV template for enrolled students."""
    stmt = (
        select(Enrollment)
        .join(Student, Enrollment.student_id == Student.id)
        .outerjoin(Division, Enrollment.division_id == Division.id)
        .options(joinedload(Enrollment.student))
        .where(Enrollment.subject_id == subject_id, Enrollment.semester_id == semester_id)
        .order_by(Student.sr_no.asc().nullslast(), Student.student_uid.asc())
    )
    if division_code == "Unassigned":
        stmt = stmt.where(Enrollment.division_id.is_(None))
    elif division_code != "All":
        stmt = stmt.where(Division.division_code == division_code)

    enrollments = session.scalars(stmt).all()
    rows = [
        {
            "student_uid": enr.student.student_uid,
            "roll_number": enr.student.roll_number or "",
            "student_name": enr.student.full_name,
            "year_month": year_month,
            "lectures_conducted": "",
            "lectures_attended": "",
        }
        for enr in enrollments
    ]
    if not rows:
        rows.append(
            {
                "student_uid": "25107001",
                "year_month": year_month,
                "lectures_conducted": "",
                "lectures_attended": "",
            }
        )
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def preview_bulk_marks_import(
    session: Session,
    *,
    file_name: str,
    file_bytes: bytes,
    subject_id: int,
    semester_id: int,
    division_code: str,
) -> AcademicImportPreview:
    """Validate marks Excel/CSV upload against ExamScheme bounds and detect existing conflicts."""
    raw_df = _read_tabular_bytes(file_name, file_bytes)
    raw_df.columns = [str(c).strip().lower() for c in raw_df.columns]
    if "student_uid" not in raw_df.columns:
        raise ValueError("Missing required column: 'student_uid'.")

    subject = session.scalar(
        select(Subject).options(joinedload(Subject.exam_scheme)).where(Subject.id == subject_id)
    )
    if subject is None:
        raise ValueError("Selected subject not found.")
    scheme = subject.exam_scheme

    stmt = (
        select(Enrollment)
        .join(Student, Enrollment.student_id == Student.id)
        .outerjoin(Division, Enrollment.division_id == Division.id)
        .options(joinedload(Enrollment.student), joinedload(Enrollment.mark))
        .where(Enrollment.subject_id == subject_id, Enrollment.semester_id == semester_id)
    )
    if division_code == "Unassigned":
        stmt = stmt.where(Enrollment.division_id.is_(None))
    elif division_code != "All":
        stmt = stmt.where(Division.division_code == division_code)

    enroll_by_uid = {enr.student.student_uid: enr for enr in session.scalars(stmt).unique().all()}

    seen_uids: set[str] = set()
    new_rows, conflict_rows, invalid_rows = [], [], []

    def _parse_opt_num(val: Any, label: str, max_v: int, errs: list[str]) -> float | None:
        if max_v <= 0 or pd.isna(val) or str(val).strip() == "":
            return None
        try:
            num = float(val)
        except (ValueError, TypeError):
            errs.append(f"{label} '{val}' is not numeric")
            return None
        if num < 0 or num > max_v:
            errs.append(f"{label} ({num}) must be 0–{max_v}")
            return None
        return num

    for idx, row in raw_df.iterrows():
        errs: list[str] = []
        uid = str(row.get("student_uid", "")).strip()
        if uid.endswith(".0"):
            uid = uid[:-2]
        if not uid:
            errs.append("Missing student_uid")
        elif uid in seen_uids:
            errs.append("Duplicate student_uid in uploaded file")

        enr = enroll_by_uid.get(uid)
        if uid and enr is None:
            errs.append("Student is not enrolled in selected subject/division/semester")

        ia1 = _parse_opt_num(row.get("ia1"), "IA1", scheme.ia1_max, errs)
        ia2 = _parse_opt_num(row.get("ia2"), "IA2", scheme.ia2_max, errs)
        ese = _parse_opt_num(row.get("ese"), "ESE", scheme.ese_max, errs)
        tw = _parse_opt_num(row.get("tw"), "TW", scheme.tw_max, errs)
        pr_or = _parse_opt_num(row.get("pr_or"), "PR/OR", scheme.pr_or_max, errs)

        if not errs and all(v is None for v in (ia1, ia2, ese, tw, pr_or)):
            errs.append("At least one assessment mark is required")

        rec = {
            "row_no": int(idx) + 1,
            "enrollment_id": enr.id if enr else None,
            "student_uid": uid,
            "student_name": enr.student.full_name if enr else "—",
            "ia1": ia1,
            "ia2": ia2,
            "ese": ese,
            "tw": tw,
            "pr_or": pr_or,
        }

        if errs:
            invalid_rows.append({**rec, "status": "INVALID", "reason": "; ".join(errs)})
            continue

        seen_uids.add(uid)
        if enr is not None and enr.mark is not None:
            if enr.mark.is_locked:
                invalid_rows.append({**rec, "status": "INVALID", "reason": "Existing mark record is locked"})
            else:
                conflict_rows.append(
                    {
                        **rec,
                        "status": "CONFLICT",
                        "reason": f"Existing mark found (Total={enr.mark.total_marks}, {enr.mark.result_status})",
                    }
                )
        else:
            new_rows.append({**rec, "status": "NEW", "reason": "Ready to insert"})

    n_df = pd.DataFrame(new_rows)
    c_df = pd.DataFrame(conflict_rows)
    i_df = pd.DataFrame(invalid_rows)
    return AcademicImportPreview(
        new_rows=n_df,
        conflict_rows=c_df,
        invalid_rows=i_df,
        total_rows=len(raw_df),
        preview_df=pd.concat([n_df, c_df, i_df], ignore_index=True),
    )


def commit_bulk_marks_import(
    session: Session,
    preview: AcademicImportPreview,
    *,
    actor_user_id: int,
    file_name: str,
    overwrite_conflicts: bool,
    reason: str,
) -> dict[str, int]:
    """Commit validated marks import with explicit conflict handling and audit trail."""
    inserted = 0
    updated = 0

    for _, r in preview.new_rows.iterrows():
        update_enrollment_mark(
            session,
            enrollment_id=int(r["enrollment_id"]),
            actor_user_id=actor_user_id,
            ia1=None if pd.isna(r["ia1"]) else float(r["ia1"]),
            ia2=None if pd.isna(r["ia2"]) else float(r["ia2"]),
            ese=None if pd.isna(r["ese"]) else float(r["ese"]),
            tw=None if pd.isna(r["tw"]) else float(r["tw"]),
            pr_or=None if pd.isna(r["pr_or"]) else float(r["pr_or"]),
            reason=f"Bulk marks import ({file_name}): {reason}",
        )
        inserted += 1

    if overwrite_conflicts:
        for _, r in preview.conflict_rows.iterrows():
            update_enrollment_mark(
                session,
                enrollment_id=int(r["enrollment_id"]),
                actor_user_id=actor_user_id,
                ia1=None if pd.isna(r["ia1"]) else float(r["ia1"]),
                ia2=None if pd.isna(r["ia2"]) else float(r["ia2"]),
                ese=None if pd.isna(r["ese"]) else float(r["ese"]),
                tw=None if pd.isna(r["tw"]) else float(r["tw"]),
                pr_or=None if pd.isna(r["pr_or"]) else float(r["pr_or"]),
                reason=f"Audited bulk overwrite ({file_name}): {reason}",
            )
            updated += 1

    batch = ImportBatch(
        uploaded_by=actor_user_id,
        import_type="MARKS",
        file_name=file_name,
        total_rows=preview.total_rows,
        inserted_rows=inserted,
        updated_rows=updated,
        failed_rows=len(preview.invalid_rows) + (0 if overwrite_conflicts else len(preview.conflict_rows)),
        status="COMPLETED",
    )
    session.add(batch)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="IMPORT_BATCH",
        entity_id=batch.id,
        action="IMPORT_UPDATE" if updated else "CREATE",
        new_value={"file_name": file_name, "inserted": inserted, "updated": updated},
        reason=reason,
    )
    return {"inserted": inserted, "updated": updated}


def preview_bulk_attendance_import(
    session: Session,
    *,
    file_name: str,
    file_bytes: bytes,
    subject_id: int,
    semester_id: int,
    division_code: str,
) -> AcademicImportPreview:
    """Validate monthly attendance Excel/CSV upload and detect conflicts."""
    raw_df = _read_tabular_bytes(file_name, file_bytes)
    raw_df.columns = [str(c).strip().lower() for c in raw_df.columns]
    req = {"student_uid", "year_month", "lectures_conducted", "lectures_attended"}
    missing = req - set(raw_df.columns)
    if missing:
        raise ValueError(f"Missing required column(s): {', '.join(sorted(missing))}.")

    stmt = (
        select(Enrollment)
        .join(Student, Enrollment.student_id == Student.id)
        .outerjoin(Division, Enrollment.division_id == Division.id)
        .options(joinedload(Enrollment.student), joinedload(Enrollment.attendance_records))
        .where(Enrollment.subject_id == subject_id, Enrollment.semester_id == semester_id)
    )
    if division_code == "Unassigned":
        stmt = stmt.where(Enrollment.division_id.is_(None))
    elif division_code != "All":
        stmt = stmt.where(Division.division_code == division_code)

    enroll_by_uid = {enr.student.student_uid: enr for enr in session.scalars(stmt).unique().all()}
    seen_keys: set[tuple[str, str]] = set()
    new_rows, conflict_rows, invalid_rows = [], [], []

    for idx, row in raw_df.iterrows():
        errs: list[str] = []
        uid = str(row.get("student_uid", "")).strip()
        if uid.endswith(".0"):
            uid = uid[:-2]
        ym = str(row.get("year_month", "")).strip()
        if not uid:
            errs.append("Missing student_uid")
        if not _YEAR_MONTH_RE.match(ym):
            errs.append(f"Invalid year_month '{ym}' (expected YYYY-MM)")
        elif (uid, ym) in seen_keys:
            errs.append("Duplicate (student_uid, year_month) in file")

        enr = enroll_by_uid.get(uid)
        if uid and enr is None:
            errs.append("Student not enrolled in selected subject/division/semester")

        conducted, attended = 0, 0
        try:
            conducted = int(float(row.get("lectures_conducted")))
            attended = int(float(row.get("lectures_attended")))
            if conducted < 0 or attended < 0:
                errs.append("Lecture counts cannot be negative")
            elif attended > conducted:
                errs.append(f"lectures_attended ({attended}) > lectures_conducted ({conducted})")
        except (ValueError, TypeError):
            errs.append("Lecture counts must be whole numbers")

        rec = {
            "row_no": int(idx) + 1,
            "enrollment_id": enr.id if enr else None,
            "student_uid": uid,
            "student_name": enr.student.full_name if enr else "—",
            "year_month": ym,
            "lectures_conducted": conducted,
            "lectures_attended": attended,
        }
        if errs:
            invalid_rows.append({**rec, "status": "INVALID", "reason": "; ".join(errs)})
            continue

        seen_keys.add((uid, ym))
        existing_att = next((a for a in enr.attendance_records if a.year_month == ym), None)
        if existing_att is not None:
            conflict_rows.append(
                {
                    **rec,
                    "status": "CONFLICT",
                    "reason": f"Existing {ym} record ({existing_att.lectures_attended}/{existing_att.lectures_conducted})",
                }
            )
        else:
            new_rows.append({**rec, "status": "NEW", "reason": "Ready to insert"})

    n_df = pd.DataFrame(new_rows)
    c_df = pd.DataFrame(conflict_rows)
    i_df = pd.DataFrame(invalid_rows)
    return AcademicImportPreview(
        new_rows=n_df,
        conflict_rows=c_df,
        invalid_rows=i_df,
        total_rows=len(raw_df),
        preview_df=pd.concat([n_df, c_df, i_df], ignore_index=True),
    )


def commit_bulk_attendance_import(
    session: Session,
    preview: AcademicImportPreview,
    *,
    actor_user_id: int,
    file_name: str,
    overwrite_conflicts: bool,
    reason: str,
) -> dict[str, int]:
    """Commit validated monthly attendance import with explicit conflict handling and audit trail."""
    inserted = 0
    updated = 0

    for _, r in preview.new_rows.iterrows():
        upsert_monthly_attendance(
            session,
            enrollment_id=int(r["enrollment_id"]),
            year_month=str(r["year_month"]),
            lectures_conducted=int(r["lectures_conducted"]),
            lectures_attended=int(r["lectures_attended"]),
            actor_user_id=actor_user_id,
            reason=f"Bulk attendance import ({file_name}): {reason}",
        )
        inserted += 1

    if overwrite_conflicts:
        for _, r in preview.conflict_rows.iterrows():
            upsert_monthly_attendance(
                session,
                enrollment_id=int(r["enrollment_id"]),
                year_month=str(r["year_month"]),
                lectures_conducted=int(r["lectures_conducted"]),
                lectures_attended=int(r["lectures_attended"]),
                actor_user_id=actor_user_id,
                reason=f"Audited bulk overwrite ({file_name}): {reason}",
            )
            updated += 1

    batch = ImportBatch(
        uploaded_by=actor_user_id,
        import_type="ATTENDANCE",
        file_name=file_name,
        total_rows=preview.total_rows,
        inserted_rows=inserted,
        updated_rows=updated,
        failed_rows=len(preview.invalid_rows) + (0 if overwrite_conflicts else len(preview.conflict_rows)),
        status="COMPLETED",
    )
    session.add(batch)
    session.flush()
    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="IMPORT_BATCH",
        entity_id=batch.id,
        action="IMPORT_UPDATE" if updated else "CREATE",
        new_value={"file_name": file_name, "inserted": inserted, "updated": updated},
        reason=reason,
    )
    return {"inserted": inserted, "updated": updated}
