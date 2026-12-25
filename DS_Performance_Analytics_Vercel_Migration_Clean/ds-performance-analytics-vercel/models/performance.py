"""Student enrollments, marks, monthly attendance, and import tracking ORM models."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base, utcnow

if TYPE_CHECKING:
    from models.academic import Division, Semester, Subject
    from models.people import Student


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint(
            "student_id", "subject_id", "semester_id", "attempt_no", name="uq_enrollments_attempt"
        ),
        Index("idx_enrollments_sem_div_sub", "semester_id", "division_id", "subject_id"),
        CheckConstraint("attempt_no >= 1", name="chk_enrollments_attempt"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("students.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    semester_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("semesters.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    division_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("divisions.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    attempt_no: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    is_backlog_attempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    student: Mapped["Student"] = relationship("Student", back_populates="enrollments")
    subject: Mapped["Subject"] = relationship("Subject", back_populates="enrollments")
    semester: Mapped["Semester"] = relationship("Semester", back_populates="enrollments")
    division: Mapped["Division | None"] = relationship("Division")
    mark: Mapped["Mark | None"] = relationship(
        "Mark", back_populates="enrollment", uselist=False, cascade="all, delete-orphan"
    )
    attendance_records: Mapped[list["Attendance"]] = relationship(
        "Attendance", back_populates="enrollment", cascade="all, delete-orphan"
    )


class Mark(Base):
    __tablename__ = "marks"
    __table_args__ = (
        UniqueConstraint("enrollment_id", name="uq_marks_enrollment"),
        Index("idx_marks_status_enrollment", "result_status", "enrollment_id"),
        CheckConstraint(
            "result_status IN ('PASS', 'FAIL_KT', 'ABSENT', 'PENDING')",
            name="chk_marks_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("enrollments.id", onupdate="CASCADE", ondelete="CASCADE"), nullable=False
    )
    ia1_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ia2_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ia_final: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ese_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    tw_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    pr_or_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    total_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    grade_letter: Mapped[str | None] = mapped_column(String(4), nullable=True)
    grade_point: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    result_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    enrollment: Mapped["Enrollment"] = relationship("Enrollment", back_populates="mark")


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        UniqueConstraint("enrollment_id", "year_month", name="uq_attendance_enroll_month"),
        Index("idx_attendance_month_enroll", "year_month", "enrollment_id"),
        CheckConstraint(
            "lectures_conducted >= 0 AND lectures_attended >= 0 AND lectures_attended <= lectures_conducted",
            name="chk_attendance_counts",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("enrollments.id", onupdate="CASCADE", ondelete="CASCADE"), nullable=False
    )
    year_month: Mapped[str] = mapped_column(String(7), nullable=False)
    lectures_conducted: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    lectures_attended: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    updated_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    enrollment: Mapped["Enrollment"] = relationship(
        "Enrollment", back_populates="attendance_records"
    )


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (Index("idx_import_batches_type_time", "import_type", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uploaded_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    import_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
