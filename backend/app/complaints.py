from datetime import timedelta
from . import images
from uuid import uuid4
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    UploadFile,
    Form,
    BackgroundTasks,
)

from sqlalchemy import select, func, or_, and_, update, case
from .auth import admin, roles, current, ai_limit
from .db import Complaint, Notification, History, Feedback, User, db, now
from .schemas import (
    ComplaintView,
    ComplaintPage,
    NotificationView,
    HistoryView,
    Ticket,
    Rating,
    Override,
    Classify,
    Status,
    Priority,
    Category,
)
from .ai import classify

router = APIRouter(prefix="/api")
student = roles("student")
FINISHED = ("Resolved", "Closed")
SLA = {"Critical": 1, "High": 2, "Medium": 5, "Low": 10}


def overdue(c):
    return (
        c.status not in FINISHED
        and c.created_at + timedelta(days=SLA[c.priority]) < now()
    )


def visible(u):
    q = select(Complaint)
    if u.role == "student":
        return q.where(Complaint.student_id == u.id)
    if u.role == "staff":
        return q.where(Complaint.assigned_staff_id == u.id)
    return q


def get(s, u, id, lock=False):
    query = visible(u).where(Complaint.id == id)
    ticket = s.scalar(query.with_for_update() if lock else query)
    if not ticket:
        raise HTTPException(404, "Complaint not found.")
    return ticket


def view(c):
    data = {
        col.name: getattr(c, col.name)
        for col in Complaint.__table__.columns
        if col.name != "image_path"
    }
    data.update(
        has_image=bool(c.image_path),
        overdue=overdue(c),
        feedback_rating=c.feedback.rating if c.feedback else None,
    )
    return data


def audit(s, c, u, previous, note):
    s.add(
        History(
            complaint_id=c.id,
            changed_by=u.id,
            actor_name=u.name,
            actor_role=u.role,
            previous_status=previous,
            new_status=c.status,
            remarks=note,
        )
    )


def notify(s, bg, uid, title, c):
    body = f"{c.complaint_reference} · {c.title}"
    s.add(Notification(user_id=uid, title=title, message=body))


def urgent(s, bg, c):
    if c.priority in ("High", "Critical"):
        for uid in s.scalars(
            select(User.id).where(User.role == "admin", User.is_active.is_(True))
        ):
            notify(s, bg, uid, f"{c.priority} priority complaint", c)


def create(s, u, data, bg, image=None):
    p = classify(data.description)
    c = Complaint(
        **data.model_dump(),
        complaint_reference="CM-" + uuid4().hex[:10].upper(),
        student_id=u.id,
        status="Submitted",
        image_path=image,
        category=p["category"],
        priority=p["priority"],
        predicted_category=p["category"],
        predicted_priority=p["priority"],
        recommended_department=p["department"],
        ai_summary=p["summary"],
        classification_source=p["source"],
    )
    s.add(c)
    s.flush()
    audit(s, c, u, None, "Complaint submitted")
    notify(s, bg, u.id, "Complaint submitted", c)
    for uid in s.scalars(
        select(User.id).where(User.role == "admin", User.is_active.is_(True))
    ):
        notify(s, bg, uid, f"New {c.priority.lower()} priority complaint", c)
    s.commit()
    return view(c)


@router.post("/ai/classify", dependencies=[ai_limit])
def preview(data: Classify, u=Depends(current)):
    return classify(data.description)


@router.post(
    "/complaints",
    status_code=201,
    dependencies=[ai_limit],
    response_model=ComplaintView,
)
def submit(data: Ticket, bg: BackgroundTasks, u=Depends(student), s=Depends(db)):
    return create(s, u, data, bg)


@router.post(
    "/complaints/with-image",
    status_code=201,
    dependencies=[ai_limit],
    response_model=ComplaintView,
)
def submit_image(
    bg: BackgroundTasks,
    payload: str = Form(...),
    file: UploadFile = None,
    u=Depends(student),
    s=Depends(db),
):
    try:
        data = Ticket.model_validate_json(payload)
    except ValueError:
        raise HTTPException(422, "Check the complaint fields.")
    reference = images.save_upload(file)
    try:
        return create(s, u, data, bg, reference)
    except Exception:
        images.remove(reference)
        raise


@router.get("/complaints", response_model=ComplaintPage)
def listing(
    q: str = "",
    completed: bool = False,
    overdue_only: bool = False,
    status: Status | None = None,
    priority: Priority | None = None,
    category: Category | None = None,
    sort: str = Query("newest", pattern="^(newest|oldest|priority)$"),
    page: int = Query(1, ge=1),
    size: int = Query(15, ge=1, le=100),
    u=Depends(current),
    s=Depends(db),
):
    stmt = visible(u)
    if overdue_only:
        stmt = stmt.where(
            Complaint.status.not_in(FINISHED),
            or_(
                *[
                    and_(
                        Complaint.priority == priority_name,
                        Complaint.created_at < now() - timedelta(days=days),
                    )
                    for priority_name, days in SLA.items()
                ]
            ),
        )
    if completed:
        stmt = stmt.where(Complaint.status.in_(FINISHED))
    for field, value in (
        (Complaint.status, status),
        (Complaint.priority, priority),
        (Complaint.category, category),
    ):
        if value:
            stmt = stmt.where(field == value)
    if q:
        stmt = stmt.where(
            or_(
                *[
                    field.icontains(q, autoescape=True)
                    for field in (
                        Complaint.title,
                        Complaint.complaint_reference,
                        Complaint.building,
                    )
                ]
            )
        )
    total = s.scalar(select(func.count()).select_from(stmt.subquery()))

    order = {
        "newest": Complaint.id.desc(),
        "oldest": Complaint.id.asc(),
        "priority": case(SLA, value=Complaint.priority),
    }[sort]
    rows = s.scalars(
        stmt.order_by(order, Complaint.id.desc()).offset((page - 1) * size).limit(size)
    )
    return {"items": [view(c) for c in rows], "total": total, "page": page}


@router.get("/complaints/{id}", response_model=ComplaintView)
def detail(id: int, u=Depends(current), s=Depends(db)):
    return view(get(s, u, id))


@router.get("/complaints/{id}/image")
def image(id: int, u=Depends(current), s=Depends(db)):
    return images.response(get(s, u, id).image_path)


@router.put("/complaints/{id}", response_model=ComplaintView)
def edit(id: int, data: Ticket, u=Depends(roles("student", "admin")), s=Depends(db)):
    get(s, u, id)
    raise HTTPException(
        403, "Submitted details require an approved student correction."
    )


@router.patch("/complaints/{id}/priority", response_model=ComplaintView)
def override(
    id: int, data: Override, bg: BackgroundTasks, u=Depends(admin), s=Depends(db)
):
    c = get(s, u, id, True)
    old = f"{c.category} / {c.priority}"
    c.category, c.priority = data.category, data.priority
    audit(s, c, u, c.status, f"Review: {old} → {c.category} / {c.priority}")
    urgent(s, bg, c)
    s.commit()
    return view(c)


@router.get("/complaints/{id}/history", response_model=list[HistoryView])
def timeline(id: int, u=Depends(current), s=Depends(db)):
    get(s, u, id)
    rows = s.execute(
        select(History, User)
        .join(User, History.changed_by == User.id)
        .where(History.complaint_id == id)
        .order_by(History.id)
    )
    return [
        dict(
            id=h.id,
            complaint_id=id,
            previous_status=h.previous_status,
            new_status=h.new_status,
            remarks=h.remarks,
            changed_by=h.changed_by,
            actor_name=h.actor_name or actor.name,
            actor_role=h.actor_role or actor.role,
            created_at=h.created_at,
        )
        for h, actor in rows
    ]


@router.post("/complaints/{id}/feedback", status_code=201)
def rate(id: int, data: Rating, u=Depends(student), s=Depends(db)):
    c = get(s, u, id, True)
    if c.status not in FINISHED or c.feedback:
        raise HTTPException(
            409, "Feedback requires a resolved complaint and can be submitted once."
        )
    s.add(Feedback(complaint_id=id, student_id=u.id, **data.model_dump()))
    audit(s, c, u, c.status, f"Student feedback: {data.rating}/5")
    s.commit()
    return {"rating": data.rating}


@router.get("/notifications", response_model=list[NotificationView])
def notifications(u=Depends(current), s=Depends(db)):
    return s.scalars(
        select(Notification)
        .where(Notification.user_id == u.id)
        .order_by(Notification.id.desc())
    ).all()


@router.patch("/notifications/read-all")
def read_all(u=Depends(current), s=Depends(db)):
    s.execute(
        update(Notification).where(Notification.user_id == u.id).values(is_read=True)
    )
    s.commit()
    return {"read": True}


@router.patch("/notifications/{id}/read")
def read(id: int, u=Depends(current), s=Depends(db)):
    n = s.scalar(
        select(Notification).where(Notification.id == id, Notification.user_id == u.id)
    )
    if not n:
        raise HTTPException(404, "Notification not found.")
    n.is_read = True
    s.commit()
    return {"read": True}
