import secrets
import io
from datetime import datetime, timedelta, timezone
import jwt
import pymupdf
from PIL import Image
from app import ai, rag
from app.auth import secret

TICKET = dict(
    title="Sparking outlet",
    description="Socket emits sparks in the lab.",
    building="Science",
    floor="2",
    room_number="204",
)


def test_auth(client, actors):
    assert client.get("/ready").json() == {"status": "ready"}
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get("/api/auth/me", headers=actors["student"][0]).json()["role"]
        == "student"
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "student@example.org", "password": "incorrect"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/register",
            json={
                "name": "x",
                "email": "x@example.org",
                "password": "LongPassword",
                "role": "admin",
            },
        ).status_code
        == 422
    )
    assert client.get("/api/users", headers=actors["student"][0]).status_code == 403
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        secret,
        algorithm="HS256",
    )
    for token in [expired, "broken"]:
        assert (
            client.get(
                "/api/auth/me", headers={"Authorization": "Bearer " + token}
            ).status_code
            == 401
        )


def test_portal_matrix(client, actors):
    for login_id, role in [
        ("admin", "admin"),
        ("student", "student"),
        ("staff", "staff"),
        ("staff2", "staff"),
    ]:
        email = login_id + ("@example.org" if role == "student" else "@campus.example")
        for portal in ["admin", "staff", "student"]:
            response = client.post(
                "/api/auth/login",
                json={
                    "email": email,
                    "password": "FictionalPassword!2026",
                    "portal": portal,
                },
            )
            if role == portal:
                assert response.status_code == 200
                assert response.json()["user"]["id"] == actors[login_id][1]
            else:
                assert response.status_code == 401 and response.json() == {
                    "detail": "Invalid email or password."
                }
        for address in [email, "unknown@example.org"]:
            response = client.post(
                "/api/auth/login",
                json={"email": address, "password": "incorrect", "portal": role},
            )
            assert response.status_code == 401 and response.json() == {
                "detail": "Invalid email or password."
            }
    staff = actors["staff"][0]
    assert client.get("/api/dashboard/admin", headers=staff).status_code == 403
    assert client.get("/api/dashboard/student", headers=staff).status_code == 403
    assert client.post("/api/complaints", headers=staff, json=TICKET).status_code == 403


def test_lifecycle(client, actors):
    st, other, admin, staff = [
        actors[r][0] for r in ("student", "another", "admin", "staff")
    ]

    def submit():
        r = client.post("/api/complaints", headers=st, json=TICKET)
        assert r.status_code == 201, r.text
        assert r.json()["classification_source"] == "Rule-based fallback"
        return "/api/complaints/" + str(r.json()["id"])

    p = submit()
    for h in [other, staff]:
        assert client.get(p + "/workflow", headers=h).status_code == 404
        assert client.get(p + "/history", headers=h).status_code == 404
    for h in [st, admin, staff]:
        assert client.put(p, headers=h, json=TICKET).status_code == 403

    def step(path, h, status, remarks=""):
        return client.patch(
            path + "/status", headers=h, json=dict(status=status, remarks=remarks)
        )

    def assigned(path):
        assert step(path, admin, "Under Review").status_code == 200
        assert (
            client.patch(
                path + "/assign", headers=admin, json={"staff_id": actors["staff"][1]}
            ).status_code
            == 200
        )

    assigned(p)
    assert (
        client.patch(
            p + "/assign", headers=admin, json={"staff_id": actors["staff"][1]}
        ).status_code
        == 409
    )
    assert (
        client.patch(
            p + "/priority",
            headers=admin,
            json={"category": "Electrical", "priority": "High"},
        ).json()["predicted_priority"]
        == "Critical"
    )
    assert (
        client.get("/api/complaints?q=sparking&priority=High", headers=staff).json()[
            "total"
        ]
        == 1
    )

    def request_change(field, value):
        assert (
            client.post(
                p + "/corrections",
                headers=st,
                json=dict(field=field, value=value, reason="Verified with reception"),
            ).status_code
            == 201
        )
        rid = client.get(p + "/workflow", headers=st).json()["corrections"][-1]["id"]
        return p + f"/corrections/{rid}"

    rejected = request_change("floor", "5")
    assert (
        client.post(
            rejected + "/decision", headers=admin, json={"accept": False}
        ).status_code
        == 409
    )
    assert (
        client.post(
            rejected + "/decision",
            headers=admin,
            json={"accept": False, "reason": "Incorrect floor"},
        ).status_code
        == 200
    )
    assert (
        client.post(rejected + "/apply", headers=st, json={"value": "5"}).status_code
        == 409
    )
    change = request_change("building", "GH4")
    assert (
        client.post(
            change + "/decision", headers=admin, json={"accept": True}
        ).status_code
        == 200
    )
    assert client.get(p, headers=st).json()["building"] == TICKET["building"]
    assert (
        client.post(change + "/apply", headers=st, json={"value": "Other"}).status_code
        == 409
    )
    assert (
        client.post(
            change + "/apply", headers=st, json={"field": "floor", "value": "GH4"}
        ).status_code
        == 422
    )
    assert (
        client.post(change + "/apply", headers=other, json={"value": "GH4"}).status_code
        == 404
    )
    assert client.post(change + "/apply", headers=st, json={"value": "GH4"}).json()[
        "review_location"
    ]
    assert (
        client.post(change + "/apply", headers=st, json={"value": "GH4"}).status_code
        == 409
    )
    assert (
        client.get(p + "/workflow", headers=st).json()["original"]["building"]
        == TICKET["building"]
    )
    assert any(
        "GH4" in n["message"]
        for n in client.get("/api/notifications", headers=staff).json()
    )
    start = datetime.now(timezone.utc) + timedelta(days=2)
    slot = dict(
        starts_at=start.isoformat(), ends_at=(start + timedelta(hours=1)).isoformat()
    )

    def propose(path):
        return client.post(path + "/appointments", headers=staff, json=slot)

    def respond(accept):
        aid = client.get(p + "/workflow", headers=st).json()["appointments"][-1]["id"]
        return client.post(
            p + f"/appointments/{aid}/decision", headers=st, json={"accept": accept}
        )

    assert propose(p).status_code == 409
    assert client.post(p + "/acknowledge", headers=staff).status_code == 200
    assert step(p, staff, "In Progress").status_code == 409
    assert propose(p).status_code == 200
    assert respond(False).json()["status"] == "Assigned"
    assert propose(p).status_code == 200
    assert respond(True).json()["status"] == "Scheduled"
    second = submit()
    assigned(second)
    assert propose(second).status_code == 409
    assert step(p, staff, "In Progress").status_code == 200
    assert (
        client.post(
            p + "/progress", headers=staff, json={"reason": "Visit in progress"}
        ).status_code
        == 200
    )
    photo = io.BytesIO()
    Image.new("RGB", (20, 20)).save(photo, "PNG")

    def complete():
        return client.post(
            p + "/completion",
            headers=staff,
            data={"notes": "Replaced and tested"},
            files={"files": ("repair.png", photo.getvalue(), "image/png")},
        )

    assert complete().json()["status"] == "Awaiting Student Confirmation"
    evidence = client.get(p + "/workflow", headers=st).json()["evidence"][0]["id"]
    assert client.get(p + f"/evidence/{evidence}", headers=other).status_code == 404
    assert (
        client.get(p + f"/evidence/{evidence}", headers=st).headers["content-type"]
        == "image/jpeg"
    )
    assert step(p, admin, "Closed", "Done").status_code == 409
    assert step(p, st, "Reopened").status_code == 409
    assert step(p, st, "Reopened", "Still broken").status_code == 200
    for review in (True, False):
        assigned(p)
        assert propose(p).status_code == 200
        assert respond(True).status_code == 200
        assert step(p, staff, "In Progress").status_code == 200
        assert complete().status_code == 200
        assert step(p, st, "Awaiting Admin Closure").status_code == 200
        assert step(p, staff, "Closed", "Done").status_code == 403
        if review:
            assert step(p, admin, "Reopened", "Needs inspection").status_code == 200
    assert step(p, admin, "Closed", "Verified with student").json()["resolved_at"]
    rating = {"rating": 5}
    assert client.post(p + "/feedback", headers=st, json=rating).status_code == 201
    assert client.post(p + "/feedback", headers=st, json=rating).status_code == 409
    history = client.get(p + "/history", headers=st).json()
    assert any(
        x["actor_role"] == "student" and "Science → GH4" in x["remarks"]
        for x in history
    )
    assert client.patch("/api/notifications/read-all", headers=st).status_code == 200
    assert all(
        n["is_read"] for n in client.get("/api/notifications", headers=st).json()
    )
    assert (
        client.get("/api/dashboard/analytics?building=GH4", headers=admin).json()[
            "average_rating"
        ]
        == 5
    )


def test_photo(client, actors):
    import json

    stream = io.BytesIO()
    Image.new("RGB", (20, 20)).save(stream, "PNG")
    h = actors["student"][0]

    def send(body):
        return client.post(
            "/api/complaints/with-image",
            data={"payload": json.dumps(TICKET)},
            files={"file": ("photo.png", body, "image/png")},
            headers=h,
        )

    assert send(b"invalid").status_code == 422
    c = send(stream.getvalue()).json()
    path = f"/api/complaints/{c['id']}/image"
    assert client.get(path, headers=h).headers["content-type"] == "image/jpeg"
    assert client.get(path, headers=actors["another"][0]).status_code == 404


def test_ai(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "bedrock")
    good = dict(
        category="Plumbing",
        priority="Low",
        summary="Leaking tap",
        department="Plumbing Services",
    )
    monkeypatch.setattr(ai, "generate", lambda *_: good)
    assert ai.classify("test")["source"] == "Amazon Bedrock"
    monkeypatch.setattr(ai, "generate", lambda *_: good | {"priority": "unknown"})
    assert ai.classify("pipe leak")["source"] == "Rule-based fallback"

    def failed(*_):
        raise TimeoutError

    monkeypatch.setattr(ai, "generate", failed)
    assert ai.classify("Socket sparks")["priority"] == "Critical"


def test_rag(client, actors, monkeypatch):
    admin, student = actors["admin"][0], actors["student"][0]
    pdf = pymupdf.open()
    pdf.new_page().insert_text((20, 30), "Library desk directory.")
    pdf.new_page().insert_text(
        (20, 30),
        "Plumbing Services handles leaking pipes. Report a leaking pipe in the campus portal.",
    )
    files = {"file": ("Manual.pdf", pdf.tobytes(), "application/pdf")}
    assert (
        client.post(
            "/api/knowledge/documents", headers=student, files=files
        ).status_code
        == 403
    )
    r = client.post("/api/knowledge/documents", headers=admin, files=files)
    assert r.status_code == 201, r.text

    def ask(q):
        return client.post(
            "/api/chatbot/query", headers=student, json={"question": q}
        ).json()

    result = ask("Who handles leaking pipes?")
    (citation,) = result["sources"]
    assert (citation["document"], citation["page"], citation["document_id"]) == (
        "Manual.pdf",
        2,
        r.json()["id"],
    )
    assert "Plumbing Services" in result["answer"]
    assert ask("Interstellar quasar luminosity")["answer"] == rag.UNKNOWN
    assert client.post("/api/knowledge/reindex", headers=admin).json()["indexed"] == 1
    with monkeypatch.context() as patch:
        patch.setenv("AI_PROVIDER", "bedrock")
        patch.setattr(
            ai,
            "generate",
            lambda *_: {"quotes": [{"index": 0, "text": "invented policy"}]},
        )
        assert ask("Who handles leaking pipes?")["answer"] == rag.UNKNOWN
    assert (
        client.delete(
            "/api/knowledge/documents/" + str(r.json()["id"]), headers=admin
        ).status_code
        == 200
    )
    assert ask("Who handles leaking pipes?")["sources"] == []
    assert len(client.get("/api/chatbot/history", headers=student).json()) == 4
    assert client.get("/api/chatbot/history", headers=actors["another"][0]).json() == []


def test_chunks_and_embeddings(tmp_path, monkeypatch):
    monkeypatch.setenv("CHUNK_SIZE", "80")
    monkeypatch.setenv("CHUNK_OVERLAP", "20")
    p = tmp_path / "Manual.txt"
    p.write_text("Segmented guidance for routine campus maintenance. " * 30)
    rows = rag.chunks(p)
    assert len(rows) > 1 and all(len(c["text"]) <= 80 for c in rows)
    assert rag.embed(["pipe leak", "wi-fi"]).shape == (2, 512)


def test_user_management(client, actors):
    admin = actors["admin"][0]
    for role in ["staff", "admin"]:
        assert (
            client.post(
                "/api/users",
                headers=admin,
                json={
                    "name": "Extra",
                    "email": "extra@example.org",
                    "role": role,
                    "password": secrets.token_urlsafe(24),
                },
            ).status_code
            == 403
        )
    path = "/api/users/" + str(actors["staff2"][1])
    assert client.get(path, headers=admin).json()["email"] == "staff2@campus.example"
    new_pass = secrets.token_urlsafe(24)
    assert (
        client.put(
            path + "/password", headers=actors["staff"][0], json={"password": new_pass}
        ).status_code
        == 403
    )
    assert (
        client.put(
            path + "/password", headers=admin, json={"password": new_pass}
        ).status_code
        == 204
    )
    credentials = {
        "email": "staff2@campus.example",
        "portal": "staff",
        "password": new_pass,
    }
    token = client.post("/api/auth/login", json=credentials).json()["access_token"]
    assert client.get("/api/auth/me", headers=actors["staff2"][0]).status_code == 401
    assert (
        client.patch(
            path + "/status", headers=admin, json={"is_active": False}
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": "Bearer " + token}
        ).status_code
        == 401
    )
    assert client.post("/api/auth/login", json=credentials).json() == {
        "detail": "Invalid email or password."
    }
    assert (
        client.patch(
            path + "/status", headers=admin, json={"is_active": True}
        ).status_code
        == 200
    )


def test_titan_contract(monkeypatch):
    import json
    from unittest.mock import Mock

    client = Mock()
    client.invoke_model.return_value = {
        "body": io.BytesIO(json.dumps({"embedding": [0.5] * 512}).encode())
    }
    monkeypatch.setenv("EMBEDDING_PROVIDER", "titan")
    monkeypatch.setattr(ai, "client", lambda: client)
    matrix = rag.embed(["network guidance"])
    assert matrix.shape == (1, 512)
    assert abs(float((matrix * matrix).sum()) - 1) < 0.0001
    assert (
        json.loads(client.invoke_model.call_args.kwargs["body"])["inputText"]
        == "network guidance"
    )


def test_s3_storage_contract(tmp_path, monkeypatch):
    from app import images
    from unittest.mock import Mock

    path = tmp_path / "photo.jpg"
    path.write_bytes(b"encoded photo")
    storage = Mock()
    monkeypatch.setenv("S3_IMAGE_BUCKET", "private-campus")
    monkeypatch.setattr(images.boto3, "client", lambda _: storage)
    reference = images.store(path)
    assert reference == "s3://private-campus/complaints/photo.jpg"
    storage.upload_file.assert_called_once()
    assert not path.exists()
    images.remove(reference)
    storage.delete_object.assert_called_once_with(
        Bucket="private-campus", Key="complaints/photo.jpg"
    )


def test_role_scoped_documents(client, actors):
    admin, staff, student = [actors[r][0] for r in ("admin", "staff", "student")]

    def ask(h, term):
        return client.post(
            "/api/chatbot/query", headers=h, json={"question": term}
        ).json()

    for access, term in [
        ("Staff-only", "cobalt hygrometer"),
        ("Admin-only", "marigold escalation"),
    ]:
        body = {
            "file": (
                "guide.txt",
                (term + " procedure requires the checklist.").encode(),
                "text/plain",
            )
        }
        d = client.post(
            "/api/knowledge/documents",
            headers=admin,
            data={"access": access},
            files=body,
        ).json()
        assert not ask(student, term)["sources"]
        assert bool(ask(staff, term)["sources"]) == (access == "Staff-only")
        assert ask(admin, term)["sources"][0]["page"] == 1
        update = dict(
            document_name="Revised guide", access="Admin-only", approved=False
        )
        assert (
            client.patch(
                "/api/knowledge/documents/" + str(d["id"]), headers=admin, json=update
            ).status_code
            == 200
        )
        assert ask(admin, term)["sources"][0]["draft"]
        content = "/api/knowledge/documents/" + str(d["id"]) + "/content"
        assert term in client.get(content, headers=admin).text
        assert client.get(content, headers=staff).status_code == 404
        assert client.get(content, headers=student).status_code == 404
    staff_history = client.get("/api/chatbot/history", headers=staff).json()
    assert all(not row["sources"] for row in staff_history)


def test_guide_replacement_and_safety(client, actors):
    a, st = actors["admin"][0], actors["student"][0]
    upload = client.post(
        "/api/knowledge/documents",
        headers=a,
        files={
            "file": ("visit.txt", b"Visit window coordination is handled by reception.")
        },
    ).json()
    url = "/api/knowledge/documents/" + str(upload["id"])
    replace = {
        "file": (
            "visit.txt",
            b"Updated visit window coordination uses the service desk.",
        )
    }
    assert client.put(url + "/content", headers=st, files=replace).status_code == 403
    assert (
        client.put(url + "/content", headers=a, files=replace).json()["approved"]
        is False
    )
    q = {"question": "Visit window coordination"}
    assert not client.post("/api/chatbot/query", headers=st, json=q).json()["sources"]
    assert (
        client.patch(
            url,
            headers=a,
            json=dict(document_name="Visits", access="Public", approved=True),
        ).status_code
        == 200
    )
    assert (
        "service desk"
        in client.post("/api/chatbot/query", headers=st, json=q).json()["answer"]
    )
    hazard = client.post(
        "/api/chatbot/query",
        headers=st,
        json={"question": "What about exposed wiring?"},
    ).json()
    assert "qualified" in hazard["answer"]
    assert client.delete(url, headers=a).status_code == 200


def test_reassignment_and_recorded_availability(client, actors):
    admin, student, staff = [actors[r][0] for r in ("admin", "student", "staff")]
    c = client.post("/api/complaints", headers=student, json=TICKET).json()
    path = "/api/complaints/" + str(c["id"])
    assert (
        client.patch(
            path + "/status", headers=admin, json={"status": "Under Review"}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            path + "/assign", headers=admin, json={"staff_id": actors["staff"][1]}
        ).status_code
        == 200
    )
    second = {"id": actors["staff2"][1]}
    start = datetime.now(timezone.utc) + timedelta(days=11)
    slot = dict(
        starts_at=start.isoformat(), ends_at=(start + timedelta(hours=1)).isoformat()
    )
    assert (
        client.post(path + "/appointments", headers=staff, json=slot).status_code == 200
    )
    assert (
        client.patch(
            path + "/assign", headers=admin, json={"staff_id": second["id"]}
        ).status_code
        == 200
    )
    assert client.get(path, headers=staff).status_code == 404
    assert client.get(path + "/workflow", headers=staff).status_code == 404
    assert client.get("/api/schedule", headers=student).status_code == 403
    board = client.get("/api/staff/tasks", headers=staff).json()
    assert not any(x["id"] == c["id"] for x in board)
    assert (
        client.get(path + "/workflow", headers=admin).json()["appointments"][-1][
            "status"
        ]
        == "Cancelled by assignment"
    )


def test_staff_count_and_legacy_history(client, actors):
    from app.db import Chat, Session

    admin, staff, student = [actors[r][0] for r in ("admin", "staff", "student")]
    question = {"question": "How many staffs are available in our campus?"}
    for headers in [staff, student]:
        assert (
            client.get("/api/assistant/staff-count", headers=headers).status_code == 403
        )
        assert (
            client.post(
                "/api/chatbot/query", headers=headers, json=question
            ).status_code
            == 403
        )
    assert client.get("/api/assistant/staff-count", headers=admin).json() == {
        "active_accounts": 2
    }
    assert (
        "2 active staff accounts"
        in client.post("/api/chatbot/query", headers=admin, json=question).json()[
            "answer"
        ]
    )
    text = "The legacy storeroom inventory is catalogued by reception."
    doc = client.post(
        "/api/knowledge/documents",
        headers=admin,
        data={"approved": "false", "access": "Admin-only"},
        files={"file": ("legacy.txt", text.encode())},
    ).json()
    with Session.begin() as s:
        for quote in [text, "Unsupported historical quotation."]:
            s.add(
                Chat(
                    user_id=actors["admin"][1],
                    question="Archived storeroom query",
                    answer=quote + " [1]",
                    sources=[{"document": "legacy.txt", "page": 1}],
                )
            )
    rows = client.get("/api/chatbot/history", headers=admin).json()
    assert rows[-2]["sources"][0]["document_id"] == doc["id"]
    assert rows[-2]["answer"] == text + " [1]"
    assert not rows[-1]["sources"] and "Unsupported" not in rows[-1]["answer"]
    url = "/api/knowledge/documents/" + str(doc["id"]) + "/content"
    assert (
        client.get(url, headers=admin, params={"version": "outdated"}).status_code
        == 404
    )
