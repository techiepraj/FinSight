from datetime import date, timedelta

import pytest

from services.subscription_service import monthly_cost, advance, add_months


def sub(**over):
    data = {"name": "Netflix", "amount": "649", "billing_cycle": "monthly",
            "next_payment_date": (date.today() + timedelta(days=5)).isoformat()}
    data.update(over)
    return data


def test_cost_normalisation():
    assert monthly_cost(649, "monthly") == 649
    assert monthly_cost(1200, "yearly") == 100
    assert monthly_cost(300, "quarterly") == 100
    assert round(monthly_cost(100, "weekly"), 2) == 433.33


def test_date_arithmetic():
    assert advance(date(2026, 1, 31), "monthly") == date(2026, 2, 28)      # clamped to month end
    assert advance(date(2026, 1, 15), "quarterly") == date(2026, 4, 15)
    assert advance(date(2026, 3, 1), "weekly") == date(2026, 3, 8)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_spec_example_totals_898_a_month(client_a):
    client_a.post("/api/subscriptions", json=sub(name="Netflix", amount="649"))
    client_a.post("/api/subscriptions", json=sub(name="Spotify", amount="119"))
    client_a.post("/api/subscriptions", json=sub(name="Cloud storage", amount="130"))
    data = client_a.get("/api/subscriptions").get_json()
    assert data["monthly_total"] == 898.0
    assert data["yearly_total"] == 10776.0
    assert data["active_count"] == 3


def test_paused_subscriptions_are_not_counted(client_a):
    client_a.post("/api/subscriptions", json=sub(name="A", amount="100"))
    client_a.post("/api/subscriptions", json=sub(name="B", amount="500", status="paused"))
    assert client_a.get("/api/subscriptions").get_json()["monthly_total"] == 100.0


@pytest.mark.parametrize("field,value", [
    ("name", ""), ("amount", "0"), ("amount", "abc"), ("billing_cycle", "daily"),
    ("next_payment_date", "not-a-date"), ("status", "frozen"),
])
def test_validation(client_a, field, value):
    r = client_a.post("/api/subscriptions", json=sub(**{field: value}))
    assert r.status_code == 400
    assert field in r.get_json()["errors"]


def test_mark_paid_moves_the_date_forward(client_a):
    due = date.today() + timedelta(days=2)
    sid = client_a.post("/api/subscriptions", json=sub(next_payment_date=due.isoformat())).get_json()["id"]
    r = client_a.post(f"/api/subscriptions/{sid}/paid")
    assert r.status_code == 200
    assert r.get_json()["next_payment_date"] == advance(due, "monthly").isoformat()


def test_overdue_is_flagged_and_catches_up(client_a):
    old = (date.today() - timedelta(days=40)).isoformat()
    created = client_a.post("/api/subscriptions", json=sub(next_payment_date=old)).get_json()
    assert created["overdue"] is True
    r = client_a.post(f"/api/subscriptions/{created['id']}/paid").get_json()
    assert r["days_until"] >= 0


def test_update_and_delete(client_a):
    sid = client_a.post("/api/subscriptions", json=sub()).get_json()["id"]
    assert client_a.put(f"/api/subscriptions/{sid}", json=sub(name="Netflix 4K", amount="799")).get_json()["amount"] == 799.0
    assert client_a.delete(f"/api/subscriptions/{sid}").status_code == 200
    assert client_a.get("/api/subscriptions").get_json()["items"] == []


def test_users_are_isolated(client_a, client_b):
    sid = client_a.post("/api/subscriptions", json=sub()).get_json()["id"]
    assert client_b.get("/api/subscriptions").get_json()["items"] == []
    assert client_b.put(f"/api/subscriptions/{sid}", json=sub()).status_code == 404
    assert client_b.delete(f"/api/subscriptions/{sid}").status_code == 404
    assert client_b.post(f"/api/subscriptions/{sid}/paid").status_code == 404


def test_requires_login(client):
    assert client.get("/api/subscriptions").status_code == 401


def test_dashboard_shows_upcoming_and_a_renewal_alert(client_a):
    soon = (date.today() + timedelta(days=1)).isoformat()
    client_a.post("/api/subscriptions", json=sub(next_payment_date=soon))
    data = client_a.get("/api/dashboard").get_json()
    assert len(data["upcoming"]) == 1
    assert any("Netflix renews in 1 day" in a["title"] for a in data["attention"])