import io
from datetime import date, timedelta
from decimal import Decimal

from extensions import db
from models import Category, Transaction, User
from services.analytics_service import load_frame, savings_analysis

HEADER = "Date,Type,Title,Category,Payment method,Amount,Notes\n"


def tx(category_id, **over):
    data = {"type": "expense", "title": "Lunch", "amount": "450", "category_id": category_id,
            "payment_method": "UPI", "date": date.today().isoformat(), "notes": ""}
    data.update(over)
    return data


def upload(client, text, confirm=False):
    data = {"file": (io.BytesIO(text.encode("utf-8")), "t.csv")}
    if confirm:
        data["confirm"] = "1"
    return client.post("/api/transactions/import", data=data, content_type="multipart/form-data")


# ---------------- settings ----------------
def test_update_profile(client_a):
    assert client_a.post("/api/settings/profile", json={"name": "Alice New"}).status_code == 200
    assert User.query.filter_by(email="a@example.com").one().name == "Alice New"
    assert client_a.post("/api/settings/profile", json={"name": " "}).status_code == 400


def test_change_password(client_a, client):
    r = client_a.post("/api/settings/password", json={
        "current_password": "password123", "new_password": "newpassword9", "confirm_password": "newpassword9"})
    assert r.status_code == 200
    assert client.post("/login", data={"email": "a@example.com", "password": "newpassword9"}).status_code == 302


def test_password_rules(client_a):
    def attempt(**over):
        body = {"current_password": "password123", "new_password": "newpassword9", "confirm_password": "newpassword9"}
        body.update(over)
        return client_a.post("/api/settings/password", json=body)
    assert "current_password" in attempt(current_password="wrong").get_json()["errors"]
    assert "new_password" in attempt(new_password="short", confirm_password="short").get_json()["errors"]
    assert "confirm_password" in attempt(confirm_password="different99").get_json()["errors"]


def test_delete_account_removes_everything(client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food")))
    assert client_a.post("/api/settings/delete", json={"password": "wrong"}).status_code == 400
    assert client_a.post("/api/settings/delete", json={"password": "password123"}).status_code == 200
    assert User.query.filter_by(email="a@example.com").first() is None
    assert Transaction.query.count() == 0
    assert client_a.get("/dashboard").status_code == 302


def test_admin_cannot_delete_own_account(app, make_user, login):
    make_user("admin@example.com", role="admin")
    c = app.test_client()
    login(c, "admin@example.com")
    assert c.post("/api/settings/delete", json={"password": "password123"}).status_code == 400


def test_settings_requires_login(client):
    assert client.get("/settings").status_code == 302
    assert client.post("/api/settings/profile", json={"name": "x"}).status_code == 401


# ---------------- csv import ----------------
def test_import_checks_first_then_imports(client_a):
    text = (HEADER + "2026-09-01,expense,Lunch,Food,UPI,250,\n"
            '2026-09-02,income,Salary,Salary,bank transfer,"₹50,000",\n')
    checked = upload(client_a, text).get_json()
    assert checked["valid"] == 2 and checked["errors"] == [] and checked["imported"] == 0
    assert client_a.get("/api/transactions").get_json()["total"] == 0
    assert upload(client_a, text, True).get_json()["imported"] == 2
    data = client_a.get("/api/transactions?sort=amount&dir=desc").get_json()
    assert data["total"] == 2 and data["items"][0]["amount"] == "50000.00"
    assert data["items"][0]["payment_method"] == "Bank Transfer"


def test_import_with_errors_imports_nothing(client_a):
    text = (HEADER + "2026-09-01,expense,Good row,Food,UPI,250,\n"
            "2026-09-02,expense,Bad amount,Food,UPI,abc,\n"
            "2026-13-45,expense,Bad date,Food,UPI,100,\n"
            "2026-09-03,transfer,Bad type,Food,UPI,100,\n"
            "2026-09-04,expense,Bad category,Nonsense,UPI,100,\n"
            "2026-09-05,expense,,Food,UPI,100,\n")
    r = upload(client_a, text, True).get_json()
    assert r["valid"] == 1 and r["error_count"] == 5 and r["imported"] == 0
    assert {e["row"] for e in r["errors"]} == {3, 4, 5, 6, 7}
    assert client_a.get("/api/transactions").get_json()["total"] == 0


def test_import_missing_columns_and_no_file(client_a):
    r = upload(client_a, "Date,Title\n2026-09-01,x\n")
    assert r.status_code == 400 and "Missing column" in r.get_json()["errors"][0]["message"]
    assert client_a.post("/api/transactions/import", data={}).status_code == 400


def test_export_then_import_round_trip(client_a, client_b, cat):
    client_a.post("/api/transactions", json=tx(cat("Food"), title="=SUM(1+1)", notes="@note"))
    exported = client_a.get("/transactions/export.csv").data
    r = client_b.post("/api/transactions/import",
                      data={"file": (io.BytesIO(exported), "e.csv"), "confirm": "1"}, content_type="multipart/form-data")
    assert r.get_json()["imported"] == 1
    item = client_b.get("/api/transactions").get_json()["items"][0]
    assert item["title"] == "=SUM(1+1)" and item["notes"] == "@note"


def test_import_is_private_and_needs_login(client_a, client_b, client):
    upload(client_a, HEADER + "2026-09-01,expense,Lunch,Food,UPI,250,\n", True)
    assert client_b.get("/api/transactions").get_json()["total"] == 0
    assert client.post("/api/transactions/import", data={}).status_code == 401


# ---------------- reports ----------------
def test_report_json_and_pdf(client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food")))
    d = client_a.get("/api/reports?period=all").get_json()
    assert {"summary", "categories", "savings", "budgets", "goals", "subscriptions", "forecast", "unusual"} <= set(d)
    pdf = client_a.get("/reports/download.pdf?period=all")
    assert pdf.status_code == 200 and pdf.mimetype == "application/pdf" and pdf.data.startswith(b"%PDF")


def test_report_without_data_still_works(client_a):
    assert client_a.get("/reports/download.pdf").data.startswith(b"%PDF")
    assert client_a.get("/reports").status_code == 200


def test_report_is_private(client_a, client_b, cat):
    client_a.post("/api/transactions", json=tx(cat("Food")))
    assert client_b.get("/api/reports?period=all").get_json()["summary"]["count"] == 0


def test_reports_require_login(client):
    assert client.get("/api/reports").status_code == 401
    assert client.get("/reports/download.pdf").status_code == 302


# ---------------- analytics trends and extras ----------------
def test_trend_by_day_and_month(client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food"), amount="100"))
    d = client_a.get("/api/analytics/trend?range=last_7&by=day").get_json()
    assert len(d["labels"]) == 7 and d["total_expense"] == 100.0 and d["expense"][-1] == 100.0
    m = client_a.get("/api/analytics/trend?range=last_6_months&by=month").get_json()
    assert m["by"] == "month" and len(m["labels"]) == 6


def test_trend_custom_range_and_validation(client_a):
    ok = client_a.get("/api/analytics/trend?range=custom&from=2026-01-01&to=2026-01-31&by=week")
    assert ok.status_code == 200 and ok.get_json()["by"] == "week"
    assert client_a.get("/api/analytics/trend?range=custom&from=nope&to=2026-01-31").status_code == 400
    assert client_a.get("/api/analytics/trend?range=custom&from=2026-02-01&to=2026-01-01").status_code == 400
    assert client_a.get("/api/analytics/trend?range=forever").status_code == 400


def test_long_daily_range_is_grouped(client_a):
    r = client_a.get("/api/analytics/trend?range=custom&from=2026-01-01&to=2026-07-30&by=day").get_json()
    assert r["by"] == "week"


def test_trend_requires_login_and_is_private(client, client_a, client_b, cat):
    assert client.get("/api/analytics/trend").status_code == 401
    client_a.post("/api/transactions", json=tx(cat("Food"), amount="100"))
    assert client_b.get("/api/analytics/trend?range=last_7").get_json()["total_expense"] == 0


def test_unusual_spending_section(client_a, cat):
    for i in range(6):
        client_a.post("/api/transactions", json=tx(cat("Food"), amount="300", date=(date.today() - timedelta(days=20 + i)).isoformat()))
    client_a.post("/api/transactions", json=tx(cat("Food"), title="Big dinner", amount="3000", date=(date.today() - timedelta(days=2)).isoformat()))
    items = client_a.get("/api/analytics").get_json()["extras"]["unusual"]
    assert [u["title"] for u in items] == ["Big dinner"]


def test_savings_statement_compares_months(app, make_user):
    user = make_user("u@example.com")
    cat_in = Category.query.filter_by(name="Salary", type="income").one()
    cat_out = Category.query.filter_by(name="Food", type="expense", is_default=True).one()
    for month, income, spend in [(7, 5000, 4000), (8, 5000, 3000)]:
        db.session.add(Transaction(user_id=user.id, category_id=cat_in.id, type="income", title="s", amount=Decimal(income),
                                   payment_method="UPI", date=date(2026, month, 1)))
        db.session.add(Transaction(user_id=user.id, category_id=cat_out.id, type="expense", title="f", amount=Decimal(spend),
                                   payment_method="UPI", date=date(2026, month, 2)))
    db.session.commit()
    result = savings_analysis(load_frame(user.id), date(2026, 9, 25))
    assert any("savings increased" in s for s in result["statements"])
    assert any("expenses decreased" in s for s in result["statements"])
    assert result["avg_savings"] == 1500.0