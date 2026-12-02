from datetime import date


def tx(category_id, **over):
    data = {"type": "expense", "title": "Lunch", "amount": "450", "category_id": category_id,
            "payment_method": "UPI", "date": date.today().isoformat(), "notes": "ok"}
    data.update(over)
    return data


def read(response):
    return response.data.decode("utf-8-sig")


def test_csv_has_header_and_rows(client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food")))
    r = client_a.get("/transactions/export.csv")
    assert r.status_code == 200
    assert r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    lines = read(r).strip().splitlines()
    assert lines[0] == "Date,Type,Title,Category,Payment method,Amount,Notes"
    assert "Lunch" in lines[1] and "450.00" in lines[1]


def test_csv_only_contains_the_users_own_rows(client_a, client_b, cat):
    client_a.post("/api/transactions", json=tx(cat("Food"), title="Alice lunch"))
    client_b.post("/api/transactions", json=tx(cat("Food"), title="Bob lunch"))
    text = read(client_a.get("/transactions/export.csv"))
    assert "Alice lunch" in text and "Bob lunch" not in text


def test_csv_blocks_formula_injection(client_a, cat):
    client_a.post("/api/transactions", json=tx(cat("Food"), title="=HYPERLINK(\"http://evil\")", notes="@cmd"))
    text = read(client_a.get("/transactions/export.csv"))
    assert "'=HYPERLINK" in text
    assert "'@cmd" in text


def test_csv_requires_login(client):
    r = client.get("/transactions/export.csv")
    assert r.status_code == 302 and "/login" in r.headers["Location"]