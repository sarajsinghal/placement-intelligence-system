import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.importers import (
    import_applications_df,
    import_feedback_df,
    import_jobs_df,
    import_selection_results_df,
    import_students_df,
)
from core.storage import backup_database, check_integrity, connect, save_job_with_version


def test_storage_fk_and_integrity(tmp_path):
    db_file = tmp_path / "test.db"
    con = connect(db_file)
    status = check_integrity(con)
    assert status["healthy"] is True
    assert status["foreign_keys_enabled"] is True

    # Foreign key enforcement blocks orphan application
    try:
        con.execute(
            "INSERT INTO applications(application_id, student_id, job_id) VALUES('A1', 'NO_STU', 'NO_JOB')"
        )
        assert False, "Expected IntegrityError for missing FK"
    except sqlite3.IntegrityError:
        pass
    con.close()


def test_legacy_migration_creates_backup_and_preserves_data(tmp_path):
    db_file = tmp_path / "legacy.db"
    legacy_con = sqlite3.connect(db_file)
    legacy_con.executescript(
        """
        CREATE TABLE students (student_id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT, specialization TEXT, graduation_pct REAL, pgdm_pct REAL, experience_years REAL, skills TEXT, profile_json TEXT DEFAULT '{}');
        CREATE TABLE jobs (job_id TEXT PRIMARY KEY, company TEXT, title TEXT, jd_text TEXT, rules_json TEXT DEFAULT '{}', version INTEGER DEFAULT 1);
        CREATE TABLE applications (application_id TEXT PRIMARY KEY, student_id TEXT, job_id TEXT, applied_at TEXT, stage TEXT DEFAULT 'Applied', non_application_reason TEXT, UNIQUE(student_id,job_id));
        CREATE TABLE stage_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT, application_id TEXT NOT NULL, stage TEXT NOT NULL, result TEXT, occurred_at TEXT DEFAULT CURRENT_TIMESTAMP, actor TEXT);
        CREATE TABLE feedback (feedback_id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, faculty_id TEXT, date TEXT, rubric_json TEXT, comments TEXT);
        CREATE TABLE audit_log (audit_id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT, action TEXT, entity TEXT, entity_id TEXT, occurred_at TEXT DEFAULT CURRENT_TIMESTAMP);
        INSERT INTO students(student_id, name, specialization) VALUES('S1', 'Asha Rao', 'Finance');
        INSERT INTO jobs(job_id, company, title, rules_json, version) VALUES('J1', 'Acme', 'Analyst', '{"pgdm_min":60}', 1);
        INSERT INTO applications(application_id, student_id, job_id, stage) VALUES('APP1', 'S1', 'J1', 'GD');
        """
    )
    legacy_con.commit()
    legacy_con.close()

    con = connect(db_file, auto_backup=True)
    backups = list(tmp_path.glob("legacy.db.bak.*"))
    assert len(backups) == 1
    assert con.execute("SELECT name FROM students WHERE student_id='S1'").fetchone()[0] == "Asha Rao"
    assert con.execute("SELECT COUNT(*) FROM job_rule_versions WHERE job_id='J1' AND version=1").fetchone()[0] == 1
    assert check_integrity(con)["healthy"] is True
    con.close()


def test_job_rule_version_history_preserved(tmp_path):
    con = connect(tmp_path / "versions.db")
    v1 = save_job_with_version(
        con,
        job_id="J-100",
        company="FinCorp",
        title="Associate",
        jd_text="v1 text",
        rules={"pgdm_min": 60.0},
        actor="Admin",
    )
    v2 = save_job_with_version(
        con,
        job_id="J-100",
        company="FinCorp",
        title="Senior Associate",
        jd_text="v2 text",
        rules={"pgdm_min": 65.0},
        actor="Admin",
    )
    assert v1 == 1 and v2 == 2
    versions = con.execute(
        "SELECT version, title, rules_json FROM job_rule_versions WHERE job_id='J-100' ORDER BY version"
    ).fetchall()
    assert len(versions) == 2
    assert versions[0]["title"] == "Associate"
    assert versions[1]["title"] == "Senior Associate"
    con.close()


def test_record_audit_joins_and_rolls_back_with_business_transaction(tmp_path):
    con = connect(tmp_path / "audit_tx.db")

    with con:
        con.execute("INSERT INTO students(student_id, name) VALUES('S1', 'Asha')")
        from core.storage import record_audit

        record_audit(con, actor="tester", action="create", entity="student", entity_id="S1")
    assert con.execute("SELECT COUNT(*) FROM audit_log WHERE entity_id='S1'").fetchone()[0] == 1

    with pytest.raises(RuntimeError, match="force rollback"):
        with con:
            con.execute("INSERT INTO students(student_id, name) VALUES('S2', 'Ravi')")
            record_audit(con, actor="tester", action="create", entity="student", entity_id="S2")
            raise RuntimeError("force rollback")

    assert con.execute("SELECT COUNT(*) FROM students WHERE student_id='S2'").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM audit_log WHERE entity_id='S2'").fetchone()[0] == 0
    con.close()


def test_job_import_rolls_back_all_rows_on_mid_batch_failure(tmp_path):
    con = connect(tmp_path / "job_batch.db")
    con.execute(
        """
        CREATE TRIGGER reject_second_job BEFORE INSERT ON jobs
        WHEN NEW.job_id='J2'
        BEGIN SELECT RAISE(ABORT, 'forced mid-batch failure'); END;
        """
    )

    result = import_jobs_df(
        con,
        pd.DataFrame(
            [
                {"job_id": "J1", "title": "Analyst"},
                {"job_id": "J2", "title": "Associate"},
                {"job_id": "J3", "title": "Manager"},
            ]
        ),
        actor="tester",
    )

    assert result["imported"] == 0
    assert result["skipped"] == 3
    assert any("rolled back" in message and "forced mid-batch failure" in message for message in result["errors"])
    assert con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM job_rule_versions").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM audit_log WHERE entity='jobs'").fetchone()[0] == 0
    con.close()


def test_import_batch_rolls_back_when_audit_write_fails(tmp_path):
    con = connect(tmp_path / "audit_failure.db")
    con.execute(
        """
        CREATE TRIGGER reject_audit BEFORE INSERT ON audit_log
        BEGIN SELECT RAISE(ABORT, 'forced audit failure'); END;
        """
    )

    result = import_students_df(
        con,
        pd.DataFrame([{"student_id": "S1", "name": "Asha"}]),
        actor="tester",
    )

    assert result["imported"] == 0
    assert any("rolled back" in message and "forced audit failure" in message for message in result["errors"])
    assert con.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 0
    con.close()


def test_application_import_rolls_back_if_stage_event_batch_fails(tmp_path):
    con = connect(tmp_path / "application_batch.db")
    with con:
        con.execute("INSERT INTO students(student_id, name) VALUES('S1', 'Asha')")
        con.execute("INSERT INTO students(student_id, name) VALUES('S2', 'Ravi')")
        save_job_with_version(con, job_id="J1", company="", title="Analyst", jd_text="", rules={})
    con.execute(
        """
        CREATE TRIGGER reject_second_stage BEFORE INSERT ON stage_events
        WHEN NEW.application_id='A2'
        BEGIN SELECT RAISE(ABORT, 'forced stage-event failure'); END;
        """
    )

    result = import_applications_df(
        con,
        pd.DataFrame(
            [
                {"application_id": "A1", "student_id": "S1", "job_id": "J1"},
                {"application_id": "A2", "student_id": "S2", "job_id": "J1"},
            ]
        ),
        actor="tester",
    )

    assert result["imported"] == 0
    assert any("rolled back" in message for message in result["errors"])
    assert con.execute("SELECT COUNT(*) FROM applications").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM stage_events").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM audit_log WHERE entity='applications'").fetchone()[0] == 0
    con.close()


def test_application_keeps_historical_job_rule_version(tmp_path):
    import json

    from core.engine import assess_eligibility

    con = connect(tmp_path / "historical_eligibility.db")
    with con:
        con.execute(
            "INSERT INTO students(student_id, name, pgdm_pct) VALUES('S1', 'Asha', 65)"
        )
        old_version = save_job_with_version(
            con,
            job_id="J1",
            company="Acme",
            title="Analyst",
            jd_text="",
            rules={"pgdm_min": 60},
        )
        con.execute(
            "INSERT INTO applications(application_id, student_id, job_id, job_version) VALUES('A1', 'S1', 'J1', ?)",
            (old_version,),
        )
    save_job_with_version(
        con,
        job_id="J1",
        company="Acme",
        title="Analyst",
        jd_text="Updated JD",
        rules={"pgdm_min": 70},
    )

    app_version = con.execute(
        "SELECT job_version FROM applications WHERE application_id='A1'"
    ).fetchone()[0]
    historical_rules = json.loads(
        con.execute(
            "SELECT rules_json FROM job_rule_versions WHERE job_id='J1' AND version=?",
            (app_version,),
        ).fetchone()[0]
    )
    current_rules = json.loads(
        con.execute("SELECT rules_json FROM jobs WHERE job_id='J1'").fetchone()[0]
    )
    student = dict(con.execute("SELECT * FROM students WHERE student_id='S1'").fetchone())
    assert app_version == old_version == 1
    assert assess_eligibility(student, historical_rules)["classification"] == "eligible"
    assert assess_eligibility(student, current_rules)["classification"] == "ineligible"
    con.close()


def test_importers_nan_validation_and_workflows(tmp_path):
    con = connect(tmp_path / "imports.db")

    # Students with NaN skills and invalid row
    stu_df = pd.DataFrame(
        [
            {"student_id": "S1", "name": "Ravi", "specialization": "Finance", "graduation_pct": 72, "pgdm_pct": 68, "experience_years": 1, "skills": float("nan")},
            {"student_id": "S2", "name": "Meera", "specialization": "Marketing", "graduation_pct": 120, "pgdm_pct": 70, "experience_years": 0, "skills": "Excel"},
        ]
    )
    res_stu = import_students_df(con, stu_df, actor="tester")
    assert res_stu["imported"] == 1
    assert res_stu["skipped"] == 1
    saved_skills = con.execute("SELECT skills FROM students WHERE student_id='S1'").fetchone()[0]
    assert saved_skills == ""  # Never 'nan'

    # Jobs
    job_df = pd.DataFrame([{"job_id": "J1", "company": "Acme", "title": "Analyst", "pgdm_min": 60}])
    assert import_jobs_df(con, job_df, actor="tester")["imported"] == 1

    # Applications (1 valid, 1 unknown student, 1 duplicate)
    app_df = pd.DataFrame(
        [
            {"application_id": "A1", "student_id": "S1", "job_id": "J1", "stage": "Applied"},
            {"application_id": "A2", "student_id": "S999", "job_id": "J1", "stage": "Applied"},
            {"application_id": "A3", "student_id": "S1", "job_id": "J1", "stage": "Applied"},
        ]
    )
    res_app = import_applications_df(con, app_df, actor="tester")
    assert res_app["imported"] == 1
    assert res_app["skipped"] == 2

    # Selection results
    sel_df = pd.DataFrame(
        [
            {"application_id": "A1", "stage": "Rejected", "result": "Panel rejected", "rejection_reason": "Communication / Soft Skills"},
        ]
    )
    res_sel = import_selection_results_df(con, sel_df, actor="tester")
    assert res_sel["imported"] == 1
    row = con.execute("SELECT stage, rejection_reason FROM applications WHERE application_id='A1'").fetchone()
    assert row["stage"] == "Rejected" and row["rejection_reason"] == "Communication / Soft Skills"

    # Faculty feedback
    fb_df = pd.DataFrame(
        [
            {"student_id": "S1", "faculty_id": "F1", "date": "2026-10-01", "communication": 4.5, "teamwork": 4.0, "comments": "Strong"},
            {"student_id": "S1", "faculty_id": "F2", "date": "2026-10-02", "communication": 9.0, "teamwork": 4.0, "comments": "Invalid score"},
        ]
    )
    res_fb = import_feedback_df(con, fb_df, actor="tester")
    assert res_fb["imported"] == 1
    assert res_fb["skipped"] == 1
    con.close()
