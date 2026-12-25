"""Academic calendar, divisions, configurable exam schemes, subjects, and system settings."""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base, utcnow

if TYPE_CHECKING:
    from models.people import FacultySubjectAssignment, Student
    from models.performance import Enrollment


class AcademicYear(Base):
    __tablename__ = "academic_years"
    __table_args__ = (
        UniqueConstraint("year_label", name="uq_academic_years_label"),
        CheckConstraint("end_date > start_date", name="chk_academic_years_dates"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year_label: Mapped[str] = mapped_column(String(16), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    semesters: Mapped[list["Semester"]] = relationship("Semester", back_populates="academic_year")
    divisions: Mapped[list["Division"]] = relationship("Division", back_populates="academic_year")


class Semester(Base):
    __tablename__ = "semesters"
    __table_args__ = (
        UniqueConstraint("academic_year_id", "sem_number", name="uq_semesters_year_num"),
        Index("idx_semesters_active", "is_active"),
        CheckConstraint("sem_number BETWEEN 1 AND 8", name="chk_semesters_num"),
        CheckConstraint("term_type IN ('ODD', 'EVEN')", name="chk_semesters_term"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    sem_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    term_type: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    academic_year: Mapped["AcademicYear"] = relationship("AcademicYear", back_populates="semesters")
    subjects: Mapped[list["Subject"]] = relationship("Subject", back_populates="semester")
    enrollments: Mapped[list["Enrollment"]] = relationship("Enrollment", back_populates="semester")


class Division(Base):
    __tablename__ = "divisions"
    __table_args__ = (
        UniqueConstraint("academic_year_id", "division_code", name="uq_divisions_year_code"),
        CheckConstraint("program_year BETWEEN 1 AND 4", name="chk_divisions_program_year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("academic_years.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    division_code: Mapped[str] = mapped_column(String(16), nullable=False)
    program_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    academic_year: Mapped["AcademicYear"] = relationship("AcademicYear", back_populates="divisions")
    students: Mapped[list["Student"]] = relationship("Student", back_populates="current_division")


class ExamScheme(Base):
    __tablename__ = "exam_schemes"
    __table_args__ = (
        UniqueConstraint("scheme_name", name="uq_exam_schemes_name"),
        CheckConstraint("ia_agg_rule IN ('AVG', 'BEST', 'SUM', 'NONE')", name="chk_exam_schemes_ia_rule"),
        CheckConstraint("min_pass_pct BETWEEN 0.00 AND 100.00", name="chk_exam_schemes_pass_pct"),
        CheckConstraint("credits >= 0", name="chk_exam_schemes_credits"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scheme_name: Mapped[str] = mapped_column(String(80), nullable=False)
    ia1_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=20)
    ia2_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=20)
    ia_agg_rule: Mapped[str] = mapped_column(String(16), nullable=False, default="AVG")
    ese_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=80)
    tw_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=25)
    pr_or_max: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=25)
    min_pass_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("40.00"))
    component_pass_req: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    credits: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    subjects: Mapped[list["Subject"]] = relationship("Subject", back_populates="exam_scheme")


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("semester_id", "subject_code", name="uq_subjects_sem_code"),
        Index("idx_subjects_scheme", "exam_scheme_id"),
        CheckConstraint(
            "subject_type IN ('THEORY', 'THEORY_LAB', 'LAB', 'PROJECT')",
            name="chk_subjects_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_code: Mapped[str] = mapped_column(String(24), nullable=False)
    subject_name: Mapped[str] = mapped_column(String(150), nullable=False)
    semester_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("semesters.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    exam_scheme_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("exam_schemes.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    subject_type: Mapped[str] = mapped_column(String(24), nullable=False, default="THEORY_LAB")
    is_elective: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    semester: Mapped["Semester"] = relationship("Semester", back_populates="subjects")
    exam_scheme: Mapped["ExamScheme"] = relationship("ExamScheme", back_populates="subjects")
    faculty_assignments: Mapped[list["FacultySubjectAssignment"]] = relationship(
        "FacultySubjectAssignment", back_populates="subject"
    )
    enrollments: Mapped[list["Enrollment"]] = relationship("Enrollment", back_populates="subject")


class SystemConfig(Base):
    __tablename__ = "system_configs"
    __table_args__ = (UniqueConstraint("config_key", name="uq_system_configs_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_key: Mapped[str] = mapped_column(String(64), nullable=False)
    config_value_json: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", onupdate="CASCADE", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
