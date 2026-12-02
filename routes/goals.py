from datetime import datetime
from decimal import Decimal

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user

from extensions import db
from models import FinancialGoal
from services.budget_service import goal_dict, goals_for
from services.validators import parse_money

goals_bp = Blueprint("goals", __name__)


def find_owned(gid):
    return FinancialGoal.query.filter_by(id=gid, user_id=current_user.id).first()


def validate_goal(data):
    errors, clean = {}, {}

    name = str(data.get("name") or "").strip()
    if not name:
        errors["name"] = "Goal name is required."
    elif len(name) > 100:
        errors["name"] = "Name must be 100 characters or fewer."
    else:
        clean["name"] = name

    target, err = parse_money(data.get("target_amount"))
    if err:
        errors["target_amount"] = err
    else:
        clean["target_amount"] = target

    raw_current = data.get("current_amount")
    if raw_current in (None, ""):
        clean["current_amount"] = Decimal("0")
    else:
        current, err = parse_money(raw_current, allow_zero=True)
        if err:
            errors["current_amount"] = err
        else:
            clean["current_amount"] = current

    raw_deadline = str(data.get("deadline") or "").strip()
    if raw_deadline:
        try:
            deadline = datetime.strptime(raw_deadline, "%Y-%m-%d").date()
            if deadline.year < 2000:
                raise ValueError
            clean["deadline"] = deadline
        except ValueError:
            errors["deadline"] = "Enter a valid date."
    else:
        clean["deadline"] = None

    return clean, errors


@goals_bp.route("/goals")
@login_required
def index():
    return render_template("goals.html")


@goals_bp.route("/api/goals", methods=["GET"])
@login_required
def list_goals():
    return jsonify(items=goals_for(current_user.id))


@goals_bp.route("/api/goals", methods=["POST"])
@login_required
def create_goal():
    clean, errors = validate_goal(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    g = FinancialGoal(user_id=current_user.id, **clean)
    db.session.add(g)
    db.session.commit()
    return jsonify(goal_dict(g)), 201


@goals_bp.route("/api/goals/<int:gid>", methods=["PUT"])
@login_required
def update_goal(gid):
    g = find_owned(gid)
    if g is None:
        return jsonify(error="Goal not found."), 404
    clean, errors = validate_goal(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    for key, value in clean.items():
        setattr(g, key, value)
    db.session.commit()
    return jsonify(goal_dict(g))


@goals_bp.route("/api/goals/<int:gid>", methods=["DELETE"])
@login_required
def delete_goal(gid):
    g = find_owned(gid)
    if g is None:
        return jsonify(error="Goal not found."), 404
    db.session.delete(g)
    db.session.commit()
    return jsonify(ok=True)


@goals_bp.route("/api/goals/<int:gid>/contribute", methods=["POST"])
@login_required
def contribute(gid):
    g = find_owned(gid)
    if g is None:
        return jsonify(error="Goal not found."), 404
    amount, err = parse_money((request.get_json(silent=True) or {}).get("amount"))
    if err:
        return jsonify(errors={"amount": err}), 400
    g.current_amount = g.current_amount + amount
    db.session.commit()
    return jsonify(goal_dict(g))