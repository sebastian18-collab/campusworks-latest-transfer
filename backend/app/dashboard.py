from collections import Counter, defaultdict
from datetime import date
from statistics import mean
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from .db import Complaint, User, db
from .auth import admin, current
from .complaints import visible, overdue, FINISHED
from .schemas import Category

router = APIRouter(prefix="/api/dashboard")


def stats(rows):
    done = [c for c in rows if c.resolved_at]
    hours = [(c.resolved_at - c.created_at).total_seconds() / 3600 for c in done]
    ratings = [c.feedback.rating for c in rows if c.feedback]
    counts = Counter(c.status for c in rows)
    return dict(
        total=len(rows),
        by_status=dict(counts),
        pending=counts["Submitted"] + counts["Under Review"],
        assigned=counts["Assigned"],
        in_progress=counts["In Progress"],
        resolved=len(done),
        critical=sum(c.priority == "Critical" for c in rows),
        overdue=sum(overdue(c) for c in rows),
        average_hours=round(mean(hours), 1) if hours else None,
        resolution_rate=round(len(done) * 100 / len(rows)) if rows else 0,
        average_rating=round(mean(ratings), 1) if ratings else None,
    )


@router.get("/analytics")
def analytics(
    start: date | None = None,
    end: date | None = None,
    category: Category | None = None,
    building: str = "",
    department: str = "",
    u=Depends(admin),
    s=Depends(db),
):
    stmt = select(Complaint)
    if start and end and start > end:
        raise HTTPException(422, "Start date must precede end date.")
    if start:
        stmt = stmt.where(func.date(Complaint.created_at) >= start)
    if end:
        stmt = stmt.where(func.date(Complaint.created_at) <= end)
    for field, value in (
        (Complaint.category, category),
        (Complaint.building, building),
        (Complaint.recommended_department, department),
    ):
        if value:
            stmt = stmt.where(field == value)
    rows = s.scalars(stmt).all()
    monthly = Counter(c.created_at.strftime("%Y-%m") for c in rows)
    hours = defaultdict(list)
    for c in rows:
        if c.resolved_at:
            hours[c.resolved_at.strftime("%Y-%m")].append(
                (c.resolved_at - c.created_at).total_seconds() / 3600
            )
    groups = {
        key: dict(Counter(getattr(c, key) for c in rows))
        for key in ["category", "status", "priority", "building"]
    }
    staff = []
    for person in s.scalars(select(User).where(User.role == "staff")):
        mine = [c for c in rows if c.assigned_staff_id == person.id]
        staff.append(
            dict(
                name=person.name,
                open=sum(c.status not in FINISHED for c in mine),
                completed=sum(bool(c.resolved_at) for c in mine),
            )
        )
    return (
        stats(rows)
        | groups
        | dict(
            monthly=dict(sorted(monthly.items())),
            resolution_hours={k: round(mean(v), 1) for k, v in sorted(hours.items())},
            staff=staff,
        )
    )


@router.get("/{role}")
def dashboard(role: str, u=Depends(current), s=Depends(db)):
    if role != u.role:
        raise HTTPException(403, "Access denied.")
    return stats(s.scalars(visible(u)).all())
