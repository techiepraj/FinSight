from models import User


def register(client, **over):
    data = {"name": "New User", "email": "new@example.com",
            "password": "password123", "confirm_password": "password123"}
    data.update(over)
    return client.post("/register", data=data)


def test_register_success_and_password_is_hashed(client):
    r = register(client)
    assert r.status_code == 302
    user = User.query.filter_by(email="new@example.com").one()
    assert user.password_hash != "password123"
    assert user.password_hash.startswith(("scrypt", "pbkdf2"))
    assert user.role == "user"


def test_register_short_password_rejected(client):
    r = register(client, password="abc", confirm_password="abc")
    assert r.status_code == 200
    assert b"at least 8 characters" in r.data
    assert User.query.count() == 0


def test_register_password_mismatch(client):
    r = register(client, confirm_password="different123")
    assert b"Passwords do not match" in r.data
    assert User.query.count() == 0


def test_register_invalid_email(client):
    r = register(client, email="not-an-email")
    assert b"valid email" in r.data


def test_register_duplicate_email(client):
    register(client)
    r = register(client)
    assert b"already exists" in r.data
    assert User.query.count() == 1


def test_login_wrong_password(client, make_user):
    make_user("u@example.com")
    r = client.post("/login", data={"email": "u@example.com", "password": "wrong-password"})
    assert b"Invalid email or password" in r.data


def test_login_unknown_email_gives_same_message(client):
    r = client.post("/login", data={"email": "ghost@example.com", "password": "password123"})
    assert b"Invalid email or password" in r.data


def test_login_success_redirects_to_dashboard(client, make_user, login):
    make_user("u@example.com")
    r = login(client, "u@example.com")
    assert r.status_code == 302
    assert "/dashboard" in r.headers["Location"]


def test_deactivated_user_cannot_log_in(client, make_user, login):
    make_user("off@example.com", active=False)
    r = login(client, "off@example.com")
    assert r.status_code == 200
    assert b"deactivated" in r.data


def test_dashboard_requires_login(client):
    r = client.get("/dashboard")
    assert r.status_code == 302
    assert "/login" in r.headers["Location"]


def test_logged_in_user_is_redirected_away_from_login(client_a):
    r = client_a.get("/login")
    assert r.status_code == 302
    assert "/dashboard" in r.headers["Location"]


def test_logout_is_post_only_and_ends_session(client_a):
    assert client_a.get("/logout").status_code == 405
    assert client_a.post("/logout").status_code == 302
    r = client_a.get("/dashboard")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_login_does_not_redirect_to_other_sites(client, make_user):
    make_user("u@example.com")
    r = client.post("/login?next=//evil.example.com",
                    data={"email": "u@example.com", "password": "password123"})
    assert r.status_code == 302
    assert "evil.example.com" not in r.headers["Location"]


def test_admin_flag(make_user):
    assert make_user("admin@example.com", role="admin").is_admin() is True
    assert make_user("user@example.com").is_admin() is False


def test_auth_pages_use_the_new_design(client):
    login_page = client.get("/login")
    register_page = client.get("/register")
    assert login_page.status_code == 200 and b"Welcome back" in login_page.data
    assert register_page.status_code == 200 and b"Create your account" in register_page.data
    assert b"Know where every rupee goes" in login_page.data