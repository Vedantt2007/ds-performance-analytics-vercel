"""PDF, Excel, and CSV student extraction, validation, preview, and safe import service."""

from dataclasses import dataclass, field
from io import BytesIO
import re
from typing import Any

import pandas as pd
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.constants import UserRole
from models import ImportBatch, Role, Student, User
from repositories.audit_repo import log_audit_event
from services.auth_service import hash_password

DEFAULT_STUDENT_PASSWORD = "Apsit@2026"

# Matches rows like: "1 NIKHIL DHORMALE 25107001@apsit.edu.in"
# or multi-word first name: "117 HARMAN SINGH BANWAIT 25107126@apsit.edu.in"
_PDF_ROW_RE = re.compile(
    r"^\s*(\d{1,4})\s+([A-Za-z][A-Za-z.\s'-]*?)\s+([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\s*$"
)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


@dataclass
class ImportPreviewResult:
    """Validation & duplicate-check breakdown before committing a student import."""

    valid_rows: pd.DataFrame
    duplicate_rows: pd.DataFrame
    invalid_rows: pd.DataFrame
    total_rows: int
    raw_preview: pd.DataFrame = field(default_factory=pd.DataFrame)


def _normalize_name(raw: str) -> str:
    """Normalize whitespace and apply clean Title Case to student names."""
    return " ".join(str(raw).strip().split()).title()


def _split_pdf_name(full_tokens_str: str) -> tuple[str, str]:
    """Split extracted name tokens into (first_name, last_name)."""
    parts = [p for p in full_tokens_str.strip().split() if p]
    if len(parts) == 0:
        return "", ""
    if len(parts) == 1:
        return _normalize_name(parts[0]), ""
    # Last token is surname; preceding tokens form first/middle name (e.g. "Harman Singh", "Banwait")
    return _normalize_name(" ".join(parts[:-1])), _normalize_name(parts[-1])


def parse_students_from_pdf(file_bytes: bytes) -> pd.DataFrame:
    """Extract student rows (sr_no, first_name, last_name, email) from an APSIT roster PDF."""
    reader = PdfReader(BytesIO(file_bytes))
    extracted: list[dict[str, Any]] = []

    for page_idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        # Clean common table/whitespace artifacts and examine line by line
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        buffer = ""
        for line in lines:
            # Skip table header lines
            low = line.lower()
            if "sr. no" in low or ("first name" in low and "last name" in low):
                continue

            candidate = f"{buffer} {line}".strip() if buffer else line
            match = _PDF_ROW_RE.match(candidate)
            if match:
                sr_str, name_blob, email = match.groups()
                first_name, last_name = _split_pdf_name(name_blob)
                extracted.append(
                    {
                        "sr_no": int(sr_str),
                        "first_name": first_name,
                        "last_name": last_name,
                        "email": email.strip().lower(),
                        "source_page": page_idx,
                    }
                )
                buffer = ""
            else:
                # Handle wrapped table lines where sr_no/name is on one line and email on the next
                if re.match(r"^\d{1,4}\b", line):
                    buffer = line
                elif buffer:
                    buffer = f"{buffer} {line}"
                    match2 = _PDF_ROW_RE.match(buffer)
                    if match2:
                        sr_str, name_blob, email = match2.groups()
                        first_name, last_name = _split_pdf_name(name_blob)
                        extracted.append(
                            {
                                "sr_no": int(sr_str),
                                "first_name": first_name,
                                "last_name": last_name,
                                "email": email.strip().lower(),
                                "source_page": page_idx,
                            }
                        )
                        buffer = ""
                else:
                    buffer = ""

    return pd.DataFrame(extracted)


def _canonicalize_tabular_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map flexible CSV/Excel column headers to canonical schema fields."""
    col_map: dict[str, str] = {}
    for col in df.columns:
        norm = re.sub(r"[^a-z0-9]", "", str(col).strip().lower())
        if norm in ("srno", "sr", "serialno", "serialnumber"):
            col_map[col] = "sr_no"
        elif norm in ("firstname", "fname"):
            col_map[col] = "first_name"
        elif norm in ("lastname", "lname", "surname"):
            col_map[col] = "last_name"
        elif norm in ("email", "emailaddress", "instituteemail", "mail"):
            col_map[col] = "email"
        elif norm in ("studentuid", "studentid", "uid", "moodleid"):
            col_map[col] = "student_uid"

    renamed = df.rename(columns=col_map).copy()
    required = {"first_name", "last_name", "email"}
    missing = required - set(renamed.columns)
    if missing:
        raise ValueError(
            f"Missing required column(s): {', '.join(sorted(missing))}. "
            "Expected headers like: Sr. No, First Name, Last Name, Email Address."
        )
    if "sr_no" not in renamed.columns:
        renamed["sr_no"] = range(1, len(renamed) + 1)
    return renamed


def parse_students_from_csv(file_bytes: bytes) -> pd.DataFrame:
    """Parse student roster from CSV bytes."""
    df = pd.read_csv(BytesIO(file_bytes))
    return _canonicalize_tabular_columns(df)


def parse_students_from_excel(file_bytes: bytes) -> pd.DataFrame:
    """Parse student roster from Excel (.xlsx) bytes."""
    df = pd.read_excel(BytesIO(file_bytes))
    return _canonicalize_tabular_columns(df)


def extract_students_from_upload(file_name: str, file_bytes: bytes) -> pd.DataFrame:
    """Dispatch extraction by file extension (.pdf, .csv, .xlsx)."""
    lower = file_name.lower().strip()
    if lower.endswith(".pdf"):
        df = parse_students_from_pdf(file_bytes)
        if df.empty:
            raise ValueError(
                "Could not extract any student rows from the PDF. "
                "Ensure it is a text-based PDF with Sr. No, Name, and Email columns."
            )
        return df
    if lower.endswith(".csv"):
        return parse_students_from_csv(file_bytes)
    if lower.endswith((".xlsx", ".xls")):
        return parse_students_from_excel(file_bytes)
    raise ValueError("Unsupported file type. Please upload a .pdf, .xlsx, or .csv file.")


def validate_and_preview_student_import(
    session: Session, raw_df: pd.DataFrame
) -> ImportPreviewResult:
    """Validate extracted student records and detect in-file & DB duplicates without overwriting."""
    if raw_df.empty:
        empty = pd.DataFrame()
        return ImportPreviewResult(empty, empty, empty, 0, empty)

    existing_uids = {u.lower() for u in session.scalars(select(Student.student_uid)).all()}
    existing_emails = {e.lower() for e in session.scalars(select(Student.email)).all()}
    existing_sr_nos = {
        int(s) for s in session.scalars(select(Student.sr_no)).all() if s is not None
    }
    existing_usernames = {u.lower() for u in session.scalars(select(User.username)).all()}

    seen_uids: set[str] = set()
    seen_emails: set[str] = set()
    seen_sr_nos: set[int] = set()

    valid_list: list[dict[str, Any]] = []
    dup_list: list[dict[str, Any]] = []
    invalid_list: list[dict[str, Any]] = []

    for row_idx, row in raw_df.iterrows():
        line_no = int(row_idx) + 1 if isinstance(row_idx, (int, float)) else 1
        errors: list[str] = []

        # Parse sr_no
        sr_no_val: int | None = None
        raw_sr = row.get("sr_no")
        if pd.isna(raw_sr) or str(raw_sr).strip() == "":
            errors.append("Missing Sr. No")
        else:
            try:
                sr_no_val = int(float(str(raw_sr).strip()))
                if sr_no_val <= 0:
                    errors.append("Sr. No must be positive")
            except ValueError:
                errors.append(f"Invalid Sr. No '{raw_sr}'")

        first_name = _normalize_name(row.get("first_name", "")) if pd.notna(row.get("first_name")) else ""
        last_name = _normalize_name(row.get("last_name", "")) if pd.notna(row.get("last_name")) else ""
        if not first_name:
            errors.append("Missing First Name")
        if not last_name:
            errors.append("Missing Last Name")

        email = str(row.get("email", "")).strip().lower() if pd.notna(row.get("email")) else ""
        if not email or not _EMAIL_RE.match(email):
            errors.append(f"Invalid email '{email}'")

        # Preserve original student ID from explicit column or email local part (e.g. 25107001)
        explicit_uid = str(row.get("student_uid", "")).strip() if pd.notna(row.get("student_uid")) else ""
        student_uid = explicit_uid or (email.split("@")[0] if "@" in email else "")
        if not student_uid:
            errors.append("Could not derive Student ID")

        record = {
            "row_no": line_no,
            "sr_no": sr_no_val,
            "student_uid": student_uid,
            "first_name": first_name,
            "last_name": last_name,
            "full_name": f"{first_name} {last_name}".strip(),
            "email": email,
        }

        if errors:
            invalid_list.append({**record, "status": "INVALID", "reason": "; ".join(errors)})
            continue

        # Duplicate checks (in-file first, then DB)
        dup_reasons: list[str] = []
        if student_uid.lower() in seen_uids or email in seen_emails or (sr_no_val in seen_sr_nos):
            dup_reasons.append("Duplicate record within uploaded file")
        if (
            student_uid.lower() in existing_uids
            or student_uid.lower() in existing_usernames
            or email in existing_emails
            or (sr_no_val in existing_sr_nos)
        ):
            dup_reasons.append("Already exists in database (skipped — no overwrite)")

        if dup_reasons:
            dup_list.append({**record, "status": "DUPLICATE", "reason": "; ".join(dup_reasons)})
            continue

        seen_uids.add(student_uid.lower())
        seen_emails.add(email)
        if sr_no_val is not None:
            seen_sr_nos.add(sr_no_val)
        valid_list.append({**record, "status": "VALID_NEW", "reason": "Ready to import"})

    valid_df = pd.DataFrame(valid_list)
    dup_df = pd.DataFrame(dup_list)
    invalid_df = pd.DataFrame(invalid_list)
    preview_df = pd.concat([valid_df, dup_df, invalid_df], ignore_index=True)

    return ImportPreviewResult(
        valid_rows=valid_df,
        duplicate_rows=dup_df,
        invalid_rows=invalid_df,
        total_rows=len(raw_df),
        raw_preview=preview_df,
    )


def commit_student_import(
    session: Session,
    preview: ImportPreviewResult,
    *,
    admission_year_id: int,
    actor_user_id: int,
    file_name: str,
    default_password: str = DEFAULT_STUDENT_PASSWORD,
) -> dict[str, int]:
    """Commit validated new student records transactionally without inventing division or marks."""
    if preview.valid_rows.empty:
        return {"inserted": 0, "skipped_duplicates": len(preview.duplicate_rows), "invalid": len(preview.invalid_rows)}

    student_role = session.scalar(select(Role).where(Role.name == UserRole.STUDENT.value))
    if student_role is None:
        raise ValueError("Student role is missing in database.")

    pw_hash = hash_password(default_password)
    inserted = 0

    for _, row in preview.valid_rows.iterrows():
        user = User(
            role_id=student_role.id,
            username=str(row["student_uid"]),
            email=str(row["email"]),
            password_hash=pw_hash,
            is_active=True,
        )
        session.add(user)
        session.flush()

        stu = Student(
            user_id=user.id,
            sr_no=int(row["sr_no"]) if pd.notna(row["sr_no"]) else None,
            student_uid=str(row["student_uid"]),
            roll_number=None,  # Must be admin-configured when division is assigned
            first_name=str(row["first_name"]),
            last_name=str(row["last_name"]),
            full_name=str(row["full_name"]),
            email=str(row["email"]),
            current_division_id=None,  # Division not in PDF — Admin assigns A1/A2/A3
            current_semester_id=None,
            lab_batch=None,
            admission_year_id=admission_year_id,
            is_dse=False,
            status="ACTIVE",
        )
        session.add(stu)
        session.flush()
        inserted += 1

    batch = ImportBatch(
        uploaded_by=actor_user_id,
        import_type="STUDENTS_ROSTER",
        file_name=file_name,
        total_rows=preview.total_rows,
        inserted_rows=inserted,
        updated_rows=0,
        failed_rows=len(preview.invalid_rows) + len(preview.duplicate_rows),
        status="COMPLETED",
    )
    session.add(batch)
    session.flush()

    log_audit_event(
        session,
        actor_user_id=actor_user_id,
        entity_type="IMPORT_BATCH",
        entity_id=batch.id,
        action="CREATE",
        old_value=None,
        new_value={
            "file_name": file_name,
            "inserted_students": inserted,
            "skipped_duplicates": len(preview.duplicate_rows),
            "invalid_rows": len(preview.invalid_rows),
        },
        reason=f"Bulk student import from {file_name}",
    )
    return {
        "inserted": inserted,
        "skipped_duplicates": len(preview.duplicate_rows),
        "invalid": len(preview.invalid_rows),
    }
