"""Flask dashboard and refresh orchestration."""
import logging
import os
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from sqlalchemy import select

from analytics import skill_gap, summarize
from db import Base, Job, JobSkill, make_engine, sessionmaker
from jobs import fetch_arbeitnow, fetch_greenhouse, fetch_remotive, scrape_jsonld
from alerts import notify_matches

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


def create_app(database_url=None):
    app = Flask(__name__)
    engine = make_engine(database_url)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    app.config.update(ENGINE=engine, SESSION=Session)

    @app.get("/")
    def index():
        with Session() as session:
            query = select(Job)
            search = request.args.get("q", "").strip()
            location = request.args.get("location", "").strip()
            remote = request.args.get("remote", "")
            since = request.args.get("since", "")
            if search:
                pattern = f"%{search}%"
                query = query.where(Job.title.ilike(pattern) | Job.company.ilike(pattern) | Job.description.ilike(pattern))
            if location: query = query.where(Job.location.ilike(f"%{location}%"))
            if remote == "1": query = query.where(Job.remote.is_(True))
            if since:
                try: query = query.where(Job.posted_at >= datetime.fromisoformat(since))
                except ValueError: pass
            jobs = list(session.scalars(query.order_by(Job.posted_at.desc().nullslast(), Job.id.desc()).limit(250)).unique().all())
            summary = summarize(session, jobs)
            my_skills = [s.strip() for s in os.getenv("MY_SKILLS", "Python,Flask,SQL,MySQL").split(",")]
            gap = skill_gap(session, my_skills, jobs)
            locations = session.scalars(select(Job.location).distinct().order_by(Job.location)).all()
            return render_template("index.html", jobs=jobs, summary=summary, gap=gap, my_skills=my_skills, locations=locations, filters={"q": search, "location": location, "remote": remote, "since": since})

    @app.get("/api/summary")
    def summary_api():
        with Session() as session:
            data = summarize(session)
            data["skills"] = [{"name": name, "count": count} for name, count in data["skills"]]
            data["locations"] = [{"name": name, "count": count} for name, count in data["locations"]]
            return jsonify(data)

    @app.post("/refresh")
    def refresh_route():
        result = refresh_jobs(Session)
        return jsonify(result), (200 if not result["errors"] else 207)

    return app


def refresh_jobs(Session):
    from db import save_jobs
    sources = {"arbeitnow": fetch_arbeitnow, "remotive": fetch_remotive}
    greenhouse = [x.strip() for x in os.getenv("GREENHOUSE_BOARDS", "").split(",") if x.strip()]
    jsonld_urls = [x.strip() for x in os.getenv("JOB_JSONLD_URLS", "").split(",") if x.strip()]
    if greenhouse: sources["greenhouse"] = lambda: fetch_greenhouse(greenhouse)
    if jsonld_urls:
        sources["jsonld"] = lambda: [item for url in jsonld_urls for item in scrape_jsonld(url)]
    gathered, errors = [], {}
    with ThreadPoolExecutor(max_workers=min(4, len(sources))) as pool:
        future_sources = {pool.submit(fn): name for name, fn in sources.items()}
        for future in as_completed(future_sources):
            name = future_sources[future]
            try:
                items = [item for item in future.result() if item]
                gathered.extend(items)
                log.info("Fetched %d listings from %s", len(items), name)
            except Exception as exc:
                errors[name] = str(exc); log.exception("Source %s failed", name)
    with Session() as session:
        known = set(session.execute(select(Job.source, Job.external_id)).all())
        fresh = [item for item in gathered if (item["source"], item["external_id"]) not in known]
        counts = save_jobs(session, gathered)
    skills = [s.strip() for s in os.getenv("MY_SKILLS", "Python,Flask,SQL,MySQL").split(",")]
    threshold = int(os.getenv("ALERT_MATCH_SCORE", "2"))
    # Cross-feed copies share a content fingerprint; alert at most once per refresh.
    fresh = list({item["content_hash"]: item for item in fresh}.values())
    try: alert_count = notify_matches(fresh, skills, threshold)
    except Exception as exc: errors["alerts"] = str(exc); alert_count = 0; log.exception("Alert delivery failed")
    return {"fetched": len(gathered), **counts, "alerts": alert_count, "errors": errors, "updated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z"}


def start_scheduler(app):
    from apscheduler.schedulers.background import BackgroundScheduler
    minutes = max(5, int(os.getenv("UPDATE_INTERVAL_MINUTES", "60")))
    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(lambda: refresh_jobs(app.config["SESSION"]), "interval", minutes=minutes, id="job-refresh", max_instances=1, coalesce=True)
    scheduler.start()
    return scheduler


app = create_app()

if __name__ == "__main__":
    if os.getenv("ENABLE_SCHEDULER", "0") == "1":
        # Disable Flask's reloader to prevent duplicate scheduler processes.
        refresh_jobs(app.config["SESSION"])
        start_scheduler(app)
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG", "0") == "1", use_reloader=False)
