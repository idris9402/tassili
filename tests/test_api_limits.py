from fastapi.testclient import TestClient


def test_api_rejects_oversized_body(monkeypatch):
    import tassili.api as api
    monkeypatch.setattr(api, "MAX_BODY_SIZE", 32)
    client = TestClient(api.app)
    response = client.post("/v1/auth/login", json={"email": "a@example.com", "password": "x" * 100})
    assert response.status_code == 413


def test_api_rejects_malformed_content_length(monkeypatch):
    import tassili.api as api
    monkeypatch.setattr(api, "MAX_BODY_SIZE", 1024)
    client = TestClient(api.app)
    response = client.post("/v1/auth/login", content=b"{}", headers={"Content-Length": "not-a-number"})
    assert response.status_code == 400
