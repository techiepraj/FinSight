from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user, logout_user

from extensions import db
from models import User, Category, Transaction, Budget, FinancialGoal, Subscription

settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/settings")
@login_required
def index():
    return render_template("settings.html")


@settings_bp.route("/api/settings/profile", methods=["POST"])
@login_required
def profile():
    name = str((request.get_json(silent=True) or {}).get("name") or "").strip()
    if not name:
        return jsonify(errors={"name": "Name is required."}), 400
    if len(name) > 100:
        return jsonify(errors={"name": "Name must be 100 characters or fewer."}), 400
    current_user.name = name
    db.session.commit()
    return jsonify(ok=True, name=name)


@settings_bp.route("/api/settings/password", methods=["POST"])
@login_required
def password():
    d = request.get_json(silent=True) or {}
    cur, new, conf = (str(d.get(k) or "") for k in ("current_password", "new_password", "confirm_password"))
    errors = {}
    if not current_user.check_password(cur):
        errors["current_password"] = "Your current password is not correct."
    if len(new) < 8:
        errors["new_password"] = "Use at least 8 characters."
    elif new == cur:
        errors["new_password"] = "Choose a different password from the current one."
    if new != conf:
        errors["confirm_password"] = "The passwords do not match."
    if errors:
        return jsonify(errors=errors), 400
    current_user.set_password(new)
    db.session.commit()
    return jsonify(ok=True)


@settings_bp.route("/api/settings/delete", methods=["POST"])
@login_required
def delete_account():
    if current_user.is_admin():
        return jsonify(error="Admin accounts cannot be deleted here."), 400
    pw = str((request.get_json(silent=True) or {}).get("password") or "")
    if not current_user.check_password(pw):
        return jsonify(errors={"password": "That password is not correct."}), 400

    uid = current_user.id
    user = db.session.get(User, uid)
    logout_user()
    for model in (Transaction, Budget, FinancialGoal, Subscription):
        model.query.filter_by(user_id=uid).delete()
    Category.query.filter_by(user_id=uid).delete()
    db.session.delete(user)
    db.session.commit()
    return jsonify(ok=True)