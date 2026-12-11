import os
import secrets
from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque
from threading import Lock
from time import monotonic
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from .db import db, User, DATA
from pydantic import Field
from .schemas import Input, Register, PortalLogin, Profile, Account, NewUser, Active

router = APIRouter(prefix="/api")
hasher = PasswordHasher()
DUMMY = hasher.hash(secrets.token_urlsafe())
secret = os.getenv("JWT_SECRET", "")
if len(secret) < 32:
    if os.getenv("APP_ENV") == "production":
        raise RuntimeError("Set a JWT_SECRET of at least 32 characters")
    path = DATA / "session.key"
    if not path.exists():
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(48))
    secret = path.read_text()


def limit(count, window):
    hits = defaultdict(deque)
    lock = Lock()

    def check(request: Request):
        key = request.client.host if request.client else "local"
        with lock:
            t = monotonic()
            if len(hits) > 2048:
                for ip in list(hits):
                    if hits[ip][-1] <= t - window:
                        del hits[ip]
            q = hits[key]
            while q and q[0] <= t - window:
                q.popleft()
            if len(q) >= count:
                raise HTTPException(429, "Too many requests. Try again later.")
            q.append(t)

    return check


auth_limit = Depends(limit(40, 60))
ai_limit = Depends(limit(30, 60))


STAFF_EMAILS = {"staff@campus.example", "staff2@campus.example"}


def authorized(s, user):
    if not user or not user.is_active or user.setup_required:
        return False
    if user.role == "staff":
        return user.email in STAFF_EMAILS
    if user.role == "admin":
        first_admin = (
            select(User.id).where(User.role == "admin").order_by(User.id).limit(1)
        )
        return user.id == s.scalar(first_admin)
    return user.role == "student"


def current(
    token: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
    s=Depends(db),
):
    try:
        claims = jwt.decode(
            token.credentials if token else "",
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
        user = s.get(User, int(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        user = None
    if (
        not authorized(s, user)
        or claims.get("purpose", "access") != "access"
        or claims.get("version", 0) != user.credential_version
    ):
        raise HTTPException(401, "Please sign in again.")
    return user


def roles(*allowed):
    def check(u=Depends(current)):
        if u.role not in allowed:
            raise HTTPException(403, "This action requires a different role.")
        return u

    return check


admin = roles("admin")


def account(s, data, role):
    u = User(
        email=str(data.email).lower(),
        name=data.name,
        hashed_password=hasher.hash(data.password),
        role=role,
        department=getattr(data, "department", ""),
    )
    s.add(u)
    s.commit()
    return u


@router.post(
    "/auth/register", response_model=Account, status_code=201, dependencies=[auth_limit]
)
def register(data: Register, s=Depends(db)):
    return account(s, data, "student")


@router.post("/auth/login", dependencies=[auth_limit])
def login(data: PortalLogin, response: Response, s=Depends(db)):
    response.headers["Cache-Control"] = "no-store"
    u = s.scalar(select(User).where(User.email == str(data.email).lower()))
    try:
        hasher.verify(u.hashed_password if u else DUMMY, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid email or password.")
    if not authorized(s, u) or u.role != data.portal:
        raise HTTPException(401, "Invalid email or password.")
    return session_response(u)


def session_response(u):
    token = jwt.encode(
        {
            "sub": str(u.id),
            "version": u.credential_version,
            "exp": datetime.now(timezone.utc)
            + timedelta(minutes=int(os.getenv("JWT_MINUTES", "60"))),
        },
        secret,
        algorithm="HS256",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": Account.model_validate(u),
    }


@router.get("/auth/me", response_model=Account)
def me(u=Depends(current)):
    return u


@router.put("/auth/me", response_model=Account)
def profile(data: Profile, u=Depends(current), s=Depends(db)):
    u.name = data.name
    s.commit()
    return u


@router.get("/users", response_model=list[Account])
def users(u=Depends(admin), s=Depends(db)):
    return s.scalars(select(User).order_by(User.name)).all()


@router.post("/users", response_model=Account, status_code=201)
def create_user(data: NewUser, u=Depends(admin), s=Depends(db)):
    if data.role != "student":
        raise HTTPException(403, "Only student accounts can be created here.")
    if not data.password:
        raise HTTPException(422, "A password is required for this role.")
    return account(s, data, data.role)


def find(s, id):
    user = s.get(User, id)
    if not user:
        raise HTTPException(404, "Account not found.")
    return user


@router.get("/users/{id}", response_model=Account)
def user(id: int, u=Depends(admin), s=Depends(db)):
    return find(s, id)


@router.put("/users/{id}", response_model=Account)
def update_user(id: int, data: Profile, u=Depends(admin), s=Depends(db)):
    user = find(s, id)
    user.name, user.department = data.name, data.department
    s.commit()
    return user


@router.patch("/users/{id}/status", response_model=Account)
def active(id: int, data: Active, u=Depends(admin), s=Depends(db)):
    if id == u.id and not data.is_active:
        raise HTTPException(409, "You cannot deactivate your own account.")
    user = find(s, id)
    if user.is_active != data.is_active:
        user.credential_version += 1
    user.is_active = data.is_active
    s.commit()
    return user


class StaffPassword(Input):
    password: str = Field(min_length=10, max_length=128)


@router.put("/users/{id}/password", status_code=204)
def set_staff_password(id: int, data: StaffPassword, u=Depends(admin), s=Depends(db)):
    person = s.scalar(select(User).where(User.id == id).with_for_update())
    if not person or person.role != "staff" or person.email not in STAFF_EMAILS:
        raise HTTPException(404, "Staff account not found.")
    person.hashed_password = hasher.hash(data.password)
    person.setup_required = False
    person.setup_expires_at = None
    person.credential_version += 1
    s.commit()
