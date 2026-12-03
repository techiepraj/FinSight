import click
from flask import Flask, redirect, url_for, flash, request, jsonify, render_template
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from config import Config
from extensions import db, login_manager, csrf

ERRORS = {
    403: ("Access denied", "You don't have permission to open this page."),
    404: ("Page not found", "The page you are looking for does not exist or was moved."),
    405: ("Method not allowed", "That action is not allowed on this page."),
    500: ("Something went wrong", "An unexpected error occurred. Please try again."),
}


def register_error_handlers(app):
    def handle(error):
        code = error.code if isinstance(error, HTTPException) else 500
        if code == 500:
            db.session.rollback()  # leave the database in a clean state
        title, message = ERRORS.get(code, ("Error", "Something went wrong."))
        if request.path.startswith("/api/"):
            return jsonify(error=title), code
        return render_template("error.html", code=code, title=title, message=message), code

    for code in ERRORS:
        app.register_error_handler(code, handle)


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from models import User

    @login_manager.user_loader
    def load_user(user_id):
        user = db.session.get(User, int(user_id))
        return user if user and user.is_active else None

    @login_manager.unauthorized_handler
    def unauthorized():
        # API calls get JSON; normal pages get a redirect to the login page
        if request.path.startswith("/api/"):
            return jsonify(error="Please log in."), 401
        flash("Please log in to continue.", "info")
        return redirect(url_for("auth.login", next=request.path))

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        if request.path.startswith("/api/"):
            return jsonify(error="Your session expired. Refresh the page and try again."), 400
        flash("Your session expired. Please try again.", "error")
        return redirect(url_for("auth.login"))

    register_error_handlers(app)

    from routes.auth import auth_bp
    from routes.dashboard import dashboard_bp
    from routes.transactions import transactions_bp
    from routes.budgets import budgets_bp
    from routes.goals import goals_bp
    from routes.admin import admin_bp
    from routes.subscriptions import subscriptions_bp
    from routes.analytics import analytics_bp
    from routes.settings import settings_bp
    from routes.reports import reports_bp
    app.register_blueprint(settings_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(subscriptions_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(admin_bp)

    @app.route("/")
    def home():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard.index"))
        return redirect(url_for("auth.login"))

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin(name, email, password):
        """Create an admin account: flask --app app create-admin"""
        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            click.echo("A user with that email already exists.")
            return
        if len(password) < 8:
            click.echo("Password must be at least 8 characters.")
            return
        admin = User(name=name.strip(), email=email, role="admin")
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo("Admin account created.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)