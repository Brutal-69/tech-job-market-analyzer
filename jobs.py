"""Job source adapters and listing normalization."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)
SKILLS = ["python", "c++", "java", "javascript", "typescript", "flask", "django", "fastapi", "sql", "mysql", "postgresql", "mongodb", "redis", "aws", "azure", "gcp", "docker", "kubernetes", "linux", "git", "pandas", "scikit-learn", "machine learning", "data analysis", "react", "node.js", "go", "rust", "terraform", "spark"]
HEADERS = {"User-Agent": "TechJobMarketAnalyzer/1.0 (personal research; respectful public feed client)"}


def clean_text(value):
    if not value:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(str(value), "html.parser").get_text(" ", strip=True)).strip()


def parse_date(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except (ValueError, TypeError):
        return None


def extract_skills(description):
    text = clean_text(description).lower()
    return sorted(skill for skill in SKILLS if re.search(r"(?<![\w+#.])" + re.escape(skill) + r"(?![\w+#.])", text))


def normalize(raw, source):
    """Convert API/JSON-LD records to a single stable shape."""
    title = clean_text(raw.get("title") or raw.get("position") or raw.get("name"))
    company_data = raw.get("company") or raw.get("company_name") or raw.get("hiringOrganization") or ""
    company = clean_text(company_data.get("name") if isinstance(company_data, dict) else company_data)
    location_data = raw.get("location") or raw.get("candidate_required_location") or ""
    if isinstance(location_data, dict):
        addr = location_data.get("address") or location_data
        location = ", ".join(filter(None, [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]))
    elif isinstance(location_data, list):
        location = ", ".join(clean_text(x.get("address", x).get("addressLocality", "Remote")) if isinstance(x, dict) else clean_text(x) for x in location_data)
    else:
        location = clean_text(location_data)
    description = clean_text(raw.get("description"))
    url = clean_text(raw.get("url") or raw.get("redirect_url") or raw.get("apply_url"))
    external_id = clean_text(raw.get("id") or raw.get("guid") or url)
    if not title or not company or not url or not external_id:
        return None
    remote = bool(raw.get("remote") or raw.get("remote_allowed") or re.search(r"\b(remote|worldwide)\b", location, re.I))
    lo, hi, currency = raw.get("salary_min"), raw.get("salary_max"), raw.get("salary_currency")
    salary = raw.get("salary") or raw.get("baseSalary")
    if isinstance(salary, dict):
        currency = currency or salary.get("currency")
        val = salary.get("value", {})
        if isinstance(val, dict):
            lo = val.get("minValue", val.get("value", lo)); hi = val.get("maxValue", val.get("value", hi))
        elif isinstance(val, (int, float)):
            lo = hi = val
    try:
        lo = float(lo) if lo is not None else None
        hi = float(hi) if hi is not None else None
    except (ValueError, TypeError):
        lo = hi = None
    posted = raw.get("created_at") or raw.get("publication_date") or raw.get("datePosted") or raw.get("published")
    fingerprint = hashlib.sha256("|".join([title.lower(), company.lower(), location.lower(), url.lower()]).encode()).hexdigest()
    return {"external_id": external_id, "source": source, "title": title, "company": company, "location": location or "Not specified", "remote": remote, "url": url, "description": description, "salary_min": lo, "salary_max": hi, "salary_currency": currency, "posted_at": parse_date(posted), "content_hash": fingerprint, "skills": extract_skills(description)}


def get_json(url, session=requests, attempts=3):
    """GET JSON with timeout, Retry-After support, and a small retry budget."""
    last = None
    for attempt in range(attempts):
        try:
            response = session.get(url, headers=HEADERS, timeout=15)
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = min(max(float(retry_after), 0), 8) if retry_after else min(2 ** attempt, 8)
                except ValueError:  # Retry-After can also be an HTTP date.
                    delay = min(2 ** attempt, 8)
                time.sleep(delay)
                last = requests.HTTPError(f"HTTP {response.status_code}", response=response)
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(min(2 ** attempt, 4))
    raise RuntimeError(f"Could not fetch {url}: {last}")


def fetch_arbeitnow(session=requests):
    data = get_json("https://www.arbeitnow.com/api/job-board-api", session=session)
    return [normalize(x, "arbeitnow") for x in data.get("data", [])]


def fetch_remotive(session=requests):
    data = get_json("https://remotive.com/api/remote-jobs", session=session)
    return [normalize(x, "remotive") for x in data.get("jobs", [])]


def fetch_greenhouse(slugs, session=requests):
    out = []
    for slug in slugs:
        slug = slug.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
            log.warning("Skipping invalid Greenhouse board slug %r", slug); continue
        data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true", session=session)
        for job in data.get("jobs", []):
            item = dict(job); item["company"] = slug; item["description"] = item.get("content", "")
            loc = item.get("location", {}); item["location"] = loc.get("name", "") if isinstance(loc, dict) else loc
            out.append(normalize(item, f"greenhouse:{slug}"))
    return out


def _robots_allows(url, session=requests):
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        from urllib.robotparser import RobotFileParser
        response = session.get(robots_url, headers=HEADERS, timeout=10)
        if response.status_code == 404:
            return True
        response.raise_for_status()
        parser = RobotFileParser(); parser.set_url(robots_url); parser.parse(response.text.splitlines())
        return parser.can_fetch(HEADERS["User-Agent"], url)
    except requests.RequestException as exc:
        log.warning("Could not check robots.txt for %s: %s; skipping page", url, exc)
        return False


def scrape_jsonld(url, session=requests):
    """Read only public JobPosting JSON-LD and only when robots.txt permits it."""
    if not _robots_allows(url, session):
        return []
    response = session.get(url, headers=HEADERS, timeout=15); response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser"); results = []
    def walk(obj):
        if isinstance(obj, list):
            for value in obj: walk(value)
        elif isinstance(obj, dict):
            kind = obj.get("@type", [])
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                results.append(normalize(obj, "jsonld:" + urlparse(url).netloc))
            for value in obj.values(): walk(value)
    for tag in soup.select('script[type="application/ld+json"]'):
        try: walk(json.loads(tag.string or tag.get_text()))
        except (ValueError, TypeError): log.warning("Malformed JSON-LD skipped on %s", url)
    time.sleep(1)
    return results
