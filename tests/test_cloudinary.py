import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import app


def test_cloudinary_status_reports_missing_public_settings(monkeypatch):
    monkeypatch.delenv("CLOUDINARY_CLOUD_NAME", raising=False)
    monkeypatch.delenv("CLOUDINARY_UPLOAD_PRESET", raising=False)
    response = TestClient(app).get("/api/storage/status")
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "cloudinary"
    assert data["configured"] is False
    assert data["private_credentials_required"] is False


def test_cloudinary_status_reports_public_settings(monkeypatch):
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "atdev-demo")
    monkeypatch.setenv("CLOUDINARY_UPLOAD_PRESET", "amazing_public")
    response = TestClient(app).get("/api/storage/status")
    assert response.status_code == 200
    data = response.json()
    assert data["configured"] is True
    assert data["upload_mode"] == "unsigned_public"


def test_public_config_exposes_only_cloudinary_public_values(monkeypatch):
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "atdev-demo")
    monkeypatch.setenv("CLOUDINARY_UPLOAD_PRESET", "amazing_public")
    response = TestClient(app).get("/api/config")
    assert response.status_code == 200
    data = response.json()
    assert data["cloudinary_cloud_name"] == "atdev-demo"
    assert data["cloudinary_upload_preset"] == "amazing_public"
    assert "CLOUDINARY_API_SECRET" not in data
