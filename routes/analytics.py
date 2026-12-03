from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user

from services.analytics_service import analytics_overview, analytics_extras, trend_data
from services.forecast_service import forecast

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/analytics")
@login_required
def index():
    return render_template("analytics.html")


@analytics_bp.route("/api/analytics")
@login_required
def data():
    return jsonify(overview=analytics_overview(current_user.id),
                   forecast=forecast(current_user.id),
                   extras=analytics_extras(current_user.id))


@analytics_bp.route("/api/analytics/trend")
@login_required
def trend():
    try:
        result = trend_data(current_user.id, request.args.get("range", "last_30"), request.args.get("by", "day"),
                            request.args.get("from"), request.args.get("to"))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(result)