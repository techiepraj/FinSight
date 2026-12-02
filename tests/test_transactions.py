import pytest

from extensions import db
from models import Category, User


def payload(category_id, **over):
    data = {"type": "expense", "title": "Swiggy Dinner", "amount": "450",
            "category_id": category_id, "payment_method": "UPI",
            "date": "2026-09-25", "notes": "Dinner"}
    data.update(over)
    return data


def test_create_transaction(client_a, cat):
    r = client_a.post("/api/transactions", json=payload(cat("Food")))
    assert r.status_code == 201
    body = r.get_json()
    assert body["amount"] == "450.00"
    assert body["category"] == "Food"


@pytest.mark.parametrize("amount", ["-5", "0", "abc", "12.345", ""])
def test_invalid_amount_rejected(client_a, cat, amount):
    r = client_a.post("/api/transactions", json=payload(cat("Food"), amount=amount))
    assert r.status_code == 400
    assert "amount" in r.get_json()["errors"]


def test_missing_fields_rejected(client_a):
    r = client_a.post("/api/transactions", json={})
    assert r.status_code == 400
    assert {"type", "title", "amount", "payment_method", "date", "category_id"} <= set(
        r.get_json()["errors"]
    )


def test_invalid_date_rejected(client_a, cat):
    r = client_a.post("/api/transactions", json=payload(cat("Food"), date="2026-13-45"))
    assert r.status_code == 400
    assert "date" in r.get_json()["errors"]


def test_category_must_match_type(client_a, cat):
    r = client_a.post("/api/transactions", json=payload(cat("Food"), type="income"))
    assert r.status_code == 400
    assert "category_id" in r.get_json()["errors"]


def test_api_requires_login(client):
    r = client.get("/api/transactions")
    assert r.status_code == 401
    assert "error" in r.get_json()


def test_users_only_see_their_own_transactions(client_a, client_b, cat):
    client_a.post("/api/transactions", json=payload(cat("Food")))
    client_a.post("/api/transactions", json=payload(cat("Rent"), title="House rent"))
    client_b.post("/api/transactions", json=payload(cat("Food"), title="Bob lunch"))

    assert client_a.get("/api/transactions").get_json()["total"] == 2
    b = client_b.get("/api/transactions").get_json()
    assert b["total"] == 1
    assert b["items"][0]["title"] == "Bob lunch"


def test_user_cannot_edit_or_delete_someone_elses_transaction(client_a, client_b, cat):
    tid = client_a.post("/api/transactions", json=payload(cat("Food"))).get_json()["id"]

    assert client_b.put(f"/api/transactions/{tid}", json=payload(cat("Food"), title="Hacked")).status_code == 404
    assert client_b.delete(f"/api/transactions/{tid}").status_code == 404

    items = client_a.get("/api/transactions").get_json()["items"]
    assert len(items) == 1 and items[0]["title"] == "Swiggy Dinner"


def test_cannot_use_another_users_custom_category(app, client_a, client_b):
    bob = User.query.filter_by(email="b@example.com").one()
    secret = Category(name="Secret", type="expense", user_id=bob.id)
    db.session.add(secret)
    db.session.commit()

    r = client_a.post("/api/transactions", json=payload(secret.id))
    assert r.status_code == 400
    assert "category_id" in r.get_json()["errors"]


def test_update_and_delete_own_transaction(client_a, cat):
    tid = client_a.post("/api/transactions", json=payload(cat("Food"))).get_json()["id"]

    r = client_a.put(f"/api/transactions/{tid}", json=payload(cat("Food"), amount="500", title="Updated"))
    assert r.status_code == 200
    assert r.get_json()["amount"] == "500.00"

    assert client_a.delete(f"/api/transactions/{tid}").status_code == 200
    assert client_a.get("/api/transactions").get_json()["total"] == 0


def test_filters_search_and_sort(client_a, cat):
    client_a.post("/api/transactions", json=payload(cat("Food")))
    client_a.post("/api/transactions", json=payload(
        cat("Salary", "income"), type="income", title="Salary", amount="50000", date="2026-09-01"))
    client_a.post("/api/transactions", json=payload(
        cat("Rent"), title="House rent", amount="12000", date="2026-09-05"))

    def get(query):
        return client_a.get("/api/transactions?" + query).get_json()

    assert get("type=income")["total"] == 1
    assert get("search=swiggy")["total"] == 1
    assert get("search=%25")["total"] == 0              # a literal % is not a wildcard
    assert get("date_from=2026-09-05")["total"] == 2
    assert get("sort=amount&dir=desc")["items"][0]["title"] == "Salary"

    all_rows = get("")
    assert all_rows["income_total"] == "50000.00"
    assert all_rows["expense_total"] == "12450.00"


def test_pagination(client_a, cat):
    for i in range(11):
        client_a.post("/api/transactions", json=payload(cat("Food"), title=f"Item {i}"))
    page1 = client_a.get("/api/transactions?page=1").get_json()
    page2 = client_a.get("/api/transactions?page=2").get_json()
    assert len(page1["items"]) == 10
    assert page1["pages"] == 2
    assert len(page2["items"]) == 1