"""Readable, deterministic market summaries."""
from collections import Counter
from sqlalchemy import select
from db import Job


def summarize(session, jobs=None):
    jobs = list(jobs if jobs is not None else session.scalars(select(Job)).all())
    counts = Counter(skill.skill for job in jobs for skill in job.skills)
    locations = Counter(job.location for job in jobs if job.location and job.location != "Not specified")
    salaries = sorted((job.salary_min + job.salary_max) / 2 if job.salary_min is not None and job.salary_max is not None else (job.salary_min if job.salary_min is not None else job.salary_max) for job in jobs if job.salary_min is not None or job.salary_max is not None)
    median = None if not salaries else (salaries[len(salaries)//2] if len(salaries) % 2 else (salaries[len(salaries)//2-1] + salaries[len(salaries)//2]) / 2)
    return {"job_count": len(jobs), "skills": counts.most_common(12), "locations": locations.most_common(10), "salary_median": median, "salary_count": len(salaries)}


def skill_gap(session, my_skills, jobs=None):
    jobs = list(jobs if jobs is not None else session.scalars(select(Job)).all())
    have = {s.strip().lower() for s in my_skills if s.strip()}
    counts = Counter(skill.skill for job in jobs for skill in job.skills)
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [{"skill": skill, "count": count, "known": skill.lower() in have} for skill, count in ranked]
