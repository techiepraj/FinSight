from datetime import date

import pytest

from models import User


@pytest.fixture()
def admin_client(app, make_user, login):
    make_user("admin@example.com", name="Admin", role="admin")
    c = app.test_client()
    login(c, "admin@example.com")
    return c


def tx(category_id, **over):
    data = {"type": "expense", "title": "Secret purchase", "amount": "450", "category_id": category_id,
            "payment_method": "UPI", "date": date.today().isoformat()}
    data.update(over)
    return data


# ---------- who may enter ----------
def test_normal_user_cannot_open_admin(client_a):
    assert client_a.get("/admin").status_code == 403
    r = client_a.get("/api/admin/users")
    assert r.status_code == 403 and "error" in r.get_json()
    assert client_a.get("/api/admin/stats").status_code == 403
    assert client_a.post("/api/admin/categories", json={"name": "X", "type": "expense"}).status_code == 403


def test_anonymous_is_sent_to_login(client):
    r = client.get("/admin")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.get("/api/admin/users").status_code == 401


def test_admin_can_open_the_panel(admin_client):
    assert admin_client.get("/admin").status_code == 200
    assert b"Admin panel" in admin_client.get("/admin").data


# ---------- privacy ----------
def test_admin_sees_totals_but_no_financial_records(admin_client, client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food")))
    stats = admin_client.get("/api/admin/stats").get_json()
    assert stats["transactions"] == 1
    assert stats["total"] == 2          # the admin and Alice

    users = admin_client.get("/api/admin/users")
    assert b"Secret purchase" not in users.data
    assert b"amount" not in users.data
    assert b"password" not in users.data.lower()


# ---------- managing users ----------
def test_admin_lists_and_searches_users(admin_client, client_a):
    assert len(admin_client.get("/api/admin/users").get_json()["items"]) == 2
    found = admin_client.get("/api/admin/users?search=alice").get_json()["items"]
    assert [u["email"] for u in found] == ["a@example.com"]


def test_deactivated_user_loses_access_immediately(admin_client, client_a, client, login):
    uid = User.query.filter_by(email="a@example.com").one().id
    assert client_a.get("/dashboard").status_code == 200

    r = admin_client.post(f"/api/admin/users/{uid}/status", json={"active": False})
    assert r.status_code == 200

    # the existing session stops working...
    after = client_a.get("/dashboard")
    assert after.status_code == 302 and "/login" in after.headers["Location"]
    # ...and a new login is refused
    refused = login(client, "a@example.com")
    assert refused.status_code == 200 and b"deactivated" in refused.data

    # reactivating restores access
    admin_client.post(f"/api/admin/users/{uid}/status", json={"active": True})
    assert login(client, "a@example.com").status_code == 302


def test_admin_cannot_deactivate_themselves(admin_client):
    me = User.query.filter_by(email="admin@example.com").one().id
    r = admin_client.post(f"/api/admin/users/{me}/status", json={"active": False})
    assert r.status_code == 400


def test_status_needs_a_real_boolean(admin_client, client_a):
    uid = User.query.filter_by(email="a@example.com").one().id
    assert admin_client.post(f"/api/admin/users/{uid}/status", json={"active": "no"}).status_code == 400
    assert admin_client.post("/api/admin/users/9999/status", json={"active": False}).status_code == 404


# ---------- default categories ----------
def test_admin_adds_renames_and_deletes_a_category(admin_client):
    r = admin_client.post("/api/admin/categories", json={"name": "Pets", "type": "expense"})
    assert r.status_code == 201
    cid = r.get_json()["id"]

    assert admin_client.post("/api/admin/categories", json={"name": "pets", "type": "expense"}).status_code == 400
    assert admin_client.put(f"/api/admin/categories/{cid}", json={"name": "Pet care"}).status_code == 200
    names = [c["name"] for c in admin_client.get("/api/admin/categories").get_json()["items"]]
    assert "Pet care" in names and "Pets" not in names
    assert admin_client.delete(f"/api/admin/categories/{cid}").status_code == 200


def test_category_validation(admin_client):
    assert admin_client.post("/api/admin/categories", json={"name": "", "type": "expense"}).status_code == 400
    assert admin_client.post("/api/admin/categories", json={"name": "Okay", "type": "other"}).status_code == 400
    assert admin_client.post("/api/admin/categories", json={"name": "x" * 51, "type": "expense"}).status_code == 400


def test_cannot_delete_a_category_that_is_in_use(admin_client, client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food")))
    r = admin_client.delete(f"/api/admin/categories/{cat('Food')}")
    assert r.status_code == 409