from datetime import date, timedelta

import pytest


def goal(**over):
    data = {"name": "Buy a Laptop", "target_amount": "80000", "current_amount": "35000",
            "deadline": (date.today() + timedelta(days=90)).isoformat()}
    data.update(over)
    return data


def test_create_goal_and_progress(client_a):
    r = client_a.post("/api/goals", json=goal())
    assert r.status_code == 201
    g = r.get_json()
    assert g["target"] == 80000.0
    assert g["current"] == 35000.0
    assert g["remaining"] == 45000.0
    assert g["percent"] == 43.8
    assert g["status"] == "In progress"


def test_status_achieved_and_overdue(client_a):
    achieved = client_a.post("/api/goals", json=goal(current_amount="80000")).get_json()
    overdue = client_a.post("/api/goals", json=goal(deadline="2020-01-01")).get_json()
    assert achieved["status"] == "Achieved"
    assert achieved["remaining"] == 0.0
    assert overdue["status"] == "Overdue"


def test_goal_without_deadline(client_a):
    g = client_a.post("/api/goals", json=goal(deadline="")).get_json()
    assert g["deadline"] is None and g["days_left"] is None
    assert g["status"] == "In progress"


@pytest.mark.parametrize("field,value", [
    ("name", ""), ("target_amount", "0"), ("target_amount", "abc"),
    ("current_amount", "-5"), ("deadline", "not-a-date"),
])
def test_invalid_goal_input(client_a, field, value):
    r = client_a.post("/api/goals", json=goal(**{field: value}))
    assert r.status_code == 400
    assert field in r.get_json()["errors"]


def test_contribute_reaches_target(client_a):
    gid = client_a.post("/api/goals", json=goal()).get_json()["id"]
    r = client_a.post(f"/api/goals/{gid}/contribute", json={"amount": "10000"})
    assert r.get_json()["current"] == 45000.0
    r = client_a.post(f"/api/goals/{gid}/contribute", json={"amount": "35000"})
    assert r.get_json()["status"] == "Achieved"
    assert client_a.post(f"/api/goals/{gid}/contribute", json={"amount": "0"}).status_code == 400


def test_update_and_delete_goal(client_a):
    gid = client_a.post("/api/goals", json=goal()).get_json()["id"]
    r = client_a.put(f"/api/goals/{gid}", json=goal(name="New laptop", target_amount="90000"))
    assert r.get_json()["name"] == "New laptop"
    assert client_a.delete(f"/api/goals/{gid}").status_code == 200
    assert client_a.get("/api/goals").get_json()["items"] == []


def test_users_are_isolated(client_a, client_b):
    gid = client_a.post("/api/goals", json=goal()).get_json()["id"]
    assert client_b.get("/api/goals").get_json()["items"] == []
    assert client_b.put(f"/api/goals/{gid}", json=goal()).status_code == 404
    assert client_b.delete(f"/api/goals/{gid}").status_code == 404
    assert client_b.post(f"/api/goals/{gid}/contribute", json={"amount": "5"}).status_code == 404
    assert len(client_a.get("/api/goals").get_json()["items"]) == 1


def test_goals_api_requires_login(client):
    assert client.get("/api/goals").status_code == 401


def test_dashboard_includes_budgets_goals_and_budget_alerts(client_a, cat):
    client_a.post("/api/goals", json=goal())
    today = date.today()
    client_a.post("/api/budgets", json={"category_id": cat("Food"), "amount": "1000",
                                        "month": today.month, "year": today.year})
    client_a.post("/api/transactions", json={
        "type": "expense", "title": "Feast", "amount": "950", "category_id": cat("Food"),
        "payment_method": "UPI", "date": today.isoformat()})
    data = client_a.get("/api/dashboard").get_json()
    assert len(data["goals"]) == 1
    assert len(data["budgets"]["items"]) == 1
    assert any("Food budget" in a["title"] for a in data["attention"])