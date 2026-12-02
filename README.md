# FinSight: Advanced Personal Finance Analyzer

A web application that helps people record, understand and improve their personal finances.
MCA major project.

## Features

- Registration, login, logout, secure sessions, roles (user and admin)
- Transactions with categories, search, filters, sorting and paging
- Dashboard that opens with a plain-language verdict ("You are ₹17,500 ahead this month")
- Money-flow diagram showing where income went; click a flow to filter the transaction list
- "Needs attention" queue: overspending, categories that jumped, unusually large transactions
- Cash-flow chart, period switching, and an "Ask FinSight" bar that answers from the user's own numbers
- Light and dark theme, command palette (Cmd/Ctrl + K)
- Strict data isolation: a user can only ever see their own records

Planned: budgets and alerts, goals, subscriptions, analytics, expense forecasting,
reports and CSV import/export, admin panel.

## Tech stack

| Layer     | Technology                                |
| --------- | ----------------------------------------- |
| Frontend  | HTML5, CSS3, vanilla JavaScript, Chart.js |
| Backend   | Python, Flask, Flask-Login, Flask-WTF     |
| Database  | SQLite via SQLAlchemy (PostgreSQL-ready)  |
| Analytics | Pandas, NumPy                             |
| Tests     | pytest                                    |

## Getting started (macOS / Linux)

```bash
git clone <your-repository-url>
cd FinSight
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Open `.env` and set a long random `SECRET_KEY`. Generate one with:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Create the database and default categories, then start the app:

```bash
python create_db.py
python app.py
```

Open http://127.0.0.1:5000 and register an account.

Optional:

```bash
flask --app app create-admin    # create an admin account
```

## Running the tests

```bash
pytest -v
```

Tests use a temporary in-memory database and never touch your real data.

## Project structure

```
FinSight/
├── app.py              application factory, error handlers, CLI commands
├── config.py           settings read from .env
├── extensions.py       shared db, login manager, CSRF protection
├── create_db.py        creates tables and default categories
├── models/             User, Category, Transaction
├── routes/             auth, dashboard, transactions
├── services/           analytics (Pandas / NumPy)
├── templates/          Jinja2 HTML templates
├── static/             css and js
└── tests/              automated tests
```

## Security notes

- Passwords are stored only as salted hashes.
- All forms and API calls are protected by CSRF tokens.
- Every query is filtered by the logged-in user's ID.
- User-written text is escaped before it is shown on a page.
- Secrets live in `.env`, which is never committed.
- FinSight tracks finances only. It never stores card numbers, PINs or banking passwords.

## Limitations

Forecasts and unusual-spending flags (where shown) are estimates based on the user's own history.
They are not financial advice and not proof of fraud.
