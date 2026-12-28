from datetime import datetime
from sqlalchemy import select
from db import Job, JobSkill, save_jobs
from analytics import summarize, skill_gap


def record(external_id, title="Python developer", company="Acme", location="Remote", skills=None, salary=100000):
    return {"external_id": external_id, "source": "test", "title": title, "company": company, "location": location, "remote": True, "url": f"https://example.test/{external_id}", "description": "", "salary_min": salary, "salary_max": salary + 10000, "salary_currency": "USD", "posted_at": datetime(2026, 1, 1), "content_hash": f"hash-{external_id}", "skills": skills or ["python"]}


def test_dashboard_and_summary_route(client):
    assert client.get("/").status_code == 200
    result = client.get("/api/summary").get_json()
    assert result["job_count"] == 0


def test_search_filter_and_skill_analytics(app, client):
    Session = app.config["SESSION"]
    with Session() as session:
        save_jobs(session, [record("1", skills=["python", "mysql"]), record("2", title="C++ Platform Engineer", skills=["c++"])])
    assert b"Python developer" in client.get("/?q=python").data
    assert b"C++ Platform Engineer" not in client.get("/?q=python").data
    with Session() as session:
        summary = summarize(session)
        assert summary["job_count"] == 2
        assert summary["salary_median"] == 105000
        gap = skill_gap(session, ["python"])
        assert any(x["skill"] == "python" and x["known"] for x in gap)
        assert any(x["skill"] == "mysql" and not x["known"] for x in gap)


def test_deduplicates_same_source_and_cross_source(app):
    with app.config["SESSION"]() as session:
        result = save_jobs(session, [record("1"), record("1", title="Updated title"), {**record("different-id"), "source": "other", "content_hash": "hash-1"}])
        assert result["inserted"] == 1
        assert result["updated"] == 1
        assert result["duplicates"] == 1
        assert len(session.scalars(select(Job)).all()) == 1


def test_upsert_refreshes_existing_record(app):
    with app.config["SESSION"]() as session:
        save_jobs(session, [record("1")])
        result = save_jobs(session, [{**record("1", title="Senior Python developer", skills=["python", "aws"])}])
        job = session.scalar(select(Job).where(Job.external_id == "1"))
        assert result["updated"] == 1
        assert job.title == "Senior Python developer"
        assert {x.skill for x in job.skills} == {"python", "aws"}


def test_refresh_endpoint_survives_source_errors(monkeypatch, app, client):
    import app as module
    monkeypatch.setattr(module, "fetch_arbeitnow", lambda: (_ for _ in ()).throw(RuntimeError("offline")))
    monkeypatch.setattr(module, "fetch_remotive", lambda: [])
    response = client.post("/refresh")
    assert response.status_code == 207
    assert "arbeitnow" in response.get_json()["errors"]
