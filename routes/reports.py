from flask import Blueprint, render_template, request, jsonify, Response
from flask_login import login_required, current_user

from services.analytics_service import PERIODS
from services.report_service import report_data, build_pdf

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/reports")
@login_required
def index():
    return render_template("reports.html", periods=PERIODS)


@reports_bp.route("/api/reports")
@login_required
def data():
    return jsonify(report_data(current_user, request.args.get("period", "this_month")))


@reports_bp.route("/reports/download.pdf")
@login_required
def download_pdf():
    d = report_data(current_user, request.args.get("period", "this_month"))
    return Response(build_pdf(d), mimetype="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="finsight-report-{d["generated"]}.pdf"'})