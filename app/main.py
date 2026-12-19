"""PlacementQ — Enterprise Placement Management SaaS entrypoint."""
from __future__ import annotations

import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.design_system import inject_design_tokens, render_sidebar_brand
from app.ui_helpers import (
    DatabaseConfigurationError,
    get_database_config,
)

st.set_page_config(
    page_title="PlacementQ — Placement Management",
    page_icon=":material/analytics:",
    layout="wide",
)

if "user" not in st.session_state:
    st.session_state.user = "Admin"
if "workspace_data_mode" not in st.session_state:
    st.session_state.workspace_data_mode = "Live DB (placement.db)"

inject_design_tokens()

with st.sidebar:
    render_sidebar_brand()
    st.selectbox(
        "Demo role",
        ["Admin", "Placement Team", "Faculty", "Student"],
        key="user",
        help="Demonstration role selector for audit trail attribution only; not production authentication.",
    )
    st.selectbox(
        "Workspace data",
        ["Live DB (placement.db)", "Synthetic Demo DB (isolated)"],
        key="workspace_data_mode",
        help="Switch to an isolated 100-student synthetic database without modifying placement.db.",
    )
    try:
        db_config = get_database_config()
    except DatabaseConfigurationError as exc:
        st.error(f"Database configuration error: {exc}")
        st.stop()

    if db_config.is_synthetic:
        st.caption("Synthetic demo data active (isolated from placement.db).")
    elif db_config.dataset_kind == "configured":
        st.caption(db_config.report_label)
    else:
        st.caption("Demo role switcher only (not production auth/RBAC).")

pages = {
    "Workspace": [
        st.Page(
            "app_pages/overview.py",
            title="Home",
            icon=":material/home:",
            default=True,
            help="Executive placement dashboard: KPIs, quick actions, deadlines, recruiters, and cohort performance.",
        ),
        st.Page(
            "app_pages/calendar_events.py",
            title="Calendar",
            icon=":material/calendar_today:",
            help="Recruitment calendar for application deadlines, assessments, GDs, interviews, and offer dates.",
        ),
    ],
    "Talent & Recruiters": [
        st.Page(
            "app_pages/students_resumes.py",
            title="Students",
            icon=":material/group:",
            help="Student directory, profiles, bulk imports, resume parsing, and eligibility/application history.",
        ),
        st.Page(
            "app_pages/companies.py",
            title="Companies",
            icon=":material/apartment:",
            help="Recruiter directory, company profiles, contacts, hiring activity, and offer statistics.",
        ),
        st.Page(
            "app_pages/jobs_eligibility.py",
            title="Jobs & Eligibility",
            icon=":material/work:",
            help="Job directory, CTC/location/deadlines, JD extraction, deterministic eligibility, and rule versions.",
        ),
    ],
    "Recruitment Operations": [
        st.Page(
            "app_pages/job_tracker_pipeline.py",
            title="Job Tracker",
            icon=":material/folder_open:",
            help="Active/closed role tracker, 10 available application states (8 progression stages plus Rejected/Withdrawn), stage transitions, and bulk result imports.",
        ),
        st.Page(
            "app_pages/offers_management.py",
            title="Offers",
            icon=":material/description:",
            help="Offer details, CTC, acceptance & joining status tracking, and offer history.",
        ),
    ],
    "Analytics & Governance": [
        st.Page(
            "app_pages/faculty_insights.py",
            title="Reports & Insights",
            icon=":material/analytics:",
            help="Placement analytics, faculty feedback, readiness, rejection analysis, and CSV/XLSX reports.",
        ),
        st.Page(
            "app_pages/governance_guide.py",
            title="Settings",
            icon=":material/settings:",
            help="Database integrity, verified backups, audit history, and operational governance guide.",
        ),
    ],
}

current_page = st.navigation(pages, position="sidebar")
current_page.run()
