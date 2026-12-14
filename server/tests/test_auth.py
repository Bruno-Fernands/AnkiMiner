import contextlib
import io
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from ankiminer_server import admin
from ankiminer_server.db import SessionLocal
from ankiminer_server.models import Invite

PASSWORD = "correct horse battery"


def register(client, code, username="Bruno", password=PASSWORD):
    return client.post("/auth/register", json={"invite": code, "username": username, "password": password})


def me(client, access):
    return client.get("/auth/me", headers={"Authorization": f"Bearer {access}"})


def test_register_login_me(client, invite):
    r = register(client, invite())
    assert r.status_code == 201
    assert me(client, r.json()["access_token"]).json()["username"] == "bruno"  # stored lower case
    r = client.post("/auth/login", json={"username": "BRUNO", "password": PASSWORD})
    assert r.status_code == 200
    assert me(client, r.json()["access_token"]).status_code == 200


def test_invites_are_single_use_and_expire(client, invite):
    code = invite()
    assert register(client, code).status_code == 201
    assert register(client, code, username="other").status_code == 400
    assert register(client, "made-up").status_code == 400
    old = invite()
    with SessionLocal() as s:
        s.execute(update(Invite).where(Invite.code == old).values(created_at=datetime.now(UTC) - timedelta(days=8)))
        s.commit()
    assert register(client, old, username="late").status_code == 400


def test_register_validation(client, invite):
    assert register(client, invite(), password="short").status_code == 422
    assert register(client, invite(), username="a b").status_code == 422
    code = invite()
    assert register(client, invite()).status_code == 201
    assert register(client, code, username="bruno").status_code == 409
    assert register(client, code, username="maria").status_code == 201  # the invite survived the 409


def test_wrong_password_and_rate_limit(client, invite):
    register(client, invite())
    for _ in range(10):
        assert client.post("/auth/login", json={"username": "bruno", "password": "wrong-password"}).status_code == 401
    assert client.post("/auth/login", json={"username": "bruno", "password": PASSWORD}).status_code == 429
    assert client.post("/auth/login", json={"username": "nobody", "password": PASSWORD},
                       headers={"cf-connecting-ip": "203.0.113.9"}).status_code == 401  # other IP still allowed


def test_me_requires_a_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert me(client, "garbage").status_code == 401


def test_refresh_rotates_and_detects_reuse(client, invite):
    first = register(client, invite()).json()["refresh_token"]
    r = client.post("/auth/refresh", json={"refresh_token": first})
    assert r.status_code == 200
    second = r.json()["refresh_token"]
    assert second != first
    # the old token is replayed: treated as stolen, so the whole login ends, the new token included
    assert client.post("/auth/refresh", json={"refresh_token": first}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": second}).status_code == 401


def test_logout_ends_the_login_only(client, invite):
    register(client, invite())
    a = client.post("/auth/login", json={"username": "bruno", "password": PASSWORD}).json()["refresh_token"]
    b = client.post("/auth/login", json={"username": "bruno", "password": PASSWORD}).json()["refresh_token"]
    assert client.post("/auth/logout", json={"refresh_token": a}).status_code == 204
    assert client.post("/auth/refresh", json={"refresh_token": a}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": b}).status_code == 200  # other PC stays logged in


def test_admin_reset_password(client, invite):
    refresh = register(client, invite()).json()["refresh_token"]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        admin.main(["reset-password", "Bruno"])
    new = out.getvalue().split(": ")[1].strip()
    assert client.post("/auth/refresh", json={"refresh_token": refresh}).status_code == 401
    assert client.post("/auth/login", json={"username": "bruno", "password": PASSWORD}).status_code == 401
    assert client.post("/auth/login", json={"username": "bruno", "password": new}).status_code == 200
