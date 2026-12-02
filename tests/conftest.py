import pytest
from flask import g

from app import create_app
from config import Config
from extensions import db
from models import User, Category

EXPENSE = ["Food", "Groceries", "Transportation", "Rent", "Utilities", "Shopping",
           "Entertainment", "Healthcare", "Education", "Travel", "Subscriptions",
           "Personal", "Other"]
INCOME = ["Salary", "Freelance", "Business", "Scholarship", "Investment Income", "Other"]

PASSWORD = "password123"


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"   # a temporary database, gone after each test
    WTF_CSRF_ENABLED = False


@pytest.fixture()
def app():
    app = create_app(TestingConfig)

    @app.before_request
    def _fresh_login_state():
        # The test keeps one app context open, so Flask-Login's per-request user cache
        # would leak between the separate "browsers". Clearing it makes every request
        # load its own user from its own cookie, like a real server does.
        g.pop("_login_user", None)

    with app.app_context():
        db.create_all()
        for name in EXPENSE:
            db.session.add(Category(name=name, type="expense", is_default=True))
        for name in INCOME:
            db.session.add(Category(name=name, type="income", is_default=True))
        db.session.commit()
        yield app
        db.session.remove()
        db.drop_all()

@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def make_user(app):
    def _make(email, name="Test User", role="user", active=True):
        user = User(name=name, email=email, role=role, is_active=active)
        user.set_password(PASSWORD)
        db.session.add(user)
        db.session.commit()
        return user
    return _make


@pytest.fixture()
def login():
    def _login(client, email):
        return client.post("/login", data={"email": email, "password": PASSWORD})
    return _login


@pytest.fixture()
def client_a(app, make_user, login):
    """A browser logged in as Alice."""
    make_user("a@example.com", name="Alice")
    c = app.test_client()
    login(c, "a@example.com")
    return c


@pytest.fixture()
def client_b(app, make_user, login):
    """A second, separate browser logged in as Bob."""
    make_user("b@example.com", name="Bob")
    c = app.test_client()
    login(c, "b@example.com")
    return c


@pytest.fixture()
def cat(app):
    """cat("Food") returns the id of a default category."""
    def _cat(name, kind="expense"):
        return Category.query.filter_by(name=name, type=kind, is_default=True).one().id
    return _cat