"""Student, faculty, and teaching assignment ORM models."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base, utcnow

if TYPE_CHECKING:
    from models.academic import AcademicYear, Division, Semester, Subject
    from models.auth import User
    from models.performance import Enrollment


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_students_user"),
        UniqueConstraint("sr_no", name="uq_students_sr_no"),
        UniqueConstraint("student_uid", name="uq_students_uid"),
        UniqueConstraint("email", name="uq_students_email"),
        UniqueConstraint("current_division_id", "roll_number", name="uq_students_div_roll"),
        Index("idx_students_name", "full_name"),
        Index("idx_students_status", "status"),
        CheckConstraint(
            "status IN ('ACTIVE', 'GRADUATED', 'DROPPED', 'YEAR_DOWN')",
            name="chk_students_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    sr_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    student_uid: Mapped[str] = mapped_column(String(32), nullable=False)
    roll_number: Mapped[str | None] = mapped_column(String(16), nullable=True)
    first_name: Mapped[str] = mapped_column(String(60), nullable=False)
    last_name: Mapped[str] = mapped_column(String(60), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    current_division_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("divisions.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    current_semester_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("semesters.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    lab_batch: Mapped[str | None] = mapped_column(String(16), nullable=True)
    admission_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    is_dse: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    user: Mapped["User | None"] = relationship("User", back_populates="student_profile")
    current_division: Mapped["Division | None"] = relationship("Division", back_populates="students")
    current_semester: Mapped["Semester | None"] = relationship("Semester")
    admission_year: Mapped["AcademicYear"] = relationship("AcademicYear")
    enrollments: Mapped[list["Enrollment"]] = relationship("Enrollment", back_populates="student")


class Faculty(Base):
    __tablename__ = "faculty"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_faculty_user"),
        UniqueConstraint("employee_code", name="uq_faculty_emp_code"),
        UniqueConstraint("email", name="uq_faculty_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    employee_code: Mapped[str] = mapped_column(String(32), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    designation: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False, default="CSE (Data Science)")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    user: Mapped["User | None"] = relationship("User", back_populates="faculty_profile")
    subject_assignments: Mapped[list["FacultySubjectAssignment"]] = relationship(
        "FacultySubjectAssignment", back_populates="faculty"
    )


class FacultySubjectAssignment(Base):
    __tablename__ = "faculty_subject_assignments"
    __table_args__ = (
        UniqueConstraint(
            "faculty_id",
            "subject_id",
            "division_id",
            "semester_id",
            "assignment_type",
            name="uq_fsa_assignment",
        ),
        Index("idx_fsa_div_sem", "division_id", "semester_id"),
        CheckConstraint(
            "assignment_type IN ('THEORY', 'LAB', 'COORDINATOR')",
            name="chk_fsa_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    faculty_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("faculty.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    subject_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subjects.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    division_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("divisions.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    semester_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("semesters.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    assignment_type: Mapped[str] = mapped_column(String(24), nullable=False, default="THEORY")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    faculty: Mapped["Faculty"] = relationship("Faculty", back_populates="subject_assignments")
    subject: Mapped["Subject"] = relationship("Subject", back_populates="faculty_assignments")
    division: Mapped["Division"] = relationship("Division")
    semester: Mapped["Semester"] = relationship("Semester")
