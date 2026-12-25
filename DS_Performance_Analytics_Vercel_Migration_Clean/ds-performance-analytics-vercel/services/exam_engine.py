"""Configurable examination marks, grade, SGPA, and CGPA calculation engine."""

from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from config.constants import DEFAULT_GRADING_SCALE
from models import ExamScheme, SystemConfig


def load_grading_scale(session: Session) -> list[dict[str, Any]]:
    """Fetch the configured grading scale from system_configs (fallback to default)."""
    row = session.scalar(
        select(SystemConfig).where(SystemConfig.config_key == "grading_scale")
    )
    if row is None:
        return list(DEFAULT_GRADING_SCALE)
    try:
        parsed = json.loads(row.config_value_json)
        return parsed if isinstance(parsed, list) and parsed else list(DEFAULT_GRADING_SCALE)
    except json.JSONDecodeError:
        return list(DEFAULT_GRADING_SCALE)


def load_system_json_config(
    session: Session, config_key: str, fallback: dict[str, Any]
) -> dict[str, Any]:
    """Read a JSON dict configuration entry from system_configs."""
    row = session.scalar(select(SystemConfig).where(SystemConfig.config_key == config_key))
    if row is None:
        return dict(fallback)
    try:
        parsed = json.loads(row.config_value_json)
        return parsed if isinstance(parsed, dict) else dict(fallback)
    except json.JSONDecodeError:
        return dict(fallback)


def _round2(val: float) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_subject_result(
    scheme: ExamScheme,
    grading_scale: list[dict[str, Any]],
    *,
    ia1: float | None = None,
    ia2: float | None = None,
    ese: float | None = None,
    tw: float | None = None,
    pr_or: float | None = None,
    is_absent: bool = False,
) -> dict[str, Any]:
    """Compute subject totals, percentage, letter grade, grade point, and pass/KT status."""
    if is_absent:
        return {
            "ia_final": None,
            "total_marks": Decimal("0.00"),
            "percentage": Decimal("0.00"),
            "grade_letter": "F",
            "grade_point": Decimal("0.00"),
            "result_status": "ABSENT",
        }

    ia_final = 0.0
    ia_max_effective = 0.0
    if scheme.ia_agg_rule == "AVG" and (scheme.ia1_max > 0 or scheme.ia2_max > 0):
        ia_final = ((ia1 or 0.0) + (ia2 or 0.0)) / 2.0
        ia_max_effective = (scheme.ia1_max + scheme.ia2_max) / 2.0
    elif scheme.ia_agg_rule == "BEST":
        ia_final = max(ia1 or 0.0, ia2 or 0.0)
        ia_max_effective = float(max(scheme.ia1_max, scheme.ia2_max))
    elif scheme.ia_agg_rule == "SUM":
        ia_final = (ia1 or 0.0) + (ia2 or 0.0)
        ia_max_effective = float(scheme.ia1_max + scheme.ia2_max)

    total_max = ia_max_effective + scheme.ese_max + scheme.tw_max + scheme.pr_or_max
    total_obtained = ia_final + (ese or 0.0) + (tw or 0.0) + (pr_or or 0.0)
    pct = (total_obtained / total_max * 100.0) if total_max > 0 else 0.0

    min_ratio = float(scheme.min_pass_pct) / 100.0
    passed = pct >= float(scheme.min_pass_pct)
    if scheme.component_pass_req:
        if ia_max_effective > 0 and ia_final < ia_max_effective * min_ratio:
            passed = False
        if scheme.ese_max > 0 and (ese or 0.0) < scheme.ese_max * min_ratio:
            passed = False
        if scheme.tw_max > 0 and (tw or 0.0) < scheme.tw_max * min_ratio:
            passed = False
        if scheme.pr_or_max > 0 and (pr_or or 0.0) < scheme.pr_or_max * min_ratio:
            passed = False

    grade_letter = "F"
    grade_point = 0.0
    if passed:
        for bracket in grading_scale:
            if float(bracket["min_pct"]) <= pct <= float(bracket["max_pct"]):
                grade_letter = str(bracket["grade"])
                grade_point = float(bracket["grade_point"])
                break
        if grade_letter == "F" and pct >= float(scheme.min_pass_pct):
            grade_letter = "P"
            grade_point = 4.0

    return {
        "ia_final": _round2(ia_final) if ia_max_effective > 0 else None,
        "total_marks": _round2(total_obtained),
        "percentage": _round2(pct),
        "grade_letter": grade_letter,
        "grade_point": _round2(grade_point),
        "result_status": "PASS" if passed else "FAIL_KT",
    }


def compute_sgpa(credit_grade_pairs: list[tuple[int, float]]) -> float:
    """Calculate credit-weighted SGPA/CGPA rounded to 2 decimal places."""
    total_credits = sum(c for c, _ in credit_grade_pairs if c > 0)
    if total_credits == 0:
        return 0.0
    weighted_sum = sum(c * gp for c, gp in credit_grade_pairs if c > 0)
    return round(weighted_sum / total_credits, 2)
