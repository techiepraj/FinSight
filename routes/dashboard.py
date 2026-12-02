from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user

from services.analytics_service import dashboard_data

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/dashboard")
@login_required
def index():
    return render_template("dashboard.html")


@dashboard_bp.route("/api/dashboard")
@login_required
def data():
    period = request.args.get("period", "this_month")
    return jsonify(dashboard_data(current_user.id, period))