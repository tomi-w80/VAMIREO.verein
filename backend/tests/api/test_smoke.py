def test_health_live(client):
    assert client.get("/api/health/live").json() == {"status": "ok"}


def test_branding_returns_original_logo(client):
    from pathlib import Path

    data = client.get("/api/public/v1/branding").json()
    assert data["product_name"] == "VAMIREO.verein"
    assert data["logo_custom"] is False
    logo = client.get(data["logo_url"])
    assert logo.status_code == 200
    original = Path(__file__).resolve().parents[3] / "assets" / "branding" / "vamireo-verein-logo-original.webp"
    assert logo.content == original.read_bytes()


def test_admin_login_with_mfa(admin):
    assert "system.users.manage" in admin.me["permissions"]
    assert admin.me["has_business_role"] is False
