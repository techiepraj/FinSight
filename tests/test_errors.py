def test_404_page_when_logged_out(client):
    r = client.get("/does-not-exist")
    assert r.status_code == 404
    assert b"Page not found" in r.data


def test_api_404_is_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404
    assert r.get_json()["error"] == "Page not found"


def test_405_page_inside_app_layout(client_a):
    r = client_a.get("/logout")
    assert r.status_code == 405
    assert b"Method not allowed" in r.data
    assert b"Dashboard" in r.data   # logged-in users still see the sidebar