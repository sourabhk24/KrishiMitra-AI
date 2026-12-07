from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient

from app.auth import hash_password, verify_password
from conftest import ADMIN_PASSWORD, ADMIN_USER, TEST_JWT_SECRET, login, user_headers

FARMER = {"mobile_number": "9876543210", "farmer_name": "A", "consent": True}


# ------------------------------------------------------------------ passwords

def test_password_hashing():
    h = hash_password("correct horse")
    assert h.startswith("scrypt$") and "correct horse" not in h
    assert verify_password("correct horse", h)
    assert not verify_password("wrong", h)
    assert hash_password("same") != hash_password("same")          # random salt
    assert not verify_password("x", "garbage")


# ------------------------------------------------------------------ open vs protected

def test_open_endpoints_need_no_login(anon):
    for path in ("/health", "/tester", "/docs", "/openapi.json"):
        assert anon.get(path).status_code == 200, path


def test_everything_else_needs_login(anon):
    for method, path in (("get", "/farmers"), ("post", "/farmers"), ("get", "/farms/KMP00001/risk"),
                         ("get", "/alerts"), ("post", "/alerts/run"), ("get", "/reference/districts"),
                         ("get", "/auth/me"), ("get", "/auth/users")):
        r = getattr(anon, method)(path)
        assert r.status_code == 401, (method, path, r.status_code)
        assert r.headers["www-authenticate"] == "Bearer"


# ------------------------------------------------------------------ login

def test_login_and_me(anon):
    r = anon.post("/auth/token", data={"username": "ADMIN ", "password": ADMIN_PASSWORD})  # case/space-insensitive
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["user"]["role"] == "admin" and body["expires_in"] > 0
    me = anon.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}).json()
    assert me["username"] == ADMIN_USER and me["last_login_at"] and "password_hash" not in me


def test_bad_logins(anon):
    assert anon.post("/auth/token", data={"username": ADMIN_USER, "password": "nope"}).status_code == 401
    assert anon.post("/auth/token", data={"username": "ghost", "password": "whatever1"}).status_code == 401
    for token in ("not-a-jwt", jwt.encode({"uid": 1, "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                                           "some-other-secret-key-that-is-long-enough", algorithm="HS256")):
        assert anon.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_expired_token(anon):
    expired = jwt.encode({"uid": 1, "sub": ADMIN_USER, "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         TEST_JWT_SECRET, algorithm="HS256")
    r = anon.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and "expired" in r.json()["detail"]


# ------------------------------------------------------------------ roles

def test_viewer_reads_only(client):
    viewer = user_headers(client, "viewer")
    c = TestClient(client.app)
    assert c.get("/farmers", headers=viewer).status_code == 200
    assert c.get("/reference/crops", headers=viewer).status_code == 200
    r = c.post("/farmers", json=FARMER, headers=viewer)
    assert r.status_code == 403 and "read-only" in r.json()["detail"]


def test_staff_writes_but_no_admin_actions(client):
    staff = user_headers(client, "staff")
    c = TestClient(client.app)
    assert c.post("/farmers", json=FARMER, headers=staff).status_code == 201
    assert c.get("/auth/users", headers=staff).status_code == 403
    assert c.post("/auth/users", json={"username": "x-user", "password": "password-1"}, headers=staff).status_code == 403
    assert c.post("/alerts/run", headers=staff).status_code == 403
    assert c.get("/alerts", headers=staff).status_code == 200


# ------------------------------------------------------------------ user admin

def test_admin_manages_users(client):
    r = client.post("/auth/users", json={"username": "Asha.K", "password": "password-1", "role": "staff",
                                         "full_name": "Asha K"})
    assert r.status_code == 201 and r.json()["username"] == "asha.k"            # normalised to lowercase
    assert client.post("/auth/users", json={"username": "asha.k", "password": "password-2"}).status_code == 409
    assert client.post("/auth/users", json={"username": "ab", "password": "password-1"}).status_code == 422
    assert client.post("/auth/users", json={"username": "shorty", "password": "short"}).status_code == 422
    assert client.post("/auth/users", json={"username": "bad-role", "password": "password-1",
                                            "role": "root"}).status_code == 422
    assert {u["username"] for u in client.get("/auth/users").json()} == {"admin", "asha.k"}


def test_deactivation_takes_effect_immediately(client):
    headers = user_headers(client, "staff", "temp.user")
    c = TestClient(client.app)
    assert c.get("/auth/me", headers=headers).status_code == 200
    assert client.patch("/auth/users/temp.user", json={"is_active": False}).json()["is_active"] is False
    assert c.get("/auth/me", headers=headers).status_code == 401                 # existing token rejected
    assert c.post("/auth/token", data={"username": "temp.user", "password": "password-123"}).status_code == 401


def test_role_change_takes_effect_immediately(client):
    headers = user_headers(client, "staff", "promo.user")
    c = TestClient(client.app)
    assert c.get("/auth/users", headers=headers).status_code == 403
    client.patch("/auth/users/promo.user", json={"role": "admin"})
    assert c.get("/auth/users", headers=headers).status_code == 200


def test_admin_cannot_lock_themselves_out(client):
    assert client.patch(f"/auth/users/{ADMIN_USER}", json={"is_active": False}).status_code == 400
    assert client.patch(f"/auth/users/{ADMIN_USER}", json={"role": "viewer"}).status_code == 400
    assert client.patch(f"/auth/users/{ADMIN_USER}", json={"full_name": "Boss"}).status_code == 200


def test_change_own_password(client):
    headers = user_headers(client, "viewer", "pw.user", "old-password")
    c = TestClient(client.app)
    assert c.post("/auth/me/password", json={"current_password": "wrong-one", "new_password": "new-password"},
                  headers=headers).status_code == 400
    assert c.post("/auth/me/password", json={"current_password": "old-password", "new_password": "new-password"},
                  headers=headers).status_code == 204
    assert c.post("/auth/token", data={"username": "pw.user", "password": "old-password"}).status_code == 401
    login(c, "pw.user", "new-password")


def test_admin_resets_password(client):
    user_headers(client, "viewer", "forgot.user", "old-password")
    assert client.patch("/auth/users/forgot.user", json={"password": "reset-password"}).status_code == 200
    login(TestClient(client.app), "forgot.user", "reset-password")


def test_staff_lockout_after_too_many_wrong_passwords(anon, client):
    from app.auth import MAX_FAILED
    for _ in range(MAX_FAILED):
        r = anon.post("/auth/token", data={"username": ADMIN_USER, "password": "wrong-password"})
    assert "too many" in r.json()["detail"]
    r = anon.post("/auth/token", data={"username": ADMIN_USER, "password": ADMIN_PASSWORD})   # right one, still locked
    assert r.status_code == 401 and "too many" in r.json()["detail"]
    # an admin (still holding a token) setting a new password unlocks it
    assert client.patch(f"/auth/users/{ADMIN_USER}", json={"password": "a-new-password"}).status_code == 200
    assert anon.post("/auth/token", data={"username": ADMIN_USER, "password": "a-new-password"}).status_code == 200


def test_database_url_from_hosts_gets_the_driver():
    from app.config import Settings
    neon = "postgresql://u:p@ep-x.aws.neon.tech/neondb?sslmode=require"
    assert Settings(database_url=neon).database_url == "postgresql+psycopg://u:p@ep-x.aws.neon.tech/neondb?sslmode=require"
    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url=neon).psycopg_url == neon
