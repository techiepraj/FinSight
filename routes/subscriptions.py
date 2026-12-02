from datetime import date, datetime

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user

from extensions import db
from models import Subscription, Category
from services.subscription_service import (
    CYCLES, STATUSES, advance, sub_dict, subscriptions_summary,
)
from services.validators import parse_money

subscriptions_bp = Blueprint("subscriptions", __name__)


def find_owned(sid):
    return Subscription.query.filter_by(id=sid, user_id=current_user.id).first()


def validate(data):
    errors, clean = {}, {}

    name = str(data.get("name") or "").strip()
    if not name:
        errors["name"] = "Name is required."
    elif len(name) > 100:
        errors["name"] = "Name must be 100 characters or fewer."
    else:
        clean["name"] = name

    amount, err = parse_money(data.get("amount"))
    if err:
        errors["amount"] = err
    else:
        clean["amount"] = amount

    cycle = str(data.get("billing_cycle") or "").lower()
    if cycle in CYCLES:
        clean["billing_cycle"] = cycle
    else:
        errors["billing_cycle"] = "Choose weekly, monthly, quarterly or yearly."

    try:
        d = datetime.strptime(str(data.get("next_payment_date") or ""), "%Y-%m-%d").date()
        if d.year < 2000:
            raise ValueError
        clean["next_payment_date"] = d
    except ValueError:
        errors["next_payment_date"] = "Enter a valid date."

    status = str(data.get("status") or "active").lower()
    if status in STATUSES:
        clean["status"] = status
    else:
        errors["status"] = "Choose active, paused or cancelled."

    notes = str(data.get("notes") or "").strip()
    if len(notes) > 500:
        errors["notes"] = "Notes must be 500 characters or fewer."
    else:
        clean["notes"] = notes or None

    raw_cat = data.get("category_id")
    if raw_cat in (None, ""):
        clean["category_id"] = None
    else:
        try:
            c = db.session.get(Category, int(raw_cat))
        except (TypeError, ValueError):
            c = None
        if c and c.type == "expense" and (c.is_default or c.user_id == current_user.id):
            clean["category_id"] = c.id
        else:
            errors["category_id"] = "Choose a valid category."

    return clean, errors


@subscriptions_bp.route("/subscriptions")
@login_required
def index():
    return render_template("subscriptions.html")


@subscriptions_bp.route("/api/subscriptions", methods=["GET"])
@login_required
def list_subscriptions():
    return jsonify(subscriptions_summary(current_user.id))


@subscriptions_bp.route("/api/subscriptions", methods=["POST"])
@login_required
def create_subscription():
    clean, errors = validate(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    s = Subscription(user_id=current_user.id, **clean)
    db.session.add(s)
    db.session.commit()
    return jsonify(sub_dict(s)), 201


@subscriptions_bp.route("/api/subscriptions/<int:sid>", methods=["PUT"])
@login_required
def update_subscription(sid):
    s = find_owned(sid)
    if s is None:
        return jsonify(error="Subscription not found."), 404
    clean, errors = validate(request.get_json(silent=True) or {})
    if errors:
        return jsonify(errors=errors), 400
    for key, value in clean.items():
        setattr(s, key, value)
    db.session.commit()
    return jsonify(sub_dict(s))


@subscriptions_bp.route("/api/subscriptions/<int:sid>", methods=["DELETE"])
@login_required
def delete_subscription(sid):
    s = find_owned(sid)
    if s is None:
        return jsonify(error="Subscription not found."), 404
    db.session.delete(s)
    db.session.commit()
    return jsonify(ok=True)


@subscriptions_bp.route("/api/subscriptions/<int:sid>/paid", methods=["POST"])
@login_required
def mark_paid(sid):
    """Move the next payment date forward by one billing cycle."""
    s = find_owned(sid)
    if s is None:
        return jsonify(error="Subscription not found."), 404
    if s.status != "active":
        return jsonify(error="Only active subscriptions can be marked as paid."), 400
    d = advance(s.next_payment_date, s.billing_cycle)
    while d < date.today():                  # catch up if several payments were missed
        d = advance(d, s.billing_cycle)
    s.next_payment_date = d
    db.session.commit()
    return jsonify(sub_dict(s))