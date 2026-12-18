from fastapi.testclient import TestClient

from app.main import app


def test_security_headers_present_on_api_response():
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy-Report-Only" in response.headers
