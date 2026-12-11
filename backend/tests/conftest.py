import os
import tempfile
from pathlib import Path

_test_dir = tempfile.TemporaryDirectory()
os.environ.update(
    DATA_DIR=_test_dir.name,
    DATABASE_URL=os.getenv(
        "TEST_DATABASE_URL", "sqlite:///" + str(Path(_test_dir.name) / "tests.db")
    ),
    AI_PROVIDER="local",
    EMBEDDING_PROVIDER="local",
    APP_ENV="development",
)
import pytest
from fastapi.testclient import TestClient
from alembic import command
from alembic.config import Config
from app.main import app
from app.db import Session, User
from app.auth import hasher


@pytest.fixture(scope="session")
def client():
    command.upgrade(Config("alembic.ini"), "head")
    return TestClient(app)


@pytest.fixture(scope="session")
def actors(client):
    password = "FictionalPassword!2026"
    with Session() as s:
        for login_id in ["admin", "staff", "staff2"]:
            role = "staff" if login_id.startswith("staff") else "admin"
            s.add(
                User(
                    role=role,
                    email=login_id + "@campus.example",
                    name=role,
                    hashed_password=hasher.hash(password),
                )
            )
        s.commit()
    people = {}
    for role in ["student", "another", "admin", "staff", "staff2"]:
        student = role in {"student", "another"}
        portal = "student" if student else ("admin" if role == "admin" else "staff")
        login = {
            "email": role + ("@example.org" if student else "@campus.example"),
            "password": password,
        }
        if role in ["student", "another"]:
            assert (
                client.post(
                    "/api/auth/register", json=login | {"name": role}
                ).status_code
                == 201
            )
        r = client.post("/api/auth/login", json=login | {"portal": portal})
        assert r.status_code == 200
        people[role] = (
            {"Authorization": "Bearer " + r.json()["access_token"]},
            r.json()["user"]["id"],
        )
    return people
