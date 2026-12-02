from flask import Blueprint, render_template, jsonify
from flask_login import login_required, current_user

from services.analytics_service import analytics_overview
from services.forecast_service import forecast

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/analytics")
@login_required
def index():
    return render_template("analytics.html")


@analytics_bp.route("/api/analytics")
@login_required
def data():
    return jsonify(overview=analytics_overview(current_user.id), forecast=forecast(current_user.id))