import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.engine import (
    assess_eligibility,
    descriptive_root_causes,
    funnel_summary,
    rejection_breakdown,
    skill_match,
    stage_conversion_analytics,
    student_feedback_summary,
)
from core.resume_parser import extract_resume_fields


def test_resume_structured_extraction():
    sample = """
    Priya Sharma
    priya.sharma@example.edu
    Specialization: Finance
    PGDM Aggregate: 74.5%
    Graduation (B.Com): 78.2%
    Total Work Experience: 2.5 years
    Skills: Financial Modeling, MS Excel, SQL, Power BI
    """
    parsed = extract_resume_fields(sample)
    fields = parsed["fields"]
    assert fields["name"] == "Priya Sharma"
    assert fields["email"] == "priya.sharma@example.edu"
    assert fields["specialization"] == "Finance"
    assert fields["pgdm_pct"] == 74.5
    assert fields["graduation_pct"] == 78.2
    assert fields["experience_years"] == 2.5
    assert "Financial Modeling" in fields["skills"]


def test_zero_threshold_and_multi_specialization():
    job = {"experience_min_years": 0.0, "specialization": "Finance, Marketing"}
    stu_pass = {"experience_years": 0.0, "specialization": "marketing"}
    stu_missing = {"specialization": "Finance"}
    assert assess_eligibility(stu_pass, job)["classification"] == "eligible"
    assert assess_eligibility(stu_missing, job)["classification"] == "needs-verification"


def test_skill_match_aliases_and_resume_text():
    res = skill_match(
        student_skills="MS Excel",
        preferred_skills="Excel, Power BI, SQL",
        resume_text="Built dashboards in PowerBI and queried PostgreSQL databases.",
    )
    assert "excel" in res["matched_from_profile"]
    assert "power bi" in res["matched_from_resume"]
    assert "sql" in res["missing"]
    assert res["score_pct"] == 67


def test_funnel_offers_conversion_and_rejections():
    apps = [
        {"application_id": "A1", "stage": "Accepted"},
        {"application_id": "A2", "stage": "Offer"},
        {"application_id": "A3", "stage": "Rejected", "rejection_reason": "Case / Problem Solving"},
    ]
    events = [
        {"application_id": "A1", "stage": "Applied"},
        {"application_id": "A1", "stage": "GD"},
        {"application_id": "A1", "stage": "Offer"},
        {"application_id": "A1", "stage": "Accepted"},
        {"application_id": "A2", "stage": "Applied"},
        {"application_id": "A2", "stage": "Offer"},
        {"application_id": "A3", "stage": "Applied"},
        {"application_id": "A3", "stage": "GD"},
        {"application_id": "A3", "stage": "Rejected"},
    ]
    summary = funnel_summary(apps, events)
    assert summary["offers"] == 2  # Both Offer and Accepted
    assert summary["accepted"] == 1
    assert summary["rejected"] == 1

    conv = {r["stage"]: r for r in stage_conversion_analytics(apps, events)}
    assert conv["Applied"]["reached_count"] == 3
    assert conv["Group Discussion"]["reached_count"] == 2
    assert conv["Offer"]["reached_count"] == 2
    assert conv["Accepted"]["reached_count"] == 1

    rej = rejection_breakdown(apps, events)
    assert rej[0]["rejection_reason"] == "Case / Problem Solving"
    assert rej[0]["count"] == 1


def test_rejected_application_retains_historical_stage_reach():
    apps = [{"application_id": "A1", "stage": "Rejected", "rejection_reason": "Other"}]
    events = [
        {"application_id": "A1", "stage": "Nominated"},
        {"application_id": "A1", "stage": "Applied"},
        {"application_id": "A1", "stage": "Shortlisted"},
        {"application_id": "A1", "stage": "Assessment"},
        {"application_id": "A1", "stage": "Rejected"},
    ]

    current_summary = funnel_summary(apps, events)
    historical = {row["stage"]: row for row in stage_conversion_analytics(apps, events)}

    assert current_summary["stages"] == {"Rejected": 1}
    assert historical["Shortlisted"]["reached_count"] == 1
    assert historical["Assessment"]["reached_count"] == 1
    assert historical["Offer"]["reached_count"] == 0


def test_feedback_communication_band_integration():
    fb = [
        {"student_id": "S1", "rubric_json": '{"communication": 4.5, "teamwork": 4.0}'},
        {"student_id": "S2", "rubric_json": '{"communication": 2.0, "teamwork": 3.0}'},
    ]
    summary = student_feedback_summary(fb)
    assert summary["S1"]["communication_band"] == "High (>=4.0)"
    assert summary["S2"]["communication_band"] == "Needs Coaching (<2.5)"

    rows = [
        {"specialization": "Finance", "experience_band": "Prior experience", "communication_band": summary["S1"]["communication_band"], "outcome": "Accepted"},
        {"specialization": "Finance", "experience_band": "Prior experience", "communication_band": summary["S1"]["communication_band"], "outcome": "Offer"},
        {"specialization": "Finance", "experience_band": "Prior experience", "communication_band": summary["S1"]["communication_band"], "outcome": "GD"},
    ]
    report = descriptive_root_causes(rows, min_group=3)
    comm_groups = report["dimensions"]["communication_band"]
    assert comm_groups[0]["group"] == "High (>=4.0)"
    assert comm_groups[0]["offer_rate_pct"] == 66.7
