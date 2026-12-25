"""Transparent rule-based academic risk assessment engine (Module H).

Never invents scores or attendance; returns 'Awaiting Data' when real records are absent.
"""

from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from config.constants import DEFAULT_RISK_THRESHOLDS
from services.exam_engine import compute_sgpa, load_system_json_config


def evaluate_student_risks(
    session: Session, perf_df: pd.DataFrame
) -> pd.DataFrame:
    """Evaluate deterministic academic risk rules per student from configured thresholds."""
    if perf_df.empty:
        return pd.DataFrame()

    thresholds = load_system_json_config(
        session, "risk_thresholds", dict(DEFAULT_RISK_THRESHOLDS)
    )
    att_crit = float(thresholds.get("attendance_critical_pct", 65.0))
    att_watch = float(thresholds.get("attendance_watchlist_pct", 75.0))
    ia_low_pct = float(thresholds.get("ia_low_pct", 40.0))
    kt_watch = int(thresholds.get("kt_watchlist_count", 1))
    kt_crit = int(thresholds.get("kt_critical_count", 2))
    sgpa_drop_thr = float(thresholds.get("sgpa_drop_threshold", 0.75))

    rows: list[dict[str, Any]] = []
    for student_id, grp in perf_df.groupby("student_id"):
        latest_sem = int(grp["sem_number"].max())
        latest_grp = grp[grp["sem_number"] == latest_sem]

        cond = int(latest_grp["lectures_conducted"].sum())
        att = int(latest_grp["lectures_attended"].sum())
        att_pct: float | None = round(att / cond * 100.0, 2) if cond > 0 else None

        graded_rows = grp[grp["grade_point"].notna()]
        total_kts = int((grp["result_status"] == "FAIL_KT").sum())
        latest_kts = int((latest_grp["result_status"] == "FAIL_KT").sum())

        ia_rows = latest_grp[latest_grp["ia_final"].notna()]
        low_ia_subjects: list[str] = []
        if not ia_rows.empty:
            for _, r in ia_rows.iterrows():
                if float(r["ia_final"]) < (20.0 * (ia_low_pct / 100.0)):
                    low_ia_subjects.append(f"{r['subject_code']} ({r['ia_final']:.1f}/20)")

        sem_sgpas: list[tuple[int, float]] = []
        for s_num, s_grp in graded_rows.groupby("sem_number"):
            pairs = [
                (int(r["credits"]), float(r["grade_point"]))
                for _, r in s_grp.iterrows()
                if pd.notna(r["grade_point"])
            ]
            if pairs:
                sem_sgpas.append((int(s_num), compute_sgpa(pairs)))
        sem_sgpas.sort(key=lambda x: x[0])

        sgpa_delta: float | None = None
        if len(sem_sgpas) >= 2:
            sgpa_delta = round(sem_sgpas[-1][1] - sem_sgpas[-2][1], 2)

        sample = latest_grp.iloc[0]

        # If neither marks nor attendance exist yet, do not fabricate a risk verdict
        if graded_rows.empty and ia_rows.empty and att_pct is None:
            rows.append(
                {
                    "student_id": int(student_id),
                    "student_uid": sample["student_uid"],
                    "roll_number": sample["roll_number"] or "—",
                    "student_name": sample["student_name"],
                    "division_code": sample["division_code"] or "Unassigned",
                    "latest_sem": latest_sem,
                    "latest_sgpa": None,
                    "sgpa_delta": None,
                    "attendance_pct": None,
                    "total_kts": 0,
                    "latest_kts": 0,
                    "risk_level": "Awaiting Data",
                    "reasons": "No marks or attendance records uploaded yet",
                    "suggestions": "Upload real IA/ESE marks and monthly attendance to compute risk.",
                }
            )
            continue

        reasons: list[str] = []
        suggestions: list[str] = []
        severity_rank = 0  # 0=On Track, 1=Watchlist, 2=Critical

        if att_pct is not None:
            if att_pct < att_crit:
                severity_rank = max(severity_rank, 2)
                reasons.append(f"Critical Attendance ({att_pct:.1f}% < {att_crit:.0f}%)")
                suggestions.append("Immediate parent-mentor meeting & weekly attendance tracking.")
            elif att_pct < att_watch:
                severity_rank = max(severity_rank, 1)
                reasons.append(f"Low Attendance ({att_pct:.1f}% < {att_watch:.0f}%)")
                suggestions.append("Counsel student to reach >=75% threshold before term end.")

        if total_kts >= kt_crit:
            severity_rank = max(severity_rank, 2)
            reasons.append(f"Multiple KTs ({total_kts} failed subjects)")
            suggestions.append("Assign peer tutoring & structured backlog remediation plan.")
        elif total_kts >= kt_watch:
            severity_rank = max(severity_rank, 1)
            reasons.append(f"Active KT ({total_kts} failed subject)")
            suggestions.append("Schedule extra doubt-clearing sessions for KT subject.")

        if low_ia_subjects:
            severity_rank = max(severity_rank, 1 if len(low_ia_subjects) == 1 else 2)
            reasons.append(f"Low IA (<{ia_low_pct:.0f}%): {', '.join(low_ia_subjects[:3])}")
            suggestions.append("Review IA answer scripts and assign practice problem sets.")

        if sgpa_delta is not None and sgpa_delta <= -sgpa_drop_thr:
            severity_rank = max(severity_rank, 1)
            reasons.append(
                f"Declining SGPA (dropped {abs(sgpa_delta):.2f} from Sem {sem_sgpas[-2][0]} to Sem {sem_sgpas[-1][0]})"
            )
            suggestions.append("Conduct 1-on-1 academic check-in to address recent drop.")

        risk_level = {0: "On Track", 1: "Watchlist", 2: "Critical"}[severity_rank]
        rows.append(
            {
                "student_id": int(student_id),
                "student_uid": sample["student_uid"],
                "roll_number": sample["roll_number"] or "—",
                "student_name": sample["student_name"],
                "division_code": sample["division_code"] or "Unassigned",
                "latest_sem": latest_sem,
                "latest_sgpa": sem_sgpas[-1][1] if sem_sgpas else None,
                "sgpa_delta": sgpa_delta,
                "attendance_pct": att_pct,
                "total_kts": total_kts,
                "latest_kts": latest_kts,
                "risk_level": risk_level,
                "reasons": " | ".join(reasons) if reasons else "All indicators healthy",
                "suggestions": " ".join(dict.fromkeys(suggestions))
                if suggestions
                else "Maintain current study consistency.",
            }
        )

    out_df = pd.DataFrame(rows)
    order_map = {"Critical": 0, "Watchlist": 1, "On Track": 2, "Awaiting Data": 3}
    out_df["_sort"] = out_df["risk_level"].map(order_map)
    out_df = out_df.sort_values(["_sort", "student_uid"]).drop(columns=["_sort"])
    return out_df.reset_index(drop=True)
