"""Fill an account with demo data: 6 months of transactions, budgets and a goal.

  python seed_demo.py you@example.com            add demo data
  python seed_demo.py you@example.com --clear    remove it again
"""
import random
import sys
from datetime import date
from decimal import Decimal

from app import app
from extensions import db
from models import User, Category, Transaction, Budget, FinancialGoal

TODAY = date.today()
random.seed(7)
GOAL_NAME = "Buy a Laptop"

# category: (min, max, how many per month, payment methods)
EXPENSES = {
    "Food": (150, 650, 12, ["UPI", "Card", "Cash"]),
    "Groceries": (300, 1500, 4, ["UPI", "Card"]),
    "Transportation": (50, 500, 8, ["UPI", "Cash", "Card"]),
    "Entertainment": (200, 900, 3, ["UPI", "Card"]),
    "Shopping": (500, 3500, 2, ["Card", "UPI"]),
    "Healthcare": (200, 1500, 1, ["UPI", "Cash"]),
}
BUDGETS = {"Food": 6000, "Groceries": 5000, "Transportation": 3000, "Entertainment": 2000, "Shopping": 8000}


def month_start(back):
    index = TODAY.year * 12 + (TODAY.month - 1) - back
    return date(index // 12, index % 12 + 1, 1)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    email = sys.argv[1].strip().lower()

    with app.app_context():
        user = User.query.filter_by(email=email).first()
        if user is None:
            print("No user with that email. Register first.")
            return
        cats = {(c.name, c.type): c.id for c in Category.query.filter_by(is_default=True)}

        if "--clear" in sys.argv:
            n = Transaction.query.filter_by(user_id=user.id, notes="demo").delete()
            for back in (0, 1):
                ms = month_start(back)
                Budget.query.filter_by(user_id=user.id, month=ms.month, year=ms.year).delete()
            FinancialGoal.query.filter_by(user_id=user.id, name=GOAL_NAME).delete()
            db.session.commit()
            print(f"Removed {n} demo transactions, the demo budgets and the demo goal.")
            return

        def add(ms, day, kind, cat, title, amount, method):
            d = date(ms.year, ms.month, min(day, 28))
            if d > TODAY:
                return
            db.session.add(Transaction(
                user_id=user.id, category_id=cats[(cat, kind)], type=kind, title=title,
                amount=Decimal(str(amount)), payment_method=method, date=d, notes="demo",
            ))

        for back in range(5, -1, -1):
            ms = month_start(back)
            add(ms, 1, "income", "Salary", "Monthly salary", 50000, "Bank Transfer")
            if back in (4, 2):
                add(ms, 20, "income", "Freelance", "Freelance project", random.randint(8000, 15000), "UPI")
            add(ms, 5, "expense", "Rent", "House rent", 12000, "Bank Transfer")
            add(ms, 8, "expense", "Utilities", "Electricity and internet", random.randint(900, 1800), "UPI")
            add(ms, 10, "expense", "Subscriptions", "Netflix", 649, "Card")
            add(ms, 12, "expense", "Subscriptions", "Spotify", 119, "Card")
            for cat, (lo, hi, count, methods) in EXPENSES.items():
                for _ in range(count):
                    add(ms, random.randint(1, 28), "expense", cat, f"{cat} spend",
                        random.randint(lo, hi), random.choice(methods))
            if back == 0:   # one deliberately unusual purchase this month, for the "needs attention" demo
                add(ms, TODAY.day, "expense", "Shopping", "Phone purchase", 12500, "Card")

        # budgets for this month and last month, so the Budgets page has something to show
        for back in (0, 1):
            ms = month_start(back)
            for name, amount in BUDGETS.items():
                if not Budget.query.filter_by(user_id=user.id, category_id=cats[(name, "expense")],
                                              month=ms.month, year=ms.year).first():
                    db.session.add(Budget(user_id=user.id, category_id=cats[(name, "expense")],
                                          amount=Decimal(amount), month=ms.month, year=ms.year))

        if not FinancialGoal.query.filter_by(user_id=user.id, name=GOAL_NAME).first():
            db.session.add(FinancialGoal(user_id=user.id, name=GOAL_NAME, target_amount=Decimal(80000),
                                         current_amount=Decimal(35000), deadline=date(TODAY.year, 12, 31)))
        db.session.commit()
        print("Demo data added. Run with --clear to remove it.")


main()