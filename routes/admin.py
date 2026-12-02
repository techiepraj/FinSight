from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, render_template, request, jsonify, abort, current_app
from flask_login import current_user
from sqlalchemy import func, or_

from extensions import db
from models import User, Category, Transaction, Budget

admin_bp = Blueprint("admin", __name__)


def admin_required(view):
    """Only logged-in admins may open the page. Everyone else gets 401 (not logged in) or 403."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        if not current_user.is_admin():
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@admin_bp.route("/admin")
@admin_required
def index():
    return render_template("admin.html")


@admin_bp.route("/api/admin/stats")
@admin_required
def stats():
    week_ago = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=7)
    return jsonify(
        total=User.query.count(),
        active=User.query.filter_by(is_active=True).count(),
        new_week=User.query.filter(User.created_at >= week_ago).count(),
        transactions=Transaction.query.count(),   # a count only: no amounts, no titles
    )


@admin_bp.route("/api/admin/users")
@admin_required
def users():
    q = User.query
    term = request.args.get("search", "").strip()
    if term:
        q = q.filter(or_(User.name.icontains(term, autoescape=True),
                         User.email.icontains(term, autoescape=True)))
    rows = q.order_by(User.created_at.desc(), User.id.desc()).limit(200).all()
    return jsonify(items=[
        {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
         "is_active": u.is_active, "joined": u.created_at.date().isoformat(),
         "is_me": u.id == current_user.id}
        for u in rows
    ])


@admin_bp.route("/api/admin/users/<int:uid>/status", methods=["POST"])
@admin_required
def set_status(uid):
    user = db.session.get(User, uid)
    if user is None:
        return jsonify(error="User not found."), 404
    if user.id == current_user.id:
        return jsonify(error="You cannot deactivate your own account."), 400
    active = (request.get_json(silent=True) or {}).get("active")
    if not isinstance(active, bool):
        return jsonify(error="Send active as true or false."), 400
    user.is_active = active
    db.session.commit()
    return jsonify(ok=True, is_active=active)


# ---------- default categories ----------
def clean_name(raw):
    name = str(raw or "").strip()
    if not name:
        return None, "Enter a category name."
    if len(name) > 50:
        return None, "Name must be 50 characters or fewer."
    return name, None


def name_taken(name, kind, ignore_id=None):
    q = Category.query.filter(Category.is_default.is_(True), Category.type == kind,
                              func.lower(Category.name) == name.lower())
    if ignore_id:
        q = q.filter(Category.id != ignore_id)
    return q.first() is not None


def in_use(category):
    return (Transaction.query.filter_by(category_id=category.id).count()
            + Budget.query.filter_by(category_id=category.id).count()) > 0


@admin_bp.route("/api/admin/categories", methods=["GET"])
@admin_required
def list_categories():
    rows = Category.query.filter_by(is_default=True).order_by(Category.type, Category.name).all()
    return jsonify(items=[{"id": c.id, "name": c.name, "type": c.type, "in_use": in_use(c)} for c in rows])


@admin_bp.route("/api/admin/categories", methods=["POST"])
@admin_required
def add_category():
    data = request.get_json(silent=True) or {}
    name, err = clean_name(data.get("name"))
    kind = data.get("type")
    if err:
        return jsonify(error=err), 400
    if kind not in ("income", "expense"):
        return jsonify(error="Choose income or expense."), 400
    if name_taken(name, kind):
        return jsonify(error="That category already exists."), 400
    c = Category(name=name, type=kind, is_default=True)
    db.session.add(c)
    db.session.commit()
    return jsonify(id=c.id), 201


@admin_bp.route("/api/admin/categories/<int:cid>", methods=["PUT"])
@admin_required
def rename_category(cid):
    c = Category.query.filter_by(id=cid, is_default=True).first()
    if c is None:
        return jsonify(error="Category not found."), 404
    name, err = clean_name((request.get_json(silent=True) or {}).get("name"))
    if err:
        return jsonify(error=err), 400
    if name_taken(name, c.type, ignore_id=c.id):
        return jsonify(error="That category already exists."), 400
    c.name = name
    db.session.commit()
    return jsonify(ok=True)


@admin_bp.route("/api/admin/categories/<int:cid>", methods=["DELETE"])
@admin_required
def delete_category(cid):
    c = Category.query.filter_by(id=cid, is_default=True).first()
    if c is None:
        return jsonify(error="Category not found."), 404
    if in_use(c):
        return jsonify(error="This category is used by existing records, so it cannot be deleted."), 409
    db.session.delete(c)
    db.session.commit()
    return jsonify(ok=True)