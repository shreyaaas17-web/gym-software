from fastapi.testclient import TestClient

from app.main import app


def test_security_headers_present_on_api_response():
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    csp = response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert "https://checkout.razorpay.com" in csp
    assert "https://api.razorpay.com" in csp
    assert "Content-Security-Policy-Report-Only" not in response.headers
