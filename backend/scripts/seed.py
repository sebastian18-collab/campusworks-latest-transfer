"""Explicit, development-only fictional dataset. Run after migrations."""

import os
import secrets
from getpass import getpass
from datetime import timedelta
from pathlib import Path
from sqlalchemy import select
from app.auth import hasher
from app.db import (
    Appointment,
    Session,
    User,
    Complaint,
    History,
    Feedback,
    Notification,
    now,
    Document,
)
from app.ai import classify

from app.rag import save_document

STEPS = [
    "Submitted",
    "Under Review",
    "Assigned",
    "Appointment Proposed",
    "Scheduled",
    "In Progress",
    "Awaiting Student Confirmation",
    "Awaiting Admin Closure",
    "Closed",
]

ISSUES = [
    (
        "Socket emits sparks",
        "Electrical socket produces sparks when plugged in",
        "Science Building",
    ),
    ("Leaking sink tap", "A tap is leaking under the wash basin", "Library"),
    ("Wi-Fi outage", "The Wi-Fi network has an outage across the floor", "North Hall"),
    (
        "Microscope focus broken",
        "The laboratory microscope cannot focus",
        "Science Building",
    ),
    (
        "Projector loses focus",
        "The classroom projector image is blurry",
        "Lecture Hall",
    ),
    ("Waste bin overflowing", "Please clean the overflowing waste bin", "Library"),
    ("Desk surface scratched", "A desk has a cosmetic scratch", "North Hall"),
    ("Dorm window stuck", "The hostel room window will not open", "West Hostel"),
]


def seed():
    if os.getenv("APP_ENV", "development") != "development":
        raise SystemExit("Seed is available only in development.")
    with Session() as s:
        users = []
        for name, email, role, dept in [
            ("Morgan Ellis", "admin", "admin", "Facilities"),
            ("Avery Chen", "student", "student", ""),
            ("Sam Rivera", "student2", "student", ""),
            ("Robin Patel", "staff", "staff", "Facilities"),
            ("Jordan Lane", "staff2", "staff", "IT Services"),
        ]:
            address = email + "@campus.example"
            user = s.scalar(select(User).where(User.email == address))
            if not user and role == "admin":
                user = s.scalar(
                    select(User).where(User.role == "admin").order_by(User.id).limit(1)
                )
            if not user:
                password = secrets.token_urlsafe(40)
                if role == "admin":
                    password = os.getenv("CAMPUS_SEED_PASSWORD") or getpass(
                        "Choose the development administrator password: "
                    )
                if role in {"student", "staff"}:
                    password = (
                        os.getenv("CAMPUS_SEED_" + email.upper() + "_PASSWORD")
                        or password
                    )
                if len(password) < 10:
                    raise SystemExit(
                        "Development passwords must be at least 10 characters."
                    )
                user = User(
                    name=name,
                    email=address,
                    role=role,
                    department=dept,
                    hashed_password=hasher.hash(password),
                )
                s.add(user)
                s.flush()
            users.append(user)
        for i in range(24):
            ref = f"DEMO-{1001 + i}"
            if s.scalar(
                select(Complaint.id).where(Complaint.complaint_reference == ref)
            ):
                continue
            title, desc, building = ISSUES[i % 8]
            p = classify(desc)
            student, staff = users[1 + i % 2], users[3 + i % 2]
            stage = i % len(STEPS)
            created = now() - timedelta(days=3 * (24 - i))
            visit = (
                now() + timedelta(days=i + 1)
                if stage in (3, 4)
                else created + timedelta(hours=5)
            ).replace(minute=0, second=0, microsecond=0)
            c = Complaint(
                complaint_reference=ref,
                title=title,
                description=desc,
                building=building,
                floor=str(1 + i % 3),
                room_number=str(101 + i),
                preferred_date=visit.date(),
                preferred_window=f"{visit:%H:%M}–{visit + timedelta(hours=1):%H:%M}",
                student_id=student.id,
                assigned_staff_id=staff.id if stage >= 2 else None,
                status=STEPS[stage],
                created_at=created,
                updated_at=created + timedelta(hours=stage),
                category=p["category"],
                priority=p["priority"],
                predicted_category=p["category"],
                predicted_priority=p["priority"],
                ai_summary=p["summary"],
                recommended_department=p["department"],
                classification_source=p["source"],
                resolved_at=created + timedelta(hours=8) if stage == 8 else None,
                resolution_notes="Repair completed and checked on site."
                if stage >= 6
                else None,
            )
            s.add(c)
            s.flush()
            if stage >= 3:
                status = (
                    "Proposed"
                    if stage == 3
                    else "Confirmed"
                    if stage < 6
                    else "Work submitted"
                )
                s.add(
                    Appointment(
                        complaint_id=c.id,
                        staff_id=staff.id,
                        starts_at=visit,
                        ends_at=visit + timedelta(hours=1),
                        message="Fictional development appointment",
                        status=status,
                        created_at=created + timedelta(hours=3),
                    )
                )
            for j in range(stage + 1):
                actor = [
                    student,
                    users[0],
                    users[0],
                    staff,
                    student,
                    staff,
                    staff,
                    student,
                    users[0],
                ][j]
                s.add(
                    History(
                        complaint_id=c.id,
                        previous_status=STEPS[j - 1] if j else None,
                        new_status=STEPS[j],
                        changed_by=actor.id,
                        actor_name=actor.name,
                        actor_role=actor.role,
                        remarks=STEPS[j],
                        created_at=created + timedelta(hours=j),
                    )
                )
            if stage == 8:
                s.add(
                    Feedback(
                        complaint_id=c.id,
                        student_id=student.id,
                        rating=4 + i % 2,
                        comment="Thank you for the repair.",
                    )
                )
            s.add(
                Notification(
                    user_id=student.id, title=c.status, message=f"{ref} · {title}"
                )
            )
            if stage >= 2:
                s.add(
                    Notification(
                        user_id=staff.id,
                        title="Assigned task",
                        message=f"{ref} · {title}",
                    )
                )
        s.commit()
        seed_guides(s, users[0].id)


def seed_guides(s, uploader_id):
    directory = Path(
        os.getenv("SAMPLE_DOCS", Path(__file__).resolve().parents[2] / "knowledge_base")
    )
    for path in sorted(directory.glob("*.txt")):
        if not s.scalar(select(Document.id).where(Document.document_name == path.name)):
            save_document(
                s,
                path.name,
                path.read_bytes(),
                uploader_id,
                {
                    "Sample - Staff checklist.txt": "Staff-only",
                    "Sample - Administrator guide.txt": "Admin-only",
                }.get(path.name, "Public"),
            )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--guides-only",
        action="store_true",
        help="Add missing fictional sample documents to an existing development installation.",
    )
    args = parser.parse_args()
    if args.guides_only:
        if os.getenv("APP_ENV", "development") != "development":
            raise SystemExit("Development only.")
        with Session() as session:
            administrator = session.scalar(
                select(User)
                .where(User.role == "admin", User.is_active.is_(True))
                .order_by(User.id)
            )
            if not administrator:
                raise SystemExit("Create an administrator first.")
            seed_guides(session, administrator.id)
    else:
        seed()
