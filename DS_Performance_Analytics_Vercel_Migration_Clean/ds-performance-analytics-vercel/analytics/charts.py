"""Theme-aware Plotly chart builders for Student, Faculty, and HOD dashboards."""

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _apply_theme(fig: go.Figure, theme: str, title: str) -> go.Figure:
    is_dark = theme == "dark"
    font_color = "#F1F5F9" if is_dark else "#0F172A"
    tick_color = "#CBD5E1" if is_dark else "#334155"
    grid_color = "rgba(148, 163, 184, 0.18)" if is_dark else "rgba(15, 23, 42, 0.08)"
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=font_color), x=0.01, y=0.96),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=font_color, family="Inter, Segoe UI, sans-serif", size=12),
        margin=dict(l=24, r=24, t=54, b=64),
        legend=dict(
            title_text="",
            orientation="h",
            yanchor="top",
            y=-0.18,
            xanchor="left",
            x=0,
            font=dict(color=tick_color, size=11),
        ),
        xaxis=dict(gridcolor=grid_color, showline=False, tickfont=dict(color=tick_color), title_font=dict(color=tick_color)),
        yaxis=dict(gridcolor=grid_color, showline=False, tickfont=dict(color=tick_color), title_font=dict(color=tick_color)),
    )
    return fig


def build_division_comparison_chart(sgpa_df: pd.DataFrame, theme: str) -> go.Figure:
    """Bar chart comparing A1, A2, A3 average SGPA and attendance %."""
    agg = (
        sgpa_df.groupby("division_code", as_index=False)
        .agg(avg_sgpa=("sgpa", "mean"), avg_att=("attendance_pct", "mean"))
        .sort_values("division_code")
    )
    fig = go.Figure()
    if agg["avg_sgpa"].notna().any():
        sgpa_vals = agg["avg_sgpa"].fillna(0).round(2)
        fig.add_trace(
            go.Bar(
                x=agg["division_code"],
                y=sgpa_vals,
                name="Avg SGPA (/10)",
                marker_color="#2563EB",
                text=sgpa_vals,
                textposition="outside",
            )
        )
    if agg["avg_att"].notna().any():
        att_vals = agg["avg_att"].fillna(0).round(1)
        fig.add_trace(
            go.Bar(
                x=agg["division_code"],
                y=(att_vals / 10.0).round(2),
                name="Attendance (/10)",
                marker_color="#10B981",
                text=att_vals.astype(str) + "%",
                textposition="outside",
            )
        )
    fig.update_layout(barmode="group", yaxis_range=[0, 11.4])
    return _apply_theme(fig, theme, "Division SGPA & Attendance (A1 vs A2 vs A3)")


def build_subject_pass_chart(perf_df: pd.DataFrame, theme: str) -> go.Figure:
    """Horizontal bar chart showing pass percentage and average marks per subject."""
    sub_agg = (
        perf_df.assign(is_pass=(perf_df["result_status"] == "PASS").astype(int) * 100.0)
        .groupby(["subject_code", "subject_name"], as_index=False)
        .agg(pass_pct=("is_pass", "mean"), avg_pct=("percentage", "mean"))
        .sort_values("pass_pct", ascending=True)
    )
    fig = go.Figure(
        go.Bar(
            y=sub_agg["subject_code"],
            x=sub_agg["pass_pct"].round(1),
            customdata=sub_agg[["subject_name", "avg_pct"]].round(1),
            hovertemplate="<b>%{y}</b> — %{customdata[0]}<br>Pass: %{x}%<br>Avg: %{customdata[1]}%<extra></extra>",
            orientation="h",
            marker=dict(
                color=sub_agg["pass_pct"],
                colorscale=[[0, "#EF4444"], [0.75, "#F59E0B"], [1, "#10B981"]],
                cmin=40,
                cmax=100,
            ),
            text=sub_agg["pass_pct"].round(1).astype(str) + "%",
            textposition="outside",
        )
    )
    fig.update_layout(xaxis_range=[0, 122])
    return _apply_theme(fig, theme, "Subject-Wise Pass Percentage")


def build_monthly_attendance_chart(att_df: pd.DataFrame, theme: str) -> go.Figure:
    """Line chart showing monthly attendance percentage trends."""
    if "division_code" in att_df.columns and att_df["division_code"].nunique() > 1:
        agg = att_df.groupby(["year_month", "division_code"], as_index=False).agg(
            conducted=("conducted", "sum"), attended=("attended", "sum")
        )
        agg["attendance_pct"] = (agg["attended"] / agg["conducted"] * 100.0).round(2)
        fig = px.line(
            agg,
            x="year_month",
            y="attendance_pct",
            color="division_code",
            markers=True,
            color_discrete_sequence=["#2563EB", "#8B5CF6", "#10B981"],
        )
    else:
        agg = att_df.groupby("year_month", as_index=False).agg(
            conducted=("conducted", "sum"), attended=("attended", "sum")
        )
        agg["attendance_pct"] = (agg["attended"] / agg["conducted"] * 100.0).round(2)
        fig = px.line(agg, x="year_month", y="attendance_pct", markers=True)
        fig.update_traces(line_color="#2563EB")

    fig.add_hline(y=75.0, line_dash="dot", line_color="#EF4444", annotation_text="75% Min")
    fig.update_layout(yaxis_range=[40, 102], xaxis_title="", yaxis_title="Attendance (%)")
    return _apply_theme(fig, theme, "Monthly Attendance Trend (%)")


def build_semester_progress_chart(sgpa_df: pd.DataFrame, theme: str) -> go.Figure:
    """Line chart tracking SGPA across semesters."""
    graded = sgpa_df[sgpa_df["sgpa"].notna()]
    agg = (
        graded.groupby("sem_number", as_index=False)
        .agg(avg_sgpa=("sgpa", "mean"), avg_pct=("avg_percentage", "mean"))
        .sort_values("sem_number")
    )
    agg["sem_label"] = "Sem " + agg["sem_number"].astype(str)
    fig = go.Figure(
        go.Scatter(
            x=agg["sem_label"],
            y=agg["avg_sgpa"].round(2),
            mode="lines+markers+text",
            text=agg["avg_sgpa"].round(2),
            textposition="top center",
            line=dict(color="#2563EB", width=3),
            marker=dict(size=10, color="#1D4ED8"),
        )
    )
    fig.update_layout(yaxis_range=[0, 10.6])
    return _apply_theme(fig, theme, "Semester-Wise SGPA Progression")


def build_marks_distribution_chart(perf_df: pd.DataFrame, theme: str, title: str) -> go.Figure:
    """Histogram of student percentage distribution."""
    graded = perf_df[perf_df["percentage"].notna()]
    fig = px.histogram(
        graded,
        x="percentage",
        nbins=12,
        color="result_status",
        color_discrete_map={"PASS": "#10B981", "FAIL_KT": "#EF4444", "ABSENT": "#64748B", "PENDING": "#94A3B8"},
    )
    fig.update_layout(xaxis_title="Percentage (%)", yaxis_title="Students")
    return _apply_theme(fig, theme, title)


def build_student_subject_bar(student_df: pd.DataFrame, theme: str) -> go.Figure:
    """Bar chart of a student's subject percentages colored by pass/KT status."""
    graded = student_df[student_df["percentage"].notna()].copy()
    fig = px.bar(
        graded,
        x="subject_code",
        y="percentage",
        color="result_status",
        text=graded["percentage"].round(1).astype(str) + "%",
        hover_data=["subject_name", "grade_letter", "attendance_pct"],
        color_discrete_map={"PASS": "#2563EB", "FAIL_KT": "#EF4444", "ABSENT": "#64748B", "PENDING": "#94A3B8"},
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(yaxis_range=[0, 110], xaxis_title="Subject", yaxis_title="Marks (%)")
    return _apply_theme(fig, theme, "Subject-Wise Performance (%)")
