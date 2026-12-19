from io import BytesIO
import sys
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ui_helpers import SYNTHETIC_DATA_MODE, resolve_database_config
from core.demo_data import populate_synthetic_db
from core.intelligence import (
    assess_student_readiness,
    cohort_skill_gap_report,
    company_recruitment_performance,
    compute_placement_metrics,
    ctc_distribution_analysis,
    generate_recruitment_insights,
    specialization_placement_analysis,
)
from core.reports import generate_placement_pdf_report
from core.storage import connect


def test_metric_accuracy_multiple_offers_and_unique_denominators():
    students = [
        {"student_id": "S1", "name": "A", "specialization": "Finance"},
        {"student_id": "S2", "name": "B", "specialization": "Finance"},
        {"student_id": "S3", "name": "C", "specialization": "Marketing"},
        {"student_id": "S4", "name": "D", "specialization": "Marketing"},
    ]
    jobs = [
        {"job_id": "J1", "company": "Acme", "ctc_lpa": 12.0, "status": "Active"},
        {"job_id": "J2", "company": "Beta", "ctc_lpa": 16.0, "status": "Active"},
    ]
    apps = [
        {"application_id": "A1", "student_id": "S1", "job_id": "J1", "stage": "Accepted"},
        {"application_id": "A2", "student_id": "S1", "job_id": "J2", "stage": "Offer"},
        {"application_id": "A3", "student_id": "S2", "job_id": "J1", "stage": "Shortlisted"},
        {"application_id": "A4", "student_id": "S3", "job_id": "J2", "stage": "Rejected"},
    ]
    offers = [
        {"offer_id": "O1", "application_id": "A1", "student_id": "S1", "job_id": "J1", "ctc_lpa": 12.0, "acceptance_status": "Accepted"},
        {"offer_id": "O2", "application_id": "A2", "student_id": "S1", "job_id": "J2", "ctc_lpa": 16.0, "acceptance_status": "Pending"},
    ]
    m = compute_placement_metrics(students, jobs, apps, offers)
    assert m["total_students"] == 4
    assert m["offers_received"] == 2
    assert m["accepted_offers"] == 1
    assert m["pending_offers"] == 1
    assert m["unique_students_placed"] == 1
    assert m["unique_students_with_offers"] == 1
    assert m["multiple_offer_students"] == 1
    assert m["placement_rate_pct"] == 25.0  # 1 / 4 unique students, not 2 / 4
    assert m["offer_acceptance_pct"] == 50.0
    assert m["app_to_shortlist_pct"] == 75.0  # A1, A2, A3 reached shortlist or beyond (3/4)
    assert m["avg_ctc_lpa"] == 14.0

    ctc = ctc_distribution_analysis(offers, jobs)
    assert ctc["count"] == 2 and ctc["min_lpa"] == 12.0 and ctc["max_lpa"] == 16.0


def test_student_readiness_scoring_and_intervention():
    strong_stu = {"student_id": "S1", "name": "Strong", "pgdm_pct": 85.0, "graduation_pct": 80.0, "experience_years": 2.0, "skills": "SQL, Python, Excel, Power BI, Tableau"}
    r_strong = assess_student_readiness(
        strong_stu,
        feedback_info={"avg_communication": 4.5, "avg_teamwork": 4.5},
        has_resume=True,
    )
    assert r_strong["readiness_score"] >= 80
    assert r_strong["tier"] == "Placement Ready"
    assert r_strong["needs_intervention"] is False

    weak_stu = {"student_id": "S2", "name": "Needs Help", "pgdm_pct": 55.0, "graduation_pct": None, "experience_years": 0.0, "skills": "Excel"}
    r_weak = assess_student_readiness(
        weak_stu,
        feedback_info={"avg_communication": 2.0, "avg_teamwork": 2.5},
        has_resume=False,
        target_job_rules={"preferred_skills": "Excel, SQL, Python"},
    )
    assert r_weak["needs_intervention"] is True
    assert "Low communication rating (2.0/5)" in r_weak["intervention_flags"]
    assert "sql" in r_weak["missing_target_skills"]
    assert "Advisory readiness score" in r_weak["disclaimer"]


def test_intelligence_and_pdf_report_on_synthetic_db(tmp_path):
    db_path = tmp_path / "intel.db"
    populate_synthetic_db(db_path, seed=42)
    con = connect(db_path, auto_backup=False)

    students = [dict(r) for r in con.execute("SELECT * FROM students").fetchall()]
    jobs = [dict(r) for r in con.execute("SELECT * FROM jobs").fetchall()]
    apps = [dict(r) for r in con.execute("SELECT * FROM applications").fetchall()]
    offers = [dict(r) for r in con.execute("SELECT * FROM offers").fetchall()]
    con.close()

    metrics = compute_placement_metrics(students, jobs, apps, offers)
    spec_rows = specialization_placement_analysis(students, apps, offers)
    comp_rows = company_recruitment_performance(jobs, apps, offers)
    skill_gaps = cohort_skill_gap_report(students, jobs)
    rec = generate_recruitment_insights(students, jobs, apps, offers)

    assert len(spec_rows) == 5
    assert len(comp_rows) == 10
    assert len(skill_gaps) > 0
    assert len(rec["insights"]) >= 1

    pdf_bytes = generate_placement_pdf_report(
        metrics=metrics,
        spec_rows=spec_rows,
        company_rows=comp_rows,
        skill_gaps=skill_gaps,
        insights=rec["insights"],
        is_synthetic=True,
        filter_summary="All records",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500


def test_pdf_escapes_dynamic_text_and_uses_resolved_dataset_provenance(tmp_path):
    config = resolve_database_config(SYNTHETIC_DATA_MODE, None, root=tmp_path)
    pdf_bytes = generate_placement_pdf_report(
        metrics={},
        spec_rows=[],
        company_rows=[
            {
                "company": "Acme <Systems> & Sons",
                "roles": 1,
                "applications": 2,
                "offers": 1,
                "accepted": 0,
                "conversion_pct": 50.0,
                "avg_ctc_lpa": None,
            }
        ],
        skill_gaps=[],
        insights=["Applicant <script>alert('x')</script> & feedback: <needs review>"],
        dataset_label=config.report_label,
        filter_summary="Spec=<Finance & Analytics>",
    )

    extracted_text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf_bytes)).pages)
    assert pdf_bytes.startswith(b"%PDF-")
    assert "Synthetic demo dataset" in extracted_text
    assert "Spec=<Finance & Analytics>" in extracted_text
    assert "Acme <Systems> & Sons" in extracted_text
    assert "Applicant <script>alert('x')</script> & feedback: <needs review>" in extracted_text
