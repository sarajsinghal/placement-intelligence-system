import json
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ui_helpers import _cached_connection, to_xlsx_bytes
from core.demo_data import populate_synthetic_db
from core.engine import (
    OFFER_STAGES,
    assess_eligibility,
    descriptive_root_causes,
    funnel_summary,
    skill_match,
    stage_conversion_analytics,
    student_feedback_summary,
)
from core.importers import import_applications_df, import_students_df
from core.resume_parser import extract_resume_fields
from core.storage import backup_database, check_integrity, connect, record_audit


def test_synthetic_dataset_integrity_and_counts(tmp_path):
    db_path = tmp_path / "demo.db"
    counts = populate_synthetic_db(db_path, seed=42)

    assert counts["students"] == 100
    assert counts["companies"] == 10
    assert counts["jobs"] == 20
    assert counts["applications"] >= 100
    assert counts["offers"] > 0
    assert counts["feedback"] >= 100

    con = connect(db_path, auto_backup=False)
    assert check_integrity(con)["healthy"] is True

    # Verify all applications reference valid students and jobs, and unique-student count
    orphan_apps = con.execute(
        """
        SELECT COUNT(*) FROM applications a
        LEFT JOIN students s ON a.student_id = s.student_id
        LEFT JOIN jobs j ON a.job_id = j.job_id
        WHERE s.student_id IS NULL OR j.job_id IS NULL
        """
    ).fetchone()[0]
    assert orphan_apps == 0

    placed_unique = con.execute(
        "SELECT COUNT(DISTINCT student_id) FROM applications WHERE LOWER(stage) IN ('offer', 'accepted')"
    ).fetchone()[0]
    assert 0 < placed_unique <= 100
    con.close()


def test_complete_recruitment_lifecycle_and_duplicate_protection(tmp_path):
    db_path = tmp_path / "lifecycle.db"
    populate_synthetic_db(db_path, seed=42)
    con = connect(db_path, auto_backup=False)

    # 1. Student registration via importer
    stu_df = pd.DataFrame(
        [
            {
                "student_id": "STU-999",
                "name": "Kavita Krishnan",
                "email": "kavita@pgdm-demo.edu",
                "specialization": "Finance",
                "graduation_pct": 81.0,
                "pgdm_pct": 78.5,
                "experience_years": 2.0,
                "skills": "Excel, Financial Modeling",
            }
        ]
    )
    res_stu = import_students_df(con, stu_df, actor="lifecycle-test")
    assert res_stu["imported"] == 1

    # 2. Resume upload & structured extraction + linkage
    resume_text = "Kavita Krishnan\nkavita@pgdm-demo.edu\nSpecialization: Finance\nSkills: SQL, Power BI, Financial Modeling"
    parsed = extract_resume_fields(resume_text)
    assert parsed["fields"]["specialization"] == "Finance"
    with con:
        con.execute(
            "INSERT INTO resumes(student_id, filename, extracted_text, parsed_json, used_ocr) VALUES(?, ?, ?, ?, 0)",
            ("STU-999", "kavita_cv.pdf", resume_text, json.dumps(parsed["fields"])),
        )

    # 3. Job eligibility & resume-aware skill matching against JOB-001 (Finance)
    stu_row = dict(con.execute("SELECT * FROM students WHERE student_id='STU-999'").fetchone())
    job_row = dict(con.execute("SELECT * FROM jobs WHERE job_id='JOB-001'").fetchone())
    rules = json.loads(job_row["rules_json"])
    elig = assess_eligibility(stu_row, rules)
    assert elig["classification"] == "eligible"

    match = skill_match(stu_row["skills"], rules["preferred_skills"], resume_text=resume_text)
    assert "sql" in match["matched_from_resume"]
    assert match["score_pct"] == 100

    # 4. Application -> Shortlisted -> Group Discussion -> Personal Interview -> Offer -> Accepted
    app_df = pd.DataFrame([{"application_id": "APP-LIFE-1", "student_id": "STU-999", "job_id": "JOB-001", "stage": "Nominated"}])
    assert import_applications_df(con, app_df, actor="lifecycle-test")["imported"] == 1

    # Duplicate nomination rejected
    dup_df = pd.DataFrame([{"application_id": "APP-LIFE-DUP", "student_id": "STU-999", "job_id": "JOB-001", "stage": "Applied"}])
    dup_res = import_applications_df(con, dup_df, actor="lifecycle-test")
    assert dup_res["imported"] == 0 and dup_res["skipped"] == 1

    for stg in ["Applied", "Shortlisted", "Group Discussion", "Personal Interview", "Offer", "Accepted"]:
        with con:
            con.execute("INSERT INTO stage_events(application_id, stage, result, actor) VALUES(?, ?, ?, ?)", ("APP-LIFE-1", stg, "Passed", "lifecycle-test"))
            con.execute("UPDATE applications SET stage=? WHERE application_id=?", (stg, "APP-LIFE-1"))

    with con:
        con.execute(
            "INSERT INTO offers(offer_id, application_id, student_id, job_id, ctc_lpa, offer_date, acceptance_status, joining_status) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
            ("OFF-LIFE-1", "APP-LIFE-1", "STU-999", "JOB-001", job_row["ctc_lpa"], "2026-12-19", "Accepted", "Confirmed"),
        )
    record_audit(con, actor="lifecycle-test", action="accept-offer", entity="offers", entity_id="OFF-LIFE-1")

    # 5. Analytics, backup & export verification
    apps = [dict(r) for r in con.execute("SELECT * FROM applications").fetchall()]
    events = [dict(r) for r in con.execute("SELECT * FROM stage_events ORDER BY occurred_at, event_id").fetchall()]
    fb = [dict(r) for r in con.execute("SELECT * FROM feedback").fetchall()]

    summary = funnel_summary(apps, events)
    assert summary["offers"] >= 1 and summary["accepted"] >= 1
    conv = stage_conversion_analytics(apps, events)
    assert len(conv) == 8
    fb_sum = student_feedback_summary(fb)
    assert len(fb_sum) == 100

    bak = backup_database(db_path)
    assert bak is not None and bak.exists()

    xlsx = to_xlsx_bytes(pd.DataFrame(apps[:10]), "Applications")
    assert xlsx[:2] == b"PK"

    audits = con.execute("SELECT COUNT(*) FROM audit_log WHERE actor='lifecycle-test'").fetchone()[0]
    assert audits >= 3
    con.close()


def test_all_9_pages_with_100_student_synthetic_db(tmp_path, monkeypatch):
    db_path = tmp_path / "ui_100.db"
    populate_synthetic_db(db_path, seed=42)
    monkeypatch.setenv("PLACEMENTQ_DB_PATH", str(db_path))
    _cached_connection.clear()

    app_main = str(ROOT / "app" / "main.py")
    at = AppTest.from_file(app_main, default_timeout=20).run()
    assert not at.exception

    for page_rel in [
        "app_pages/calendar_events.py",
        "app_pages/students_resumes.py",
        "app_pages/companies.py",
        "app_pages/jobs_eligibility.py",
        "app_pages/job_tracker_pipeline.py",
        "app_pages/offers_management.py",
        "app_pages/faculty_insights.py",
        "app_pages/governance_guide.py",
    ]:
        at.switch_page(page_rel).run()
        assert not at.exception, f"Synthetic-DB exception on {page_rel}: {at.exception}"

    _cached_connection.clear()
