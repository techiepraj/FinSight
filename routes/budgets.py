from datetime import date

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Budget, Category
from services.budget_service import budget_progress, previous_month
from services.validators import parse_money, parse_period

budgets_bp = Blueprint("budgets", __name__)


def find_owned(bid):
    return Budget.query.filter_by(id=bid, user_id=current_user.id).first()


def expense_category(raw):
    try:
        c = db.session.get(Category, int(raw))
    except (TypeError, ValueError):
        return None
    if c and c.type == "expense" and (c.is_default or c.user_id == current_user.id):
        return c
    return None


@budgets_bp.route("/budgets")
@login_required
def index():
    return render_template("budgets.html")


@budgets_bp.route("/api/budgets", methods=["GET"])
@login_required
def list_budgets():
    today = date.today()
    period = parse_period(
        request.args.get("month", today.month), request.args.get("year", today.year)
    ) or (today.month, today.year)
    return jsonify(budget_progress(current_user.id, *period))


@budgets_bp.route("/api/budgets", methods=["POST"])
@login_required
def create_budget():
    data = request.get_json(silent=True) or {}
    errors = {}

    category = expense_category(data.get("category_id"))
    if category is None:
        errors["category_id"] = "Choose an expense category."

    amount, err = parse_money(data.get("amount"))
    if err:
        errors["amount"] = err

    period = parse_period(data.get("month"), data.get("year"))
    if period is None:
        errors["month"] = "Choose a valid month."

    if not errors and Budget.query.filter_by(
        user_id=current_user.id, category_id=category.id, month=period[0], year=period[1]
    ).first():
        errors["category_id"] = "A budget for this category and month already exists."

    if errors:
        return jsonify(errors=errors), 400

    b = Budget(user_id=current_user.id, category_id=category.id,
               amount=amount, month=period[0], year=period[1])
    db.session.add(b)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(errors={"category_id": "A budget for this category and month already exists."}), 400
    return jsonify(ok=True, id=b.id), 201


@budgets_bp.route("/api/budgets/<int:bid>", methods=["PUT"])
@login_required
def update_budget(bid):
    b = find_owned(bid)
    if b is None:
        return jsonify(error="Budget not found."), 404
    amount, err = parse_money((request.get_json(silent=True) or {}).get("amount"))
    if err:
        return jsonify(errors={"amount": err}), 400
    b.amount = amount
    db.session.commit()
    return jsonify(ok=True)


@budgets_bp.route("/api/budgets/<int:bid>", methods=["DELETE"])
@login_required
def delete_budget(bid):
    b = find_owned(bid)
    if b is None:
        return jsonify(error="Budget not found."), 404
    db.session.delete(b)
    db.session.commit()
    return jsonify(ok=True)


@budgets_bp.route("/api/budgets/copy-previous", methods=["POST"])
@login_required
def copy_previous():
    data = request.get_json(silent=True) or {}
    period = parse_period(data.get("month"), data.get("year"))
    if period is None:
        return jsonify(error="Choose a valid month."), 400

    month, year = period
    existing = {
        b.category_id
        for b in Budget.query.filter_by(user_id=current_user.id, month=month, year=year)
    }
    pm, py = previous_month(month, year)
    created = 0
    for b in Budget.query.filter_by(user_id=current_user.id, month=pm, year=py):
        if b.category_id not in existing:
            db.session.add(Budget(user_id=current_user.id, category_id=b.category_id,
                                  amount=b.amount, month=month, year=year))
            created += 1
    db.session.commit()
    return jsonify(created=created)
