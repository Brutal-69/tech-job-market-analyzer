CREATE DATABASE IF NOT EXISTS job_analyzer CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE job_analyzer;

CREATE TABLE IF NOT EXISTS jobs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  external_id VARCHAR(255) NOT NULL,
  source VARCHAR(80) NOT NULL,
  title VARCHAR(500) NOT NULL,
  company VARCHAR(300) NOT NULL,
  location VARCHAR(300) NOT NULL DEFAULT '',
  remote BOOLEAN NOT NULL DEFAULT FALSE,
  url TEXT NOT NULL,
  description MEDIUMTEXT NOT NULL,
  salary_min DECIMAL(12,2) NULL,
  salary_max DECIMAL(12,2) NULL,
  salary_currency CHAR(3) NULL,
  posted_at DATETIME NULL,
  content_hash CHAR(64) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_source_external (source, external_id),
  KEY ix_jobs_posted (posted_at), KEY ix_jobs_location (location), KEY ix_jobs_company (company)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS job_skills (
  job_id BIGINT UNSIGNED NOT NULL,
  skill VARCHAR(80) NOT NULL,
  PRIMARY KEY(job_id, skill),
  CONSTRAINT fk_job_skills_job FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE,
  KEY ix_job_skills_skill(skill)
) ENGINE=InnoDB;
