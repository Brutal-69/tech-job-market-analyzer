"""Database models and idempotent job upserts."""
import os
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, delete, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


class Base(DeclarativeBase): pass


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(500))
    company: Mapped[str] = mapped_column(String(300))
    location: Mapped[str] = mapped_column(String(300), default="")
    remote: Mapped[bool] = mapped_column(Boolean, default=False)
    url: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    posted_at: Mapped[object | None] = mapped_column(DateTime, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    skills: Mapped[list["JobSkill"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_source_external"),)


class JobSkill(Base):
    __tablename__ = "job_skills"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    skill: Mapped[str] = mapped_column(String(80), index=True)
    job: Mapped[Job] = relationship(back_populates="skills")
    __table_args__ = (UniqueConstraint("job_id", "skill", name="uq_job_skill"),)


def make_engine(url=None):
    url = url or os.getenv("DATABASE_URL", "sqlite:///jobs.db")
    return create_engine(url, future=True, pool_pre_ping=True, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})


def save_jobs(session, records):
    inserted = updated = duplicates = 0
    for record in records:
        if not record: continue
        existing = session.scalar(select(Job).where(Job.source == record["source"], Job.external_id == record["external_id"]))
        if not existing:
            existing = session.scalar(select(Job).where(Job.content_hash == record["content_hash"]))
            if existing:
                duplicates += 1; continue
            existing = Job(**{k: v for k, v in record.items() if k != "skills"}); session.add(existing); session.flush(); inserted += 1
        else:
            for key, value in record.items():
                if key != "skills": setattr(existing, key, value)
            session.execute(delete(JobSkill).where(JobSkill.job_id == existing.id)); updated += 1
        for skill in record.get("skills", []): session.add(JobSkill(job_id=existing.id, skill=skill))
    session.commit()
    return {"inserted": inserted, "updated": updated, "duplicates": duplicates}
