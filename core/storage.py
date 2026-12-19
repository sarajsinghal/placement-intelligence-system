"""SQLite persistence layer for PlacementQ with safe migrations, backups, and FK enforcement."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS students (
    student_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT,
    specialization TEXT,
    graduation_pct REAL,
    pgdm_pct REAL,
    experience_years REAL,
    skills TEXT,
    profile_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS resumes (
    resume_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    filename TEXT,
    extracted_text TEXT,
    parsed_json TEXT DEFAULT '{}',
    used_ocr INTEGER DEFAULT 0,
    uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS companies (
    company_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    industry TEXT,
    sector TEXT,
    website TEXT,
    recruiter_name TEXT,
    recruiter_email TEXT,
    recruiter_phone TEXT,
    location TEXT,
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    company_id TEXT,
    company TEXT,
    title TEXT,
    jd_text TEXT,
    rules_json TEXT DEFAULT '{}',
    version INTEGER DEFAULT 1,
    ctc_lpa REAL,
    location TEXT,
    employment_type TEXT DEFAULT 'Full-time',
    application_deadline TEXT,
    status TEXT DEFAULT 'Active',
    FOREIGN KEY(company_id) REFERENCES companies(company_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS job_rule_versions (
    job_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    company TEXT,
    title TEXT,
    jd_text TEXT,
    rules_json TEXT DEFAULT '{}',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    actor TEXT,
    PRIMARY KEY(job_id, version),
    FOREIGN KEY(job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS applications (
    application_id TEXT PRIMARY KEY,
    student_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    job_version INTEGER DEFAULT 1,
    applied_at TEXT,
    stage TEXT DEFAULT 'Applied',
    non_application_reason TEXT,
    rejection_reason TEXT,
    UNIQUE(student_id, job_id),
    FOREIGN KEY(student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY(job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS stage_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    result TEXT,
    rejection_reason TEXT,
    occurred_at TEXT DEFAULT CURRENT_TIMESTAMP,
    actor TEXT,
    FOREIGN KEY(application_id) REFERENCES applications(application_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS offers (
    offer_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL UNIQUE,
    student_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    ctc_lpa REAL,
    offer_date TEXT,
    offer_deadline TEXT,
    acceptance_status TEXT DEFAULT 'Pending',
    joining_status TEXT DEFAULT 'Pending',
    notes TEXT,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(application_id) REFERENCES applications(application_id) ON DELETE CASCADE,
    FOREIGN KEY(student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY(job_id) REFERENCES jobs(job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recruitment_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_date TEXT NOT NULL,
    event_time TEXT,
    job_id TEXT,
    company TEXT,
    location_or_link TEXT,
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(job_id) REFERENCES jobs(job_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    faculty_id TEXT,
    date TEXT,
    rubric_json TEXT DEFAULT '{}',
    comments TEXT,
    FOREIGN KEY(student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT,
    action TEXT,
    entity TEXT,
    entity_id TEXT,
    details TEXT,
    occurred_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def _table_columns(con: sqlite3.Connection, table: str) -> set[str]:
    rows = con.execute(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def _existing_tables(con: sqlite3.Connection) -> set[str]:
    rows = con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {row[0] for row in rows}


def backup_database(path: str | Path, backup_dir: str | Path | None = None) -> Path | None:
    """Create a verified SQLite backup before schema changes when an existing DB file exists."""
    db_str = str(path)
    if db_str == ":memory:":
        return None
    src = Path(db_str)
    if not src.exists() or src.stat().st_size == 0:
        return None

    target_dir = Path(backup_dir) if backup_dir else src.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dst = target_dir / f"{src.name}.bak.{stamp}"
    counter = 1
    while dst.exists():
        dst = target_dir / f"{src.name}.bak.{stamp}_{counter}"
        counter += 1

    src_con = sqlite3.connect(str(src))
    dst_con = sqlite3.connect(str(dst))
    try:
        src_con.backup(dst_con)
        check = dst_con.execute("PRAGMA integrity_check").fetchone()
        if not check or str(check[0]).lower() != "ok":
            raise RuntimeError(f"Backup integrity check failed: {check}")
    finally:
        dst_con.close()
        src_con.close()
    return dst


def _needs_migration(con: sqlite3.Connection) -> bool:
    tables = _existing_tables(con)
    if not tables:
        return False
    expected_tables = {
        "students",
        "resumes",
        "companies",
        "jobs",
        "job_rule_versions",
        "applications",
        "stage_events",
        "offers",
        "recruitment_events",
        "feedback",
        "audit_log",
    }
    if not expected_tables.issubset(tables):
        return True
    if "jobs" in tables and not {"company_id", "ctc_lpa", "location", "employment_type", "application_deadline", "status"}.issubset(_table_columns(con, "jobs")):
        return True
    if "applications" in tables and not {"job_version", "rejection_reason"}.issubset(_table_columns(con, "applications")):
        return True
    if "stage_events" in tables and "rejection_reason" not in _table_columns(con, "stage_events"):
        return True
    if "audit_log" in tables and "details" not in _table_columns(con, "audit_log"):
        return True
    return False


def _migrate_existing_db(con: sqlite3.Connection) -> None:
    tables = _existing_tables(con)
    if "jobs" in tables:
        cols = _table_columns(con, "jobs")
        if "company_id" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN company_id TEXT")
        if "ctc_lpa" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN ctc_lpa REAL")
        if "location" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN location TEXT")
        if "employment_type" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN employment_type TEXT DEFAULT 'Full-time'")
        if "application_deadline" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN application_deadline TEXT")
        if "status" not in cols:
            con.execute("ALTER TABLE jobs ADD COLUMN status TEXT DEFAULT 'Active'")
    if "applications" in tables:
        cols = _table_columns(con, "applications")
        if "job_version" not in cols:
            con.execute("ALTER TABLE applications ADD COLUMN job_version INTEGER DEFAULT 1")
        if "rejection_reason" not in cols:
            con.execute("ALTER TABLE applications ADD COLUMN rejection_reason TEXT")
    if "stage_events" in tables:
        cols = _table_columns(con, "stage_events")
        if "rejection_reason" not in cols:
            con.execute("ALTER TABLE stage_events ADD COLUMN rejection_reason TEXT")
    if "audit_log" in tables:
        cols = _table_columns(con, "audit_log")
        if "details" not in cols:
            con.execute("ALTER TABLE audit_log ADD COLUMN details TEXT")


def _backfill_job_versions(con: sqlite3.Connection) -> None:
    """Ensure every existing job has a corresponding row in job_rule_versions."""
    jobs = con.execute("SELECT job_id, company, title, jd_text, rules_json, version FROM jobs").fetchall()
    for job in jobs:
        exists = con.execute(
            "SELECT 1 FROM job_rule_versions WHERE job_id=? AND version=?",
            (job["job_id"], job["version"] or 1),
        ).fetchone()
        if not exists:
            con.execute(
                """
                INSERT INTO job_rule_versions(job_id, version, company, title, jd_text, rules_json, actor)
                VALUES(?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["job_id"],
                    job["version"] or 1,
                    job["company"],
                    job["title"],
                    job["jd_text"],
                    job["rules_json"] or "{}",
                    "migration-backfill",
                ),
            )


def connect(path: str | Path = "placement.db", *, auto_backup: bool = True) -> sqlite3.Connection:
    """Open SQLite connection with FK enforcement, safe migrations, and optional pre-migration backup."""
    db_target = str(path)
    if db_target != ":memory:":
        Path(db_target).parent.mkdir(parents=True, exist_ok=True)
        if auto_backup and Path(db_target).exists() and Path(db_target).stat().st_size > 0:
            probe = sqlite3.connect(db_target)
            try:
                if _needs_migration(probe):
                    probe.close()
                    backup_database(db_target)
                else:
                    probe.close()
            except Exception:
                probe.close()
                raise

    con = sqlite3.connect(db_target, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON;")
    _migrate_existing_db(con)
    con.executescript(SCHEMA)
    _backfill_job_versions(con)
    con.commit()
    return con


def save_job_with_version(
    con: sqlite3.Connection,
    *,
    job_id: str,
    company: str,
    title: str,
    jd_text: str,
    rules: dict[str, Any],
    actor: str = "system",
    company_id: str | None = None,
    ctc_lpa: float | None = None,
    location: str = "",
    employment_type: str = "Full-time",
    application_deadline: str = "",
    status: str = "Active",
    commit: bool = True,
) -> int:
    """Create or update a job while preserving every historical rule version."""
    jid = job_id.strip()
    if not jid or not title.strip():
        raise ValueError("Job ID and role title are required.")

    old = con.execute("SELECT version FROM jobs WHERE job_id=?", (jid,)).fetchone()
    ver = (int(old["version"]) + 1) if old else 1
    rules_json = json.dumps(rules)
    clean_cid = company_id.strip() if company_id and company_id.strip() else None

    if old:
        con.execute(
            """
            UPDATE jobs
            SET company_id=?, company=?, title=?, jd_text=?, rules_json=?, version=?,
                ctc_lpa=?, location=?, employment_type=?, application_deadline=?, status=?
            WHERE job_id=?
            """,
            (
                clean_cid,
                company.strip(),
                title.strip(),
                jd_text,
                rules_json,
                ver,
                ctc_lpa,
                location.strip(),
                employment_type.strip() or "Full-time",
                application_deadline.strip() or None,
                status.strip() or "Active",
                jid,
            ),
        )
    else:
        con.execute(
            """
            INSERT INTO jobs(job_id, company_id, company, title, jd_text, rules_json, version,
                             ctc_lpa, location, employment_type, application_deadline, status)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                jid,
                clean_cid,
                company.strip(),
                title.strip(),
                jd_text,
                rules_json,
                ver,
                ctc_lpa,
                location.strip(),
                employment_type.strip() or "Full-time",
                application_deadline.strip() or None,
                status.strip() or "Active",
            ),
        )

    con.execute(
        """
        INSERT INTO job_rule_versions(job_id, version, company, title, jd_text, rules_json, actor)
        VALUES(?, ?, ?, ?, ?, ?, ?)
        """,
        (jid, ver, company.strip(), title.strip(), jd_text, rules_json, actor),
    )
    if commit:
        con.commit()
    return ver


def record_audit(
    con: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    entity: str,
    entity_id: str = "",
    details: str = "",
) -> None:
    """Write an audit event, joining an active business transaction when present."""
    own_transaction = not con.in_transaction
    con.execute(
        "INSERT INTO audit_log(actor, action, entity, entity_id, details) VALUES(?, ?, ?, ?, ?)",
        (actor, action, entity, str(entity_id), details),
    )
    if own_transaction:
        con.commit()


def check_integrity(con: sqlite3.Connection) -> dict[str, Any]:
    """Return SQLite integrity and foreign-key check status."""
    fk_enabled = bool(con.execute("PRAGMA foreign_keys").fetchone()[0])
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    fk_violations = con.execute("PRAGMA foreign_key_check").fetchall()
    return {
        "foreign_keys_enabled": fk_enabled,
        "integrity_check": integrity,
        "foreign_key_violations": len(fk_violations),
        "healthy": fk_enabled and str(integrity).lower() == "ok" and len(fk_violations) == 0,
    }
