"""Tests for inline `data` attachment on POST responses (X-Denba-Data: 1)."""

import importlib
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

CSRF = {"X-Denba-Req": "1"}
CSRF_DATA = {"X-Denba-Req": "1", "X-Denba-Data": "1"}
ADMIN_USER = "tester"
ADMIN_PW = "synthetic-pw-1234"


@pytest.fixture()
def app_ctx(tmp_path, monkeypatch):
    db_path = tmp_path / "denba_test.db"
    backup_dir = tmp_path / "backups"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("BACKUP_DIR", str(backup_dir))
    monkeypatch.setenv("APP_USER", ADMIN_USER)
    monkeypatch.setenv("APP_PASSWORD", ADMIN_PW)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key")

    if "server" in sys.modules:
        srv = importlib.reload(sys.modules["server"])
    else:
        import server as srv

    srv.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    srv.LOGIN_FAILS.clear()
    return srv


@pytest.fixture()
def client(app_ctx):
    return app_ctx.app.test_client()


def login(client, with_data_header=False):
    headers = CSRF_DATA if with_data_header else CSRF
    return client.post(
        "/api/login",
        json={"username": ADMIN_USER, "password": ADMIN_PW},
        headers=headers,
    )


def test_post_trial_with_header_returns_data_with_new_row(client):
    r_login = login(client, with_data_header=False)
    assert r_login.status_code == 200
    assert "data" not in r_login.get_json()

    r = client.post(
        "/api/trial",
        json={
            "customer": "合成客戶A",
            "model": "Health",
            "start_date": "2026-12-01",
            "end_date": "2026-12-10",
            "note": "synthetic",
            "source": "",
        },
        headers=CSRF_DATA,
    )
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert "data" in body
    trials = body["data"]["trials"]
    assert any(t["customer"] == "合成客戶A" for t in trials)


def test_post_trial_without_header_unchanged(client):
    assert login(client).status_code == 200
    r = client.post(
        "/api/trial",
        json={
            "customer": "合成客戶B",
            "model": "Health",
            "start_date": "2026-12-01",
            "end_date": "2026-12-10",
            "source": "",
        },
        headers=CSRF,
    )
    assert r.status_code == 200
    assert r.get_json() == {"ok": True}


def test_login_with_header_returns_data(client):
    r = login(client, with_data_header=True)
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["username"] == ADMIN_USER
    assert "data" in body
    assert body["data"]["me"]["username"] == ADMIN_USER


def test_auth_and_backup_routes_never_carry_data(client):
    assert login(client).status_code == 200

    # Backup now
    r_bk = client.post("/api/backup-now", json={}, headers=CSRF_DATA)
    assert r_bk.status_code == 200
    bk_body = r_bk.get_json()
    assert bk_body["ok"] is True
    assert "data" not in bk_body

    # Restore
    r_res = client.post(
        "/api/restore",
        json={"name": bk_body["name"]},
        headers=CSRF_DATA,
    )
    assert r_res.status_code == 200
    assert "data" not in r_res.get_json()

    # Create user (admin/auth route)
    r_user = client.post(
        "/api/users",
        json={"username": "synthetic_u2", "password": "another-pw-1234"},
        headers=CSRF_DATA,
    )
    assert r_user.status_code == 200
    assert "data" not in r_user.get_json()

    # WebAuthn login/begin and register/begin
    r_wb = client.post("/api/webauthn/login/begin", json={}, headers=CSRF_DATA)
    assert r_wb.status_code == 200
    assert "data" not in r_wb.get_json()

    r_wr = client.post("/api/webauthn/register/begin", json={}, headers=CSRF_DATA)
    assert r_wr.status_code == 200
    assert "data" not in r_wr.get_json()

    # Change own password
    r_pw = client.post(
        "/api/me/password",
        json={"old": ADMIN_PW, "new": "new-synthetic-pw-5678"},
        headers=CSRF_DATA,
    )
    assert r_pw.status_code == 200
    assert "data" not in r_pw.get_json()

    # Logout
    r_out = client.post("/api/logout", json={}, headers=CSRF_DATA)
    assert r_out.status_code == 200
    assert "data" not in r_out.get_json()


def test_error_reply_never_carries_data(client):
    # Wrong password on login with X-Denba-Data: 1
    r_bad_login = client.post(
        "/api/login",
        json={"username": ADMIN_USER, "password": "wrong-password"},
        headers=CSRF_DATA,
    )
    assert r_bad_login.status_code == 401
    assert "data" not in r_bad_login.get_json()

    # Logged-in validation error on /api/trial
    assert login(client).status_code == 200
    r_bad_trial = client.post(
        "/api/trial",
        json={"customer": ""},
        headers=CSRF_DATA,
    )
    assert r_bad_trial.status_code == 400
    assert "data" not in r_bad_trial.get_json()


def test_logged_out_request_never_gets_data(client):
    r_trial = client.post(
        "/api/trial",
        json={
            "customer": "未登入客戶",
            "model": "Health",
            "start_date": "2026-12-01",
            "end_date": "2026-12-10",
            "source": "",
        },
        headers=CSRF_DATA,
    )
    assert r_trial.status_code == 401
    assert "data" not in r_trial.get_json()

    r_wb = client.post("/api/webauthn/login/begin", json={}, headers=CSRF_DATA)
    assert r_wb.status_code == 200
    assert "data" not in r_wb.get_json()

    r_bk = client.post("/api/backup-now", json={}, headers=CSRF_DATA)
    assert r_bk.status_code == 401
    assert "data" not in r_bk.get_json()


def test_data_error_after_commit_keeps_the_saved_reply(app_ctx, client, monkeypatch):
    assert login(client).status_code == 200

    def boom(*args, **kwargs):
        raise RuntimeError("synthetic")

    monkeypatch.setattr(app_ctx, "build_data", boom)
    r = client.post(
        "/api/trial",
        json={"customer": "合成客戶B", "model": "Health", "start_date": "2026-12-01",
              "end_date": "2026-12-10", "note": "", "source": ""},
        headers=CSRF_DATA,
    )
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    assert "data" not in r.get_json()
