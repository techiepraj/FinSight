import warnings
import csv
import io
from datetime import date

from flask import Response
from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy import or_, func
from sqlalchemy.exc import SAWarning

from extensions import db
from models import Transaction, Category

# SQLite stores money as a float internally; SQLAlchemy warns about it. PostgreSQL is exact.
warnings.filterwarnings("ignore", category=SAWarning, message=".*Decimal objects natively.*")

transactions_bp = Blueprint("transactions", __name__)

TYPES = ["income", "expense"]
PAYMENT_METHODS = ["Cash", "UPI", "Card", "Bank Transfer", "Other"]
SORTS = {"date": Transaction.date, "amount": Transaction.amount, "title": Transaction.title}
PER_PAGE = 10
MAX_AMOUNT = Decimal("9999999999.99")


def money(value):
    return str(Decimal(str(value or 0)).quantize(Decimal("0.01")))


def serialize(t):
    return {
        "id": t.id,
        "type": t.type,
        "title": t.title,
        "amount": money(t.amount),
        "category_id": t.category_id,
        "category": t.category.name,
        "payment_method": t.payment_method,
        "date": t.date.isoformat(),
        "notes": t.notes or "",
    }


def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def validate(data):
    """Check the input. Returns (clean_values, errors)."""
    errors, clean = {}, {}

    t = str(data.get("type") or "").strip().lower()
    if t in TYPES:
        clean["type"] = t
    else:
        errors["type"] = "Choose income or expense."

    title = str(data.get("title") or "").strip()
    if not title:
        errors["title"] = "Title is required."
    elif len(title) > 150:
        errors["title"] = "Title must be 150 characters or fewer."
    else:
        clean["title"] = title

    try:
        amount = Decimal(str(data.get("amount", "")).strip())
        if not amount.is_finite():
            raise InvalidOperation
    except InvalidOperation:
        errors["amount"] = "Enter a valid amount."
    else:
        if amount <= 0:
            errors["amount"] = "Amount must be greater than zero."
        elif amount > MAX_AMOUNT:
            errors["amount"] = "Amount is too large."
        elif amount.as_tuple().exponent < -2:
            errors["amount"] = "Use at most 2 decimal places."
        else:
            clean["amount"] = amount

    method = str(data.get("payment_method") or "").strip()
    if method in PAYMENT_METHODS:
        clean["payment_method"] = method
    else:
        errors["payment_method"] = "Choose a payment method."

    d = parse_date(str(data.get("date") or ""))
    if d is None or d.year < 2000:
        errors["date"] = "Enter a valid date."
    else:
        clean["date"] = d

    notes = str(data.get("notes") or "").strip()
    if len(notes) > 1000:
        errors["notes"] = "Notes must be 1000 characters or fewer."
    else:
        clean["notes"] = notes or None

    try:
        category = db.session.get(Category, int(data.get("category_id")))
    except (TypeError, ValueError):
        category = None
    allowed = category and (category.is_default or category.user_id == current_user.id)
    if not allowed:
        errors["category_id"] = "Choose a valid category."
    elif "type" in clean and category.type != clean["type"]:
        errors["category_id"] = "This category does not match the transaction type."
    else:
        clean["category_id"] = category.id

    return clean, errors


def find_owned(tid):
    """Only ever returns a transaction that belongs to the logged-in user."""
    return Transaction.query.filter_by(id=tid, user_id=current_user.id).first()


@transactions_bp.route("/transactions")
@login_required
def index():
    return render_template("transactions.html", payment_methods=PAYMENT_METHODS)


@transactions_bp.route("/api/categories")
@login_required
def categories():
    rows = (
        Category.query.filter(or_(Category.is_default.is_(True), Category.user_id == current_user.id))
        .order_by(Category.type, Category.name)
        .all()
    )
    return jsonify(categories=[{"id": c.id, "name": c.name, "type": c.type} for c in rows])


@transactions_bp.route("/api/transactions", methods=["GET"])
@login_required
def list_transactions():
    q = Transaction.query.filter_by(user_id=current_user.id)

    t = request.args.get("type", "")
    if t in TYPES:
        q = q.filter(Transaction.type == t)

    category_id = request.args.get("category_id", type=int)
    if category_id:
        q = q.filter(Transaction.category_id == category_id)

    method = request.args.get("method", "")
    if method in PAYMENT_METHODS:
        q = q.filter(Transaction.payment_method == method)

    date_from = parse_date(request.args.get("date_from"))
    if date_from:
        q = q.filter(Transaction.date >= date_from)
    date_to = parse_date(request.args.get("date_to"))
    if date_to:
        q = q.filter(Transaction.date <= date_to)

    search = request.args.get("search", "").strip()
    if search:
        q = q.filter(or_(
            Transaction.title.icontains(search, autoescape=True),
            Transaction.notes.icontains(search, autoescape=True),
        ))

    # Totals for everything that matches the filters (not just this page)
    sums = dict(
        q.with_entities(Transaction.type, func.sum(Transaction.amount))
        .group_by(Transaction.type)
        .all()
    )

    column = SORTS.get(request.args.get("sort", "date"), Transaction.date)
    column = column.asc() if request.args.get("dir") == "asc" else column.desc()
    q = q.order_by(column, Transaction.id.desc())

    page = request.args.get("page", 1, type=int)
    pagination = q.paginate(page=page, per_page=PER_PAGE, error_out=False)

    return jsonify(
        items=[serialize(x) for x in pagination.items],
        page=pagination.page,
        pages=max(pagination.pages, 1),
        total=pagination.total,
        income_total=money(sums.get("income")),
        expense_total=money(sums.get("expense")),
    )


@transactions_bp.route("/api/transactions", methods=["POST"])
@login_required
def create_transaction():
    clean, errors = validate(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    t = Transaction(user_id=current_user.id, **clean)
    db.session.add(t)
    db.session.commit()
    return jsonify(serialize(t)), 201


@transactions_bp.route("/api/transactions/<int:tid>", methods=["PUT"])
@login_required
def update_transaction(tid):
    t = find_owned(tid)
    if t is None:
        return jsonify(error="Transaction not found."), 404
    clean, errors = validate(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    for key, value in clean.items():
        setattr(t, key, value)
    db.session.commit()
    return jsonify(serialize(t))


@transactions_bp.route("/api/transactions/<int:tid>", methods=["DELETE"])
@login_required
def delete_transaction(tid):
    t = find_owned(tid)
    if t is None:
        return jsonify(error="Transaction not found."), 404
    db.session.delete(t)
    db.session.commit()
    return jsonify(ok=True)
CSV_RISKY = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Stop spreadsheet programs from running text that starts like a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(CSV_RISKY) else text


@transactions_bp.route("/transactions/export.csv")
@login_required
def export_csv():
    rows = (
        db.session.query(Transaction, Category.name)
        .join(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == current_user.id)      # only this user's rows
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .all()
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Date", "Type", "Title", "Category", "Payment method", "Amount", "Notes"])
    for t, category_name in rows:
        writer.writerow([t.date.isoformat(), t.type, safe_cell(t.title), safe_cell(category_name),
                         t.payment_method, money(t.amount), safe_cell(t.notes)])

    filename = f"finsight-transactions-{date.today().isoformat()}.csv"
    return Response(
        "\ufeff" + buffer.getvalue(),                      # the BOM makes Excel read ₹ and accents correctly
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
# ---------- CSV import ----------
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 2000
REQUIRED_COLUMNS = ["date", "type", "title", "category", "payment method", "amount"]


def unprotect(text):
    """Undo the apostrophe our own export adds in front of text that looks like a formula."""
    text = (text or "").strip()
    return text[1:] if text[:2] in ("'=", "'+", "'-", "'@") else text


def read_import(upload):
    """Returns (rows, errors). rows is None when the file cannot be read at all."""
    raw = upload.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        return None, [{"row": 0, "message": "The file is larger than 2 MB."}]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, [{"row": 0, "message": "The file must be saved as a UTF-8 CSV."}]

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return None, [{"row": 0, "message": "The file is empty."}]
    headers = {h.strip().lower(): h for h in reader.fieldnames if h}
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        return None, [{"row": 1, "message": "Missing column(s): " + ", ".join(missing)}]

    allowed = Category.query.filter(or_(Category.is_default.is_(True), Category.user_id == current_user.id)).all()
    cats = {(c.name.lower(), c.type): c.id for c in allowed}

    def get(rec, key):
        return rec.get(headers.get(key, ""), "") or ""

    rows, errors = [], []
    for n, rec in enumerate(reader, start=2):
        if n - 1 > MAX_IMPORT_ROWS:
            errors.append({"row": n, "message": f"Too many rows. The limit is {MAX_IMPORT_ROWS}."})
            break
        if not any((v or "").strip() for v in rec.values() if isinstance(v, str)):
            continue                                              # skip blank lines

        kind = get(rec, "type").strip().lower()
        category_name = get(rec, "category").strip()
        category_id = cats.get((category_name.lower(), kind))
        if kind in TYPES and category_id is None:
            errors.append({"row": n, "message": f'Unknown {kind} category "{category_name}".'})
            continue

        method_text = get(rec, "payment method").strip()
        method = next((m for m in PAYMENT_METHODS if m.lower() == method_text.lower()), method_text)
        data = {
            "type": kind,
            "title": unprotect(get(rec, "title")),
            "amount": get(rec, "amount").replace("₹", "").replace(",", "").strip(),
            "category_id": category_id,
            "payment_method": method,
            "date": get(rec, "date").strip(),
            "notes": unprotect(get(rec, "notes")),
        }
        clean, errs = validate(data)
        if errs:
            errors.append({"row": n, "message": " ".join(errs.values())})
        else:
            rows.append(clean)
    return rows, errors


@transactions_bp.route("/api/transactions/import", methods=["POST"])
@login_required
def import_csv():
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return jsonify(error="Choose a CSV file first."), 400

    rows, errors = read_import(upload)
    if rows is None:
        return jsonify(valid=0, errors=errors, error_count=len(errors), imported=0), 400

    result = {"valid": len(rows), "errors": errors[:50], "error_count": len(errors), "imported": 0}
    # All or nothing: a file with even one bad row imports nothing, so corrupted data never slips in.
    if request.form.get("confirm") == "1" and not errors and rows:
        for clean in rows:
            db.session.add(Transaction(user_id=current_user.id, **clean))
        db.session.commit()
        result["imported"] = len(rows)
    return jsonify(result)


@transactions_bp.route("/transactions/import-template.csv")
@login_required
def import_template():
    text = ("Date,Type,Title,Category,Payment method,Amount,Notes\n"
            "2026-09-25,expense,Swiggy Dinner,Food,UPI,450,Dinner\n"
            "2026-09-01,income,Monthly salary,Salary,Bank Transfer,50000,\n")
    return Response(text, mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="finsight-import-sample.csv"'})