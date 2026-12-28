# Tech Job Market Analyzer

A Flask application that collects live listings from public job APIs, normalizes and deduplicates them in MySQL, and turns the feed into a searchable market dashboard. SQLite is the default for a quick local run; the same SQLAlchemy models and `schema.sql` support MySQL.

## Features

- Fetches listings from Arbeitnow and Remotive public APIs, with timeouts and bounded retries for rate limits and transient errors.
- Optionally imports public Greenhouse JSON feeds and pages that expose `JobPosting` JSON-LD. The HTML importer checks `robots.txt`, uses a low request rate, and skips disallowed URLs.
- Normalizes descriptions, locations, salary ranges, and dates; upserts by source ID and uses a content fingerprint to catch cross-feed duplicates.
- Extracts a curated set of technical skills and provides skill demand, salary, location, and monthly trend summaries.
- Flask dashboard with charts, filters, text search, and a personal skill-gap comparison.
- Optional scheduled refresh and Telegram/email alerts, configured only through environment variables.
- Pytest coverage for normalization, deduplication, analytics, routes, and API error handling.

## Setup

Requires Python 3.10+. For MySQL, install MySQL 8+, create a database/user, then run `mysql -u root -p < schema.sql`. Copy `.env.example` to `.env`, set `DATABASE_URL` to `mysql+mysqlconnector://USER:PASSWORD@localhost:3306/job_analyzer`, and add any notification credentials you want. Do not commit `.env`.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

SQLite requires no server and is used when you leave the example URL unchanged. To enable background refresh, set `ENABLE_SCHEDULER=1`. The scheduler performs an update at startup and then follows `UPDATE_INTERVAL_MINUTES`. First run `python -m pytest -q`.

## Skill gap

Set `MY_SKILLS` as a comma-separated list of skills you already know, for example `MY_SKILLS=Python,Flask,SQL,MySQL,C++`. The dashboard compares this list with skills extracted from currently stored listings. This is a transparent keyword comparison, not an AI hiring score.

## Sample output

```text
Updated: 42 fetched, 37 new/changed, 5 duplicates, 0 source errors
Top skills: Python 24 | SQL 19 | AWS 15 | Docker 12
Median listed salary: USD 112,000
```

Live counts vary by source availability and time. Salary summaries only include listings with numeric salary data; missing compensation is not treated as zero. Public feeds can change, omit fields, or enforce rate limits, so the application reports per-source errors and continues with other feeds.
