import pytest

from app import web


@pytest.fixture
def built(monkeypatch, tmp_path):
    (tmp_path / "admin").mkdir()
    (tmp_path / "admin" / "index.html").write_text("<!doctype html><title>Admin</title>")
    monkeypatch.setattr(web, "DIST", tmp_path)


@pytest.mark.parametrize("path", ["/admin", "/admin/", "/admin/bookings", "/admin/a/b/c"])
def test_every_admin_address_opens_the_page(visitor, built, path):
    response = visitor.get(path)

    assert response.status_code == 200
    assert "<title>Admin</title>" in response.text
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-cache"


def test_missing_build_explains_what_to_do(visitor, monkeypatch, tmp_path):
    monkeypatch.setattr(web, "DIST", tmp_path)

    response = visitor.get("/admin")

    assert response.status_code == 503
    assert "npm run build" in response.text


def test_page_does_not_hide_missing_api_addresses(visitor):
    assert visitor.get("/api/v1/admin/nothing-here").status_code == 404
    assert visitor.get("/assets/missing.js").status_code == 404
