"""Health check: python check_setup.py"""
from pathlib import Path

ROOT = Path(__file__).parent
NEED = [
    "app.py", "config.py", "extensions.py",
    "models/__init__.py", "models/user.py", "models/category.py", "models/transaction.py",
    "models/budget.py", "models/goal.py", "models/subscription.py",
    "routes/auth.py", "routes/dashboard.py", "routes/transactions.py", "routes/budgets.py",
    "routes/goals.py", "routes/admin.py", "routes/subscriptions.py", "routes/analytics.py",
    "services/__init__.py", "services/analytics_service.py", "services/budget_service.py",
    "services/validators.py", "services/subscription_service.py", "services/forecast_service.py",
    "templates/base.html", "templates/_flash.html", "templates/login.html", "templates/register.html",
    "templates/dashboard.html", "templates/transactions.html", "templates/budgets.html",
    "templates/goals.html", "templates/subscriptions.html", "templates/analytics.html",
    "templates/admin.html", "templates/error.html", "templates/_error_body.html",
    "static/css/style.css", "static/js/app.js", "static/js/common.js", "static/js/dashboard.js",
    "static/js/transactions.js", "static/js/budgets.js", "static/js/goals.js",
    "static/js/subscriptions.js", "static/js/analytics.js", "static/js/admin.js",
]

missing = [p for p in NEED if not (ROOT / p).exists()]
print("MISSING FILES:" if missing else "All files are present.")
for p in missing:
    print("  -", p)

css_path = ROOT / "static/css/style.css"
css = css_path.read_text() if css_path.exists() else ""
for token in ["data-tip", ".bento", ".verdict", ".statbig", ".a12", "z-index: 30"]:
    if token not in css:
        print("style.css is missing:", token, "(re-paste the CSS from that step)")

try:
    from app import app
    from extensions import db
    from models import User, Category, Transaction, Budget, FinancialGoal, Subscription

    with app.app_context():
        print("\nDatabase tables:", ", ".join(sorted(db.metadata.tables)))
        for model in (User, Category, Transaction, Budget, FinancialGoal, Subscription):
            try:
                print(f"  {model.__tablename__:<16}{model.query.count()} rows")
            except Exception as e:
                print(f"  {model.__tablename__:<16}PROBLEM ({type(e).__name__}): run  python bootstrap.py")
        pages = sorted(r.rule for r in app.url_map.iter_rules() if not r.rule.startswith(("/static", "/api")))
        print("\nPages available:", ", ".join(pages))
except Exception:
    import traceback
    traceback.print_exc()
    print("\nThe app could not start. Paste the error above.")