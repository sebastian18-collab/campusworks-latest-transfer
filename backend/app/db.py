import os
from datetime import date, datetime, timezone
from pathlib import Path
from sqlalchemy import (
    create_engine,
    event,
    ForeignKey,
    String,
    JSON,
    Text,
    CheckConstraint,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    sessionmaker,
    relationship,
)

DATA = Path(os.getenv("DATA_DIR", "./data"))
DATA.mkdir(parents=True, exist_ok=True)
URL = os.getenv("DATABASE_URL", "sqlite:///" + str(DATA / "campus.db"))
engine = create_engine(
    URL,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {},
)
if URL.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


Session = sessionmaker(engine, expire_on_commit=False)


def db():
    with Session() as session:
        yield session


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class User(Record, Base):
    __tablename__ = "users"
    name: Mapped[str]
    email: Mapped[str] = mapped_column(String(254), unique=True)
    hashed_password: Mapped[str]
    role: Mapped[str] = mapped_column(index=True)
    setup_required: Mapped[bool] = mapped_column(default=False, server_default="0")
    setup_expires_at: Mapped[datetime | None]
    credential_version: Mapped[int] = mapped_column(default=0, server_default="0")
    schedule_version: Mapped[int] = mapped_column(default=0, server_default="0")
    department: Mapped[str] = mapped_column(default="")
    is_active: Mapped[bool] = mapped_column(default=True)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Complaint(Record, Base):
    __tablename__ = "complaints"
    complaint_reference: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(index=True)
    predicted_category: Mapped[str]
    priority: Mapped[str] = mapped_column(index=True)
    predicted_priority: Mapped[str]
    ai_summary: Mapped[str]
    recommended_department: Mapped[str]
    classification_source: Mapped[str]
    building: Mapped[str]
    floor: Mapped[str]
    room_number: Mapped[str]
    preferred_date: Mapped[date | None]
    preferred_window: Mapped[str] = mapped_column(default="", server_default="")
    access_availability: Mapped[str] = mapped_column(default="", server_default="")
    access_instructions: Mapped[str] = mapped_column(default="", server_default="")
    review_location: Mapped[bool] = mapped_column(default=False, server_default="0")
    location: Mapped[str] = mapped_column(default="")
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_staff_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    status: Mapped[str] = mapped_column(index=True, default="Submitted")
    image_path: Mapped[str | None]
    resolution_notes: Mapped[str | None]
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)
    resolved_at: Mapped[datetime | None]
    feedback: Mapped["Feedback|None"] = relationship()
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class History(Record, Base):
    __tablename__ = "complaint_history"
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    previous_status: Mapped[str | None]
    new_status: Mapped[str]
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str | None]
    actor_role: Mapped[str | None]
    remarks: Mapped[str]


class Feedback(Record, Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5"),)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), unique=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int]
    comment: Mapped[str]


class Notification(Record, Base):
    __tablename__ = "notifications"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str]
    message: Mapped[str]
    is_read: Mapped[bool] = mapped_column(default=False)


class Document(Record, Base):
    __tablename__ = "knowledge_documents"
    document_name: Mapped[str]
    file_path: Mapped[str]
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    indexing_status: Mapped[str]
    access: Mapped[str] = mapped_column(default="Public", server_default="Public")
    approved: Mapped[bool] = mapped_column(default=True, server_default="1")
    index_key: Mapped[str]


class Chat(Record, Base):
    __tablename__ = "chat_history"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    question: Mapped[str]
    answer: Mapped[str]
    sources: Mapped[list] = mapped_column(JSON)


class Correction(Record, Base):
    __tablename__ = "corrections"
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    field: Mapped[str]
    original: Mapped[str]
    proposed: Mapped[str]
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(default="Pending")


class Appointment(Record, Base):
    __tablename__ = "appointments"
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    message: Mapped[str]
    status: Mapped[str]


class Evidence(Record, Base):
    __tablename__ = "completion_evidence"
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    history_id: Mapped[int] = mapped_column(ForeignKey("complaint_history.id"))
    file_path: Mapped[str]
