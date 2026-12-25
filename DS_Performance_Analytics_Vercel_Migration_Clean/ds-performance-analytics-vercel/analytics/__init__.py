"""Analytics package exports."""

from analytics.charts import (
    build_division_comparison_chart,
    build_marks_distribution_chart,
    build_monthly_attendance_chart,
    build_semester_progress_chart,
    build_student_subject_bar,
    build_subject_pass_chart,
)
from analytics.queries import (
    compute_student_sgpa_table,
    get_department_summary_kpis,
    get_faculty_assignments_df,
    get_filter_options,
    get_monthly_attendance_df,
    get_performance_records_df,
    get_student_directory_df,
)
from analytics.risk_engine import evaluate_student_risks

__all__ = [
    "compute_student_sgpa_table",
    "get_department_summary_kpis",
    "get_faculty_assignments_df",
    "get_filter_options",
    "get_monthly_attendance_df",
    "get_performance_records_df",
    "get_student_directory_df",
    "evaluate_student_risks",
    "build_division_comparison_chart",
    "build_marks_distribution_chart",
    "build_monthly_attendance_chart",
    "build_semester_progress_chart",
    "build_student_subject_bar",
    "build_subject_pass_chart",
]
