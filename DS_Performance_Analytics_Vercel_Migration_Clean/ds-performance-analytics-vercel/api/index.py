"""FastAPI backend for the Vercel deployment of DS Performance Analytics."""
from __future__ import annotations
import os
from typing import Any, Generator
from datetime import datetime, timezone

from fastapi import FastAPI, Depends, HTTPException, Response, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session, joinedload

from config.settings import get_settings
from database.connection import get_session_factory, health_check, init_db
from models import (User, Student, Faculty, Division, Semester, AcademicYear, Subject,
                    Enrollment, Mark, Attendance, AuditLog)
from repositories.user_repo import get_user_context
from services.auth_service import authenticate_user
from services.marks_attendance_service import update_enrollment_mark, upsert_monthly_attendance
from analytics import get_department_summary_kpis, get_filter_options, get_performance_records_df, compute_student_sgpa_table, evaluate_student_risks

settings = get_settings()
serializer = URLSafeTimedSerializer(settings.app_secret_key, salt="ds-performance-session-v1")
app = FastAPI(title="DS Performance Analytics API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_ORIGIN", "*")], allow_credentials=True, allow_methods=["GET","POST","PUT","DELETE"], allow_headers=["Content-Type"])

@app.middleware("http")
async def vercel_rewrite_path(request: Request, call_next):
    # vercel.json forwards /api/<route> to this single Python function and
    # passes the original route in the `route` query parameter.
    from urllib.parse import parse_qs
    query = parse_qs(request.scope.get("query_string", b"").decode("latin-1"))
    route = query.get("route", [None])[0]
    if route:
        request.scope["path"] = "/" + route.lstrip("/")
        request.scope["raw_path"] = request.scope["path"].encode("utf-8")
        # Remove the internal routing parameter before endpoint processing.
        kept = [(k, v) for k, v in query.items() if k != "route"]
        request.scope["query_string"] = "&".join(f"{k}={v[0]}" for k, v in kept).encode("latin-1")
    return await call_next(request)


def db_session() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def current_user(request: Request, session: Session = Depends(db_session)) -> dict[str, Any]:
    token = request.cookies.get("ds_session")
    if not token:
        raise HTTPException(status_code=401, detail="Please sign in.")
    try:
        payload = serializer.loads(token, max_age=60 * 60 * 8)
    except (BadSignature, SignatureExpired):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    user = get_user_context(session, int(payload.get("uid", 0)))
    if not user:
        raise HTTPException(status_code=401, detail="Account not found.")
    return user


def allow_roles(user: dict[str, Any], *roles: str) -> None:
    if user.get("role") not in roles:
        raise HTTPException(status_code=403, detail="You do not have permission for this action.")


def clean(value: Any) -> Any:
    if hasattr(value, "item"):
        try: value = value.item()
        except Exception: pass
    if value is None: return None
    try:
        if value != value: return None
    except Exception: pass
    if hasattr(value, "isoformat"): return value.isoformat()
    if isinstance(value, (str, int, float, bool)): return value
    return str(value)


class LoginBody(BaseModel):
    identifier: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)

class MarkBody(BaseModel):
    ia1: float | None = None
    ia2: float | None = None
    ese: float | None = None
    tw: float | None = None
    pr_or: float | None = None
    reason: str = "Faculty marks update"

class AttendanceBody(BaseModel):
    year_month: str = Field(pattern=r"^\d{4}-\d{2}$")
    lectures_conducted: int = Field(ge=0)
    lectures_attended: int = Field(ge=0)
    reason: str = "Monthly attendance update"

@app.get("/health")
def health():
    ok, message = health_check()
    return {"ok": ok, "database": message}

@app.post("/auth/login")
def login(body: LoginBody, response: Response, session: Session = Depends(db_session)):
    ok, result = authenticate_user(session, body.identifier, body.password)
    if not ok:
        raise HTTPException(status_code=401, detail=str(result))
    token = serializer.dumps({"uid": result["user_id"], "iat": datetime.now(timezone.utc).isoformat()})
    response.set_cookie("ds_session", token, httponly=True, secure=True, samesite="lax", max_age=60*60*8, path="/")
    return {"user": result}

@app.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie("ds_session", path="/")
    return {"ok": True}

@app.get("/auth/me")
def me(user=Depends(current_user)):
    return {"user": user}

@app.get("/dashboard/summary")
def dashboard_summary(user=Depends(current_user), session: Session = Depends(db_session)):
    allow_roles(user, "Admin", "HOD", "Faculty")
    kpis = get_department_summary_kpis(session)
    perf = get_performance_records_df(session)
    graded = perf[perf["result_status"].isin(["PASS", "FAIL_KT", "ABSENT"])] if not perf.empty else perf
    pass_count = int((graded["result_status"] == "PASS").sum()) if not graded.empty else 0
    total = len(graded)
    sgpa = compute_student_sgpa_table(perf) if not perf.empty else perf
    risks = evaluate_student_risks(session, perf) if not perf.empty else perf
    return {"kpis": kpis, "pass_percentage": round(pass_count/total*100,1) if total else None,
            "graded_records": total, "pass_count": pass_count,
            "average_sgpa": round(float(sgpa["sgpa"].dropna().mean()),2) if not sgpa.empty and sgpa["sgpa"].notna().any() else None,
            "risk_counts": risks["risk_level"].value_counts().to_dict() if not risks.empty else {},
            "recent_risks": risks.head(8).to_dict(orient="records") if not risks.empty else []}

@app.get("/filters")
def filters(user=Depends(current_user), session: Session = Depends(db_session)):
    allow_roles(user, "Admin", "HOD", "Faculty")
    return get_filter_options(session)

@app.get("/students")
def students(q: str = "", division: str = "All", limit: int = 100, offset: int = 0,
             user=Depends(current_user), session: Session = Depends(db_session)):
    limit = max(1, min(limit, 250)); offset=max(0, offset)
    stmt = select(Student).options(joinedload(Student.current_division), joinedload(Student.current_semester)).where(Student.status == "ACTIVE")
    if user["role"] == "Student":
        stmt = stmt.where(Student.id == user.get("student_id"))
    elif user["role"] == "Faculty":
        # Faculty can view department roster; edits are separately protected.
        pass
    elif user["role"] not in ("Admin", "HOD"):
        raise HTTPException(403, "Not authorized")
    if q.strip():
        like=f"%{q.strip()}%"
        stmt=stmt.where(or_(Student.full_name.ilike(like), Student.student_uid.ilike(like), Student.email.ilike(like), Student.roll_number.ilike(like)))
    if division != "All":
        if division == "Unassigned": stmt=stmt.where(Student.current_division_id.is_(None))
        else: stmt=stmt.join(Division).where(Division.division_code==division)
    rows=session.scalars(stmt.order_by(Student.student_uid).offset(offset).limit(limit)).all()
    return {"items":[{"id":s.id,"student_uid":s.student_uid,"roll_number":s.roll_number,"name":s.full_name,"email":s.email,"division":s.current_division.division_code if s.current_division else "Unassigned","semester":s.current_semester.sem_number if s.current_semester else None,"status":s.status} for s in rows], "limit":limit,"offset":offset}

@app.get("/performance")
def performance(semester_id: int|None=None, division: str="All", subject_id: int|None=None,
                user=Depends(current_user), session: Session=Depends(db_session)):
    allow_roles(user,"Admin","HOD","Faculty")
    df=get_performance_records_df(session, semester_id=semester_id, division_code=division, subject_id=subject_id)
    if df.empty: return {"items":[]}
    return {"items":[{k:clean(v) for k,v in row.items()} for row in df.to_dict(orient="records")]}

@app.get("/analytics/risks")
def risks(user=Depends(current_user), session: Session=Depends(db_session)):
    allow_roles(user,"Admin","HOD")
    perf=get_performance_records_df(session)
    df=evaluate_student_risks(session,perf) if not perf.empty else perf
    return {"items": [] if df.empty else [{k:clean(v) for k,v in r.items()} for r in df.to_dict(orient="records")]}

@app.put("/marks/{enrollment_id}")
def save_marks(enrollment_id: int, body: MarkBody, user=Depends(current_user), session: Session=Depends(db_session)):
    allow_roles(user,"Admin","Faculty")
    try:
        mark=update_enrollment_mark(session,enrollment_id=enrollment_id,actor_user_id=user["user_id"],ia1=body.ia1,ia2=body.ia2,ese=body.ese,tw=body.tw,pr_or=body.pr_or,reason=body.reason)
        return {"ok":True,"mark_id":mark.id,"total_marks":clean(mark.total_marks),"percentage":clean(mark.percentage),"grade":mark.grade_letter,"result_status":mark.result_status}
    except ValueError as exc: raise HTTPException(400,str(exc))

@app.put("/attendance/{enrollment_id}")
def save_attendance(enrollment_id: int, body: AttendanceBody, user=Depends(current_user), session: Session=Depends(db_session)):
    allow_roles(user,"Admin","Faculty")
    if body.lectures_attended > body.lectures_conducted: raise HTTPException(400,"Attended lectures cannot exceed conducted lectures.")
    try:
        row=upsert_monthly_attendance(session,enrollment_id=enrollment_id,year_month=body.year_month,lectures_conducted=body.lectures_conducted,lectures_attended=body.lectures_attended,actor_user_id=user["user_id"],reason=body.reason)
        return {"ok":True,"attendance_id":row.id,"attendance_percentage":round(row.lectures_attended/row.lectures_conducted*100,2) if row.lectures_conducted else None}
    except ValueError as exc: raise HTTPException(400,str(exc))

@app.get("/audit")
def audit(limit: int=100, user=Depends(current_user), session: Session=Depends(db_session)):
    allow_roles(user,"Admin","HOD")
    rows=session.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(max(1,min(limit,250)))).all()
    return {"items":[{"id":r.id,"entity_type":r.entity_type,"entity_id":r.entity_id,"action":r.action,"reason":r.reason,"created_at":clean(r.created_at)} for r in rows]}
