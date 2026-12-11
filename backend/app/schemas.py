from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, EmailStr
from typing_extensions import Annotated

Category = Literal[
    "Electrical",
    "Plumbing",
    "Wi-Fi and Network",
    "Laboratory Equipment",
    "Classroom Infrastructure",
    "Cleaning and Sanitation",
    "Furniture",
    "Hostel Maintenance",
    "Other",
]
Priority = Literal["Low", "Medium", "High", "Critical"]
Status = Literal[
    "Submitted",
    "Under Review",
    "Assigned",
    "Appointment Proposed",
    "Scheduled",
    "In Progress",
    "Awaiting Student Confirmation",
    "Awaiting Admin Closure",
    "Reopened",
    "Resolved",
    "Closed",
]
Role = Literal["student", "admin", "staff"]
Label = Annotated[str, Field(min_length=1, max_length=160)]
Description = Annotated[str, Field(min_length=5, max_length=5000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    email: EmailStr
    password: str = Field(max_length=128)


class PortalLogin(Login):
    email: str = Field(max_length=320)
    portal: Role = "student"


class Register(Login):
    password: str = Field(min_length=10, max_length=128)
    name: Label


class NewUser(Input):
    email: EmailStr
    name: Label
    password: str | None = Field(default=None, min_length=10, max_length=128)
    role: Role
    department: str = Field(default="", max_length=120)


class Profile(Input):
    name: Label
    department: str = Field(default="", max_length=120)


class Active(Input):
    is_active: bool


class Ticket(Input):
    title: Label
    description: Description
    building: Label
    floor: Label
    room_number: Label
    preferred_date: date | None = None
    preferred_window: str = Field(default="", max_length=160)
    access_availability: str = Field(default="", max_length=160)
    access_instructions: str = Field(default="", max_length=500)
    location: str = Field(default="", max_length=300)


class Prediction(Input):
    category: Category
    priority: Priority
    summary: Label
    department: Label


class Override(Input):
    category: Category
    priority: Priority


class Assign(Input):
    staff_id: int


class Step(Input):
    status: Status
    remarks: str = Field(default="", max_length=2000)


class Rating(Input):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1200)


class Query(Input):
    question: str = Field(min_length=3, max_length=1000)


class Classify(Input):
    description: Description


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: Role
    department: str
    is_active: bool


class ComplaintView(Ticket):
    id: int
    complaint_reference: str
    category: Category
    predicted_category: Category
    priority: Priority
    predicted_priority: Priority
    classification_source: str
    ai_summary: str
    recommended_department: str
    status: Status
    student_id: int
    assigned_staff_id: int | None
    has_image: bool
    overdue: bool
    resolution_notes: str | None
    review_location: bool
    feedback_rating: int | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    version: int


class ComplaintPage(BaseModel):
    items: list[ComplaintView]
    total: int
    page: int


class ChatSource(BaseModel):
    document_id: int
    identity: str
    draft: bool
    document: str
    page: int


class ChatView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    question: str
    answer: str
    sources: list[ChatSource]
    created_at: datetime


class NotificationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    message: str
    is_read: bool
    created_at: datetime


class HistoryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    complaint_id: int
    previous_status: Status | None
    new_status: Status
    remarks: str
    actor_name: str
    actor_role: str
    changed_by: int
    created_at: datetime
