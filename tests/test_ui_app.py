import csv
from datetime import date
from io import BytesIO, StringIO
import sys
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ui_helpers import (
    LIVE_DATA_MODE,
    SYNTHETIC_DATA_MODE,
    DatabaseConfigurationError,
    _cached_connection,
    resolve_database_config,
    to_csv_text,
    to_xlsx_bytes,
)
from core.storage import connect, save_job_with_version


def test_database_configuration_resolves_workspace_and_rejects_conflicts(tmp_path):
    live = resolve_database_config(LIVE_DATA_MODE, None, root=tmp_path)
    synthetic = resolve_database_config(SYNTHETIC_DATA_MODE, None, root=tmp_path)
    configured = resolve_database_config(LIVE_DATA_MODE, str(tmp_path / "test-only.db"), root=tmp_path)

    assert live.path == str((tmp_path / "placement.db").resolve())
    assert live.dataset_kind == "institutional" and not live.is_synthetic
    assert synthetic.path == str((tmp_path / "demo_placement.db").resolve())
    assert synthetic.dataset_kind == "synthetic" and synthetic.is_synthetic
    assert configured.dataset_kind == "configured"
    assert "provenance unverified" in configured.report_label

    with pytest.raises(DatabaseConfigurationError, match="cannot be combined"):
        resolve_database_config(SYNTHETIC_DATA_MODE, str(tmp_path / "override.db"), root=tmp_path)
    with pytest.raises(DatabaseConfigurationError, match="points to demo_placement.db"):
        resolve_database_config(LIVE_DATA_MODE, str(tmp_path / "demo_placement.db"), root=tmp_path)
    with pytest.raises(DatabaseConfigurationError, match="set but empty"):
        resolve_database_config(LIVE_DATA_MODE, "", root=tmp_path)
    with pytest.raises(DatabaseConfigurationError, match="null character"):
        resolve_database_config(LIVE_DATA_MODE, "bad\x00path", root=tmp_path)
    with pytest.raises(DatabaseConfigurationError, match="database file"):
        resolve_database_config(LIVE_DATA_MODE, str(tmp_path), root=tmp_path)


def test_spreadsheet_exports_neutralize_formulas_without_mutating_source():
    dangerous = [
        "=1+1",
        "  +cmd",
        "\t=HYPERLINK(\"https://example.invalid\",\"click\")",
        "\r\n@SUM(1,1)",
        "\x00-evil",
        "normal text",
    ]
    frame = pd.DataFrame(
        {
            "user_text": dangerous,
            "amount": [-2.5] * len(dangerous),
            "date": [date(2026, 12, 19)] * len(dangerous),
        }
    )
    original = frame.copy(deep=True)
    expected = [
        "'=1+1",
        "'  +cmd",
        "'=HYPERLINK(\"https://example.invalid\",\"click\")",
        "'@SUM(1,1)",
        "'-evil",
        "normal text",
    ]

    csv_rows = list(csv.reader(StringIO(to_csv_text(frame))))
    assert [row[0] for row in csv_rows[1:]] == expected
    assert [row[1] for row in csv_rows[1:]] == ["-2.5"] * len(dangerous)
    assert [row[2] for row in csv_rows[1:]] == ["2026-12-19"] * len(dangerous)

    workbook = load_workbook(BytesIO(to_xlsx_bytes(frame, "Security")), data_only=False)
    sheet = workbook["Security"]
    assert [sheet.cell(row=row, column=1).value for row in range(2, 8)] == expected
    assert all(sheet.cell(row=row, column=1).data_type == "s" for row in range(2, 8))
    assert sheet["B2"].value == -2.5 and sheet["B2"].data_type == "n"
    assert sheet["C2"].value.date() == date(2026, 12, 19)
    assert sheet["C2"].data_type == "d"
    pd.testing.assert_frame_equal(frame, original)


def test_app_empty_state_all_pages(tmp_path, monkeypatch):
    db_path = tmp_path / "empty_ui.db"
    monkeypatch.setenv("PLACEMENTQ_DB_PATH", str(db_path))
    _cached_connection.clear()

    app_main = str(ROOT / "app" / "main.py")
    at = AppTest.from_file(app_main, default_timeout=15).run()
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
        assert not at.exception, f"Empty-state exception on {page_rel}: {at.exception}"

    _cached_connection.clear()


def test_app_populated_all_pages_and_exports(tmp_path, monkeypatch):
    db_path = tmp_path / "ui_test.db"
    monkeypatch.setenv("PLACEMENTQ_DB_PATH", str(db_path))

    con = connect(db_path)
    con.execute(
        "INSERT INTO students(student_id, name, email, specialization, graduation_pct, pgdm_pct, experience_years, skills) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
        ("S1", "Ananya Verma", "ananya@example.edu", "Finance", 75.0, 72.0, 1.5, "Excel, SQL"),
    )
    con.execute(
        "INSERT INTO companies(company_id, name, industry, sector, recruiter_name, recruiter_email, location) VALUES(?, ?, ?, ?, ?, ?, ?)",
        ("C1", "FinCorp", "Consulting", "BFSI", "Rohan Mehta", "rohan@fincorp.example", "Mumbai"),
    )
    save_job_with_version(
        con,
        job_id="J1",
        company_id="C1",
        company="FinCorp",
        title="Financial Analyst",
        jd_text="Finance role",
        rules={"graduation_min": 60.0, "pgdm_min": 65.0, "experience_min_years": 0.0, "specialization": "Finance", "preferred_skills": "Excel, SQL"},
        actor="test",
        ctc_lpa=14.5,
        location="Mumbai",
        employment_type="Full-time",
        application_deadline="2027-01-15",
        status="Active",
    )
    con.execute(
        "INSERT INTO applications(application_id, student_id, job_id, job_version, applied_at, stage) VALUES(?, ?, ?, ?, ?, ?)",
        ("APP-S1-J1", "S1", "J1", 1, "2026-10-01T10:00:00", "Offer"),
    )
    con.execute(
        "INSERT INTO stage_events(application_id, stage, result, actor) VALUES(?, ?, ?, ?)",
        ("APP-S1-J1", "Offer", "Selected", "test"),
    )
    con.execute(
        "INSERT INTO offers(offer_id, application_id, student_id, job_id, ctc_lpa, offer_date, offer_deadline, acceptance_status, joining_status) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("OFF-1", "APP-S1-J1", "S1", "J1", 14.5, "2026-10-05", "2027-01-20", "Accepted", "Confirmed"),
    )
    con.execute(
        "INSERT INTO recruitment_events(title, event_type, event_date, event_time, job_id, company) VALUES(?, ?, ?, ?, ?, ?)",
        ("FinCorp PI", "Personal Interview", "2027-01-10", "10:00 AM", "J1", "FinCorp"),
    )
    con.execute(
        "INSERT INTO feedback(student_id, faculty_id, date, rubric_json, comments) VALUES(?, ?, ?, ?, ?)",
        ("S1", "FAC-1", "2026-10-02", '{"communication": 4.5, "teamwork": 4.0}', "Clear communicator"),
    )
    con.commit()
    con.close()

    _cached_connection.clear()

    app_main = str(ROOT / "app" / "main.py")
    at = AppTest.from_file(app_main, default_timeout=15).run()
    assert not at.exception
    assert any("Dashboard" in t.value for t in at.title)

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
        assert not at.exception, f"Populated-state exception on {page_rel}: {at.exception}"

    # Verify XLSX export utility
    xlsx_data = to_xlsx_bytes(pd.DataFrame([{"id": "S1", "name": "Ananya"}]), "Students")
    assert len(xlsx_data) > 100 and xlsx_data[:2] == b"PK"

    _cached_connection.clear()
