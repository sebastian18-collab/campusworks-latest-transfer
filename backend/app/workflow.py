"""Role-scoped maintenance operations. Each decision and its audit trail commit together."""

from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import Field, ValidationError
from sqlalchemy import select, update, func
from . import images
from .auth import admin, current, roles
from .complaints import get, view, audit, student, FINISHED
from .db import (
    Appointment,
    Complaint,
    Correction,
    Evidence,
    History,
    Notification,
    User,
    db,
    now,
)
from .schemas import Assign, Input, Step, Ticket

router = APIRouter(prefix="/api")
staff = roles("staff")
ACTIVE_SLOTS = ("Proposed", "Confirmed")
CORRECTABLE = (
    "Submitted",
    "Under Review",
    "Assigned",
    "Appointment Proposed",
    "Scheduled",
    "In Progress",
    "Reopened",
)


class Note(Input):
    reason: str = Field(min_length=1, max_length=2000)


class Change(Note):
    field: Literal[
        "title",
        "description",
        "building",
        "floor",
        "room_number",
        "location",
        "preferred_date",
        "preferred_window",
        "access_availability",
        "access_instructions",
    ]
    value: str = Field(max_length=5000)


class Decision(Input):
    accept: bool
    reason: str = Field(default="", max_length=2000)


class Apply(Input):
    value: str = Field(max_length=5000)


class Slot(Input):
    starts_at: datetime
    ends_at: datetime
    message: str = Field(default="", max_length=1000)


def require(condition, message):
    if not condition:
        raise HTTPException(409, message)


def team(s, c):
    return {
        c.student_id,
        c.assigned_staff_id,
        *s.scalars(
            select(User.id).where(User.role == "admin", User.is_active.is_(True))
        ),
    }


def event(s, c, u, note, status=None, extra_recipients=()):
    previous = c.status
    if status:
        c.status = status
    c.updated_at = now()
    audit(s, c, u, previous, note)
    recipients = team(s, c).union(extra_recipients) - {None, u.id}
    for uid in recipients:
        s.add(
            Notification(
                user_id=uid, title=f"{c.complaint_reference} · {c.status}", message=note
            )
        )


def finish(s, c):
    s.commit()
    return view(c)


def clear_slots(s, c, state):
    s.execute(
        update(Appointment)
        .where(Appointment.complaint_id == c.id, Appointment.status.in_(ACTIVE_SLOTS))
        .values(status=state)
    )


def working(c):
    require(
        not c.review_location,
        "Acknowledge the corrected location or access details first.",
    )


def scalar_value(v):
    return "" if v is None else str(v)


def children(s, model, c):
    return s.scalars(
        select(model).where(model.complaint_id == c.id).order_by(model.id)
    ).all()


def slot_view(a):
    return dict(
        id=a.id,
        complaint_id=a.complaint_id,
        staff_id=a.staff_id,
        status=a.status,
        starts_at=a.starts_at,
        ends_at=a.ends_at,
        message=a.message,
    )


@router.get("/complaints/{id}/workflow")
def details(id: int, u=Depends(current), s=Depends(db)):
    c = get(s, u, id)
    changes = children(s, Correction, c)
    original = {k: scalar_value(getattr(c, k)) for k in Ticket.model_fields}
    for row in reversed(changes):
        if row.status == "Applied":
            original[row.field] = row.original
    return dict(
        original=original,
        assigned_staff=s.get(User, c.assigned_staff_id).name
        if c.assigned_staff_id
        else None,
        corrections=[
            dict(
                id=r.id,
                field=r.field,
                original=r.original,
                proposed=r.proposed,
                reason=r.reason,
                status=r.status,
            )
            for r in changes
        ],
        appointments=[slot_view(a) for a in children(s, Appointment, c)],
        evidence=[
            dict(id=e.id, history_id=e.history_id, created_at=e.created_at)
            for e in children(s, Evidence, c)
        ],
    )


@router.post("/complaints/{id}/corrections", status_code=201)
def request_change(id: int, data: Change, u=Depends(student), s=Depends(db)):
    c = get(s, u, id, True)
    require(c.status in CORRECTABLE, "Corrections require an open maintenance task.")
    original = scalar_value(getattr(c, data.field))
    try:
        values = {k: getattr(c, k) for k in Ticket.model_fields}
        values[data.field] = data.value or (
            None if data.field == "preferred_date" else ""
        )
        validated = Ticket.model_validate(values)
    except ValidationError:
        raise HTTPException(422, "Invalid value for the selected field.")
    proposed = scalar_value(getattr(validated, data.field))
    require(proposed != original, "Supply a changed value.")
    require(
        not s.scalar(
            select(Correction.id).where(
                Correction.complaint_id == id,
                Correction.field == data.field,
                Correction.status.in_(("Pending", "Approved")),
            )
        ),
        "This field already has an open request.",
    )
    s.add(
        Correction(
            complaint_id=id,
            field=data.field,
            original=original,
            proposed=proposed,
            reason=data.reason,
            status="Pending",
        )
    )
    event(
        s,
        c,
        u,
        f"Requested correction to {data.field}: {original} → {proposed}. Reason: {data.reason}",
    )
    return finish(s, c)


def correction(s, c, rid, state):
    row = s.scalar(
        select(Correction)
        .where(Correction.id == rid, Correction.complaint_id == c.id)
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Correction not found.")
    require(row.status == state, "This correction has already been acted on.")
    return row


@router.post("/complaints/{id}/corrections/{rid}/decision")
def decide_change(id: int, rid: int, data: Decision, u=Depends(admin), s=Depends(db)):
    c = get(s, u, id, True)
    row = correction(s, c, rid, "Pending")
    require(data.accept or data.reason, "A rejection reason is required.")
    require(
        not data.accept or c.status in CORRECTABLE,
        "Work is no longer open for corrections.",
    )
    row.status = "Approved" if data.accept else "Rejected"
    event(
        s,
        c,
        u,
        f"{row.status} correction to {row.field}: {row.original} → {row.proposed}. {data.reason}",
    )
    return finish(s, c)


@router.post("/complaints/{id}/corrections/{rid}/apply")
def apply_change(id: int, rid: int, data: Apply, u=Depends(student), s=Depends(db)):
    c = get(s, u, id, True)
    require(c.status in CORRECTABLE, "Work is no longer open for corrections.")
    row = correction(s, c, rid, "Approved")
    require(
        data.value == row.proposed
        and scalar_value(getattr(c, row.field)) == row.original,
        "Only the approved value can be applied.",
    )
    values = {k: getattr(c, k) for k in Ticket.model_fields}
    values[row.field] = (
        None if row.field == "preferred_date" and not data.value else data.value
    )
    updated = Ticket.model_validate(values)
    setattr(c, row.field, getattr(updated, row.field))
    row.status = "Applied"
    if c.assigned_staff_id and row.field not in ("description", "title"):
        c.review_location = True
    note = f"Student applied {row.field}: {row.original} → {row.proposed}. Reason: {row.reason}."
    event(
        s,
        c,
        u,
        note + (" Work paused for staff acknowledgement." if c.review_location else ""),
    )
    if c.review_location:
        s.add(
            Notification(
                user_id=u.id,
                title="Correction applied · work paused",
                message=note + " Awaiting staff acknowledgement.",
            )
        )
    return finish(s, c)


@router.post("/complaints/{id}/acknowledge")
def acknowledge(id: int, u=Depends(staff), s=Depends(db)):
    c = get(s, u, id, True)
    require(c.review_location, "No correction requires acknowledgement.")
    c.review_location = False
    event(
        s, c, u, "Staff acknowledged corrected details and reviewed the work location."
    )
    return finish(s, c)


@router.get("/schedule")
def schedule(u=Depends(roles("admin", "staff")), s=Depends(db)):
    people = (
        select(User)
        .where(User.role == "staff", User.is_active.is_(True))
        .order_by(User.name)
    )
    if u.role == "staff":
        people = people.where(User.id == u.id)
    result = []
    for person in s.scalars(people):
        workload = s.scalar(
            select(func.count(Complaint.id)).where(
                Complaint.assigned_staff_id == person.id,
                Complaint.status.not_in(FINISHED),
            )
        )
        slots = s.scalars(
            select(Appointment)
            .where(
                Appointment.staff_id == person.id, Appointment.status.in_(ACTIVE_SLOTS)
            )
            .order_by(Appointment.starts_at)
        )
        result.append(
            dict(
                id=person.id,
                name=person.name,
                department=person.department,
                workload=workload,
                appointments=[slot_view(a) for a in slots],
            )
        )
    return result


@router.patch("/complaints/{id}/assign")
def assign(id: int, data: Assign, u=Depends(admin), s=Depends(db)):
    c = get(s, u, id, True)
    require(
        c.status
        in (
            "Under Review",
            "Assigned",
            "Appointment Proposed",
            "Scheduled",
            "In Progress",
            "Reopened",
        ),
        "Review or reopen this complaint before assignment.",
    )
    require(
        data.staff_id != c.assigned_staff_id
        or c.status in ("Reopened", "Under Review"),
        "Already assigned to this staff member.",
    )
    person = s.get(User, data.staff_id)
    if not person or not person.is_active or person.role != "staff":
        raise HTTPException(422, "Select an active staff member.")
    previous = c.assigned_staff_id
    clear_slots(s, c, "Cancelled by assignment")
    c.assigned_staff_id = person.id
    event(
        s,
        c,
        u,
        f"Assigned to {person.name} ({person.department}).",
        "Assigned",
        [previous],
    )
    return finish(s, c)


def check_slot(s, c, start, end):
    require(
        start > now() and end > start,
        "Choose a future interval with an end after its start.",
    )
    # Serialize schedule decisions even when two complaints share the same staff member.
    s.execute(
        update(User)
        .where(User.id == c.assigned_staff_id)
        .values(schedule_version=User.schedule_version + 1)
    )
    collision = s.scalar(
        select(Appointment.id).where(
            Appointment.staff_id == c.assigned_staff_id,
            Appointment.complaint_id != c.id,
            Appointment.status.in_(ACTIVE_SLOTS),
            Appointment.starts_at < end,
            Appointment.ends_at > start,
        )
    )
    require(
        not collision, "This overlaps a recorded proposal or confirmed appointment."
    )


def utc(value):
    if value.tzinfo is None:
        raise HTTPException(422, "Include a timezone in appointment times.")
    return value.astimezone(timezone.utc).replace(tzinfo=None)


@router.post("/complaints/{id}/appointments")
def propose(id: int, data: Slot, u=Depends(staff), s=Depends(db)):
    c = get(s, u, id, True)
    working(c)
    require(
        c.status in ("Assigned", "Appointment Proposed", "Scheduled", "In Progress"),
        "Assignment is required before scheduling.",
    )
    if c.status in ("Scheduled", "In Progress"):
        require(data.message, "Explain the rescheduling request.")
    start, end = utc(data.starts_at), utc(data.ends_at)
    check_slot(s, c, start, end)
    clear_slots(s, c, "Superseded")
    s.add(
        Appointment(
            complaint_id=id,
            staff_id=u.id,
            starts_at=start,
            ends_at=end,
            message=data.message,
            status="Proposed",
        )
    )
    event(
        s,
        c,
        u,
        f"Proposed appointment {start} – {end} UTC. {data.message}",
        "Appointment Proposed",
    )
    return finish(s, c)


@router.post("/complaints/{id}/appointments/{aid}/decision")
def respond(id: int, aid: int, data: Decision, u=Depends(student), s=Depends(db)):
    c = get(s, u, id, True)
    working(c)
    a = s.scalar(
        select(Appointment).where(Appointment.id == aid, Appointment.complaint_id == id)
    )
    require(
        a and a.status == "Proposed" and c.status == "Appointment Proposed",
        "This proposal is no longer current.",
    )
    if data.accept:
        check_slot(s, c, a.starts_at, a.ends_at)
    a.status = "Confirmed" if data.accept else "Declined"
    event(
        s,
        c,
        u,
        f"{a.status} appointment {a.starts_at} – {a.ends_at} UTC. {data.reason}",
        "Scheduled" if data.accept else "Assigned",
    )
    return finish(s, c)


@router.patch("/complaints/{id}/status")
def transition(id: int, data: Step, u=Depends(current), s=Depends(db)):
    c = get(s, u, id, True)
    allowed = {
        "Under Review": ("admin", ("Submitted", "Reopened")),
        "In Progress": ("staff", ("Scheduled",)),
        "Awaiting Admin Closure": (
            "student",
            ("Awaiting Student Confirmation", "Resolved"),
        ),
        "Closed": ("admin", ("Awaiting Admin Closure",)),
    }
    if data.status == "Reopened":
        allowed["Reopened"] = (
            ("admin", ("Awaiting Admin Closure",))
            if u.role == "admin"
            else ("student", ("Awaiting Student Confirmation", "Resolved"))
        )
    rule = allowed.get(data.status)
    if not rule or u.role != rule[0]:
        raise HTTPException(
            403, "This decision requires the appropriate role and workflow action."
        )
    require(c.status in rule[1], "Invalid transition from the current status.")
    if data.status == "In Progress":
        working(c)
    if data.status in ("Closed", "Reopened"):
        require(data.remarks, "Record the reason or closure notes.")
    if data.status == "Closed":
        c.resolved_at = now()
    if data.status == "Reopened":
        c.resolved_at = None
    labels = {
        "Under Review": "Administrator review",
        "In Progress": "Staff started work",
        "Awaiting Admin Closure": "Student confirmed resolved",
        "Reopened": "Repair returned for further work",
        "Closed": "Administrator approved final closure",
    }
    event(s, c, u, f"{labels[data.status]}. {data.remarks}", data.status)
    return finish(s, c)


@router.post("/complaints/{id}/progress")
def progress(id: int, data: Note, u=Depends(staff), s=Depends(db)):
    c = get(s, u, id, True)
    require(
        c.status in ("Assigned", "Scheduled", "Appointment Proposed", "In Progress"),
        "No active maintenance work.",
    )
    event(s, c, u, "Progress update: " + data.reason)
    return finish(s, c)


@router.post("/complaints/{id}/completion")
def completed(
    id: int,
    notes: str = Form(min_length=1, max_length=2000),
    files: list[UploadFile] | None = None,
    u=Depends(staff),
    s=Depends(db),
):
    c = get(s, u, id, True)
    working(c)
    require(c.status == "In Progress", "Start the task before submitting completion.")
    if not notes.strip() or len(files or []) > 4:
        raise HTTPException(422, "Add resolution notes and up to four photos.")
    refs = []
    try:
        for file in files or []:
            refs.append(images.save_upload(file))
        c.resolution_notes = notes.strip()
        clear_slots(s, c, "Work submitted")
        event(
            s,
            c,
            u,
            f"Submitted work with {len(refs)} completion photos. {c.resolution_notes}",
            "Awaiting Student Confirmation",
        )
        s.flush()
        hid = s.scalar(select(func.max(History.id)).where(History.complaint_id == id))
        s.add_all(Evidence(complaint_id=id, history_id=hid, file_path=r) for r in refs)
        s.commit()
    except Exception:
        s.rollback()
        for ref in refs:
            images.remove(ref)
        raise
    return view(c)


@router.get("/complaints/{id}/evidence/{eid}")
def evidence(id: int, eid: int, u=Depends(current), s=Depends(db)):
    get(s, u, id)
    e = s.scalar(
        select(Evidence).where(Evidence.id == eid, Evidence.complaint_id == id)
    )
    if not e:
        raise HTTPException(404, "Evidence not found.")
    return images.response(e.file_path)


@router.get("/staff/tasks")
def staff_tasks(u=Depends(staff), s=Depends(db)):
    tickets = s.scalars(
        select(Complaint)
        .where(Complaint.assigned_staff_id == u.id)
        .order_by(Complaint.updated_at.desc())
    ).all()
    slots = s.scalars(
        select(Appointment).where(
            Appointment.staff_id == u.id, Appointment.status.in_(ACTIVE_SLOTS)
        )
    )
    calendar = {a.complaint_id: slot_view(a) for a in slots}
    return [view(c) | {"appointment": calendar.get(c.id)} for c in tickets]
