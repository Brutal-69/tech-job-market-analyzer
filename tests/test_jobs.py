import pytest
import requests
import jobs


def test_normalize_api_listing_and_skills():
    job = jobs.normalize({"id": 7, "title": "Python Engineer", "company_name": "Acme", "company": "Acme", "location": "Remote", "url": "https://example.test/7", "description": "Build Python and MySQL services", "salary_min": "90000", "salary_max": "120000", "created_at": "2026-01-02T12:00:00Z"}, "test")
    assert job["title"] == "Python Engineer"
    assert job["salary_min"] == 90000
    assert job["remote"] is True
    assert job["skills"] == ["mysql", "python"]


def test_normalize_public_feed_company_name_field():
    job = jobs.normalize({"id": 7, "title": "Python Engineer", "company_name": "Acme", "location": "Remote", "url": "https://example.test/7", "description": "Build Python services"}, "remotive")
    assert job["company"] == "Acme"
    assert job["external_id"] == "7"


def test_normalize_rejects_incomplete_record():
    assert jobs.normalize({"title": "No URL", "company": "Acme"}, "x") is None


def test_get_json_retries_rate_limit(monkeypatch):
    calls = []
    class Response:
        headers = {"Retry-After": "0"}
        def __init__(self, code): self.status_code = code
        def raise_for_status(self):
            if self.status_code >= 400: raise requests.HTTPError("bad")
        def json(self): return {"ok": True}
    class Session:
        def get(self, *args, **kwargs):
            calls.append(1); return Response(429 if len(calls) == 1 else 200)
    monkeypatch.setattr(jobs.time, "sleep", lambda _: None)
    assert jobs.get_json("https://test", Session())["ok"]
    assert len(calls) == 2


def test_get_json_reports_terminal_error(monkeypatch):
    class Session:
        def get(self, *args, **kwargs): raise requests.ConnectionError("offline")
    monkeypatch.setattr(jobs.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="offline"):
        jobs.get_json("https://test", Session(), attempts=2)
