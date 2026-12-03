"""Makes the website complete in one command: tables, categories, accounts and demo data.

  python bootstrap.py                      create everything (safe to run again)
  python bootstrap.py --reset              wipe the demo data and rebuild it
  python bootstrap.py --email you@x.com    put the demo data into YOUR existing account

Logins it creates:
  demo@finsight.app   /  Demo@12345    normal user with 6 months of data
  admin@finsight.app  /  Admin@12345   admin
"""
import random
import sys
from datetime import date, timedelta
from decimal import Decimal

from app import app
from extensions import db
from models import User, Category, Transaction, Budget, FinancialGoal, Subscription

EXPENSE = ["Food", "Groceries", "Transportation", "Rent", "Utilities", "Shopping",
           "Entertainment", "Healthcare", "Education", "Travel", "Subscriptions",
           "Personal", "Other"]
INCOME = ["Salary", "Freelance", "Business", "Scholarship", "Investment Income", "Other"]

DEMO = ("Demo User", "demo@finsight.app", "Demo@12345", "user")
ADMIN = ("Admin", "admin@finsight.app", "Admin@12345", "admin")

TODAY = date.today()
random.seed(7)

# category: (min amount, max amount, transactions per month, payment methods)
SPEND = {
    "Food": (150, 650, 12, ["UPI", "Card", "Cash"]),
    "Groceries": (300, 1500, 4, ["UPI", "Card"]),
    "Transportation": (50, 500, 8, ["UPI", "Cash", "Card"]),
    "Entertainment": (200, 900, 3, ["UPI", "Card"]),
    "Shopping": (500, 3500, 2, ["Card", "UPI"]),
    "Healthcare": (200, 1500, 1, ["UPI", "Cash"]),
}
BUDGETS = {"Food": 6000, "Groceries": 5000, "Transportation": 3000, "Entertainment": 2000, "Shopping": 15000}


def month_start(back):
    index = TODAY.year * 12 + (TODAY.month - 1) - back
    return date(index // 12, index % 12 + 1, 1)


def ensure_categories():
    if Category.query.filter_by(is_default=True).count() == 0:
        for n in EXPENSE:
            db.session.add(Category(name=n, type="expense", is_default=True))
        for n in INCOME:
            db.session.add(Category(name=n, type="income", is_default=True))
        db.session.commit()
        print("Default categories added.")


def ensure_user(name, email, password, role):
    user = User.query.filter_by(email=email).first()
    if user is None:
        user = User(name=name, email=email, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        print(f"Created {role}: {email}")
    return user


def wipe(user):
    for model in (Transaction, Budget, FinancialGoal, Subscription):
        model.query.filter_by(user_id=user.id).delete()
    db.session.commit()


def build(user):
    cats = {(c.name, c.type): c.id for c in Category.query.filter_by(is_default=True)}

    def add(ms, day, kind, cat, title, amount, method):
        # in the current month, squeeze the days into "up to today" so the month is never empty
        last = TODAY.day if (ms.year, ms.month) == (TODAY.year, TODAY.month) else 28
        d = date(ms.year, ms.month, max(1, min(day, last)))
        db.session.add(Transaction(
            user_id=user.id, category_id=cats[(cat, kind)], type=kind, title=title,
            amount=Decimal(str(amount)), payment_method=method, date=d,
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
        for cat, (lo, hi, count, methods) in SPEND.items():
            for i in range(count):
                add(ms, random.randint(1, 28), "expense", cat, f"{cat} spend {i + 1}",
                    random.randint(lo, hi), random.choice(methods))
        if back == 0:   # one deliberately unusual purchase, for the "needs attention" demo
            add(ms, 28, "expense", "Shopping", "Phone purchase", 12500, "Card")

    for back in (0, 1):
        ms = month_start(back)
        for name, amount in BUDGETS.items():
            db.session.add(Budget(user_id=user.id, category_id=cats[(name, "expense")],
                                  amount=Decimal(amount), month=ms.month, year=ms.year))

    deadline = date(TODAY.year, 12, 31)
    if deadline <= TODAY:
        deadline = date(TODAY.year + 1, 12, 31)
    db.session.add(FinancialGoal(user_id=user.id, name="Buy a Laptop", target_amount=Decimal(80000),
                                 current_amount=Decimal(35000), deadline=deadline))

    sc = cats[("Subscriptions", "expense")]
    for name, amount, cycle, in_days in [("Netflix", 649, "monthly", 2), ("Spotify", 119, "monthly", 9),
                                         ("Cloud storage", 130, "monthly", 13), ("Gym membership", 6000, "yearly", 120)]:
        db.session.add(Subscription(user_id=user.id, name=name, amount=Decimal(amount), billing_cycle=cycle,
                                    next_payment_date=TODAY + timedelta(days=in_days), category_id=sc))
    db.session.commit()


def main():
    args = sys.argv[1:]
    with app.app_context():
        db.create_all()
        ensure_categories()
        ensure_user(*ADMIN)

        if "--email" in args:
            email = args[args.index("--email") + 1].strip().lower()
            target = User.query.filter_by(email=email).first()
            if target is None:
                print(f"No account with the email {email}. Register it in the browser first.")
                return
        else:
            target = ensure_user(*DEMO)

        if "--reset" in args:
            wipe(target)
        if Transaction.query.filter_by(user_id=target.id).count() > 0:
            print("This account already has data. Use --reset to rebuild it.")
        else:
            build(target)
            print(f"Demo data added to {target.email}.")

        print("\nLog in with:")
        print(f"  {target.email}" + ("   /   Demo@12345" if target.email == DEMO[1] else "   (your own password)"))
        print(f"  {ADMIN[1]}   /   {ADMIN[2]}   (admin)")


main()