"""PlacementQ — Settings, Data Governance, Integrity, Backups & Guide page."""
from __future__ import annotations

import os
import pandas as pd
import streamlit as st

from app.design_system import render_kpi_row, render_page_header
from app.ui_helpers import (
    ROOT,
    current_actor,
    get_active_db_path,
    get_db,
    load_audit_df,
    load_jobs_df,
    load_students_df,
    to_csv_text,
    to_xlsx_bytes,
)
from core.storage import backup_database, check_integrity, record_audit

render_page_header(
    "Settings & Governance",
    "Database health, verified backups, foreign-key integrity, data quality checks, and audit history.",
    current_actor(),
)

con = get_db()
db_path = get_active_db_path()
integrity = check_integrity(con)
audit_df = load_audit_df(con, limit=500)
students = load_students_df(con)
jobs = load_jobs_df(con)

st.warning(
    "Security notice: The sidebar Demo role selector is a demonstration convenience for audit attribution only. "
    "It is not production authentication or role-based access control (RBAC).",
    icon=":material/shield:",
)

render_kpi_row(
    [
        {"label": "Database Health", "value": "Healthy" if integrity["healthy"] else "Check", "tone": "green" if integrity["healthy"] else "red", "icon": "check"},
        {"label": "Foreign Keys", "value": "Enforced" if integrity["foreign_keys_enabled"] else "Off", "tone": "blue", "icon": "target"},
        {"label": "FK Violations", "value": f"{integrity['foreign_key_violations']}", "tone": "purple", "icon": "award"},
        {"label": "Audit Events", "value": f"{len(audit_df)}", "tone": "orange", "icon": "briefcase"},
    ]
)

section = st.segmented_control(
    "Section",
    ["System & backups", "Data quality", "Audit log", "Operational guide"],
    default="System & backups",
    key="gov_section",
)

if section == "System & backups":
    with st.container(border=True):
        st.subheader("Verified database backup", icon=":material/backup:")
        st.caption(f"Active database path: `{db_path}`")
        if st.button("Create verified backup now", type="primary", key="btn_backup_now"):
            try:
                bak = backup_database(db_path)
                if bak:
                    record_audit(con, actor=current_actor(), action="backup", entity="database", entity_id=bak.name)
                    st.success(f"Verified backup created: `{bak.name}`", icon=":material/check_circle:")
                else:
                    st.info("In-memory or empty database; no file backup created.")
            except Exception as exc:
                st.error(f"Backup failed: {exc}")

    with st.container(border=True):
        st.subheader("Integration status", icon=":material/hub:")
        st.markdown(
            "- **Active now:** Validated CSV/XLSX imports (students, jobs, applications, selection results, faculty feedback), "
            "local PDF text extraction & Tesseract OCR (`pypdf` + `pdf2image` + `pytesseract`), structured resume & JD extraction, "
            "versioned job-rule history, deterministic eligibility, resume-aware skill overlap, SQLite FK enforcement, and CSV/XLSX/JSON exports.\n"
            "- **Scaffolded (requires credentials & implementation):** Google Forms/Sheets OAuth connector and external `ModelAdapter` in `core/adapters.py`."
        )

elif section == "Data quality":
    with st.container(border=True):
        st.subheader("Automated data quality checks", icon=":material/fact_check:")
        missing_grad = int(students["graduation_pct"].isna().sum()) if len(students) else 0
        missing_pgdm = int(students["pgdm_pct"].isna().sum()) if len(students) else 0
        missing_skills = int((students["skills"].fillna("").astype(str).str.strip() == "").sum()) if len(students) else 0
        jobs_no_dl = int((jobs["application_deadline"].fillna("").astype(str).str.strip() == "").sum()) if len(jobs) else 0

        dq_df = pd.DataFrame(
            [
                {"Check": "Students missing graduation %", "Count": missing_grad},
                {"Check": "Students missing PGDM %", "Count": missing_pgdm},
                {"Check": "Students missing skills", "Count": missing_skills},
                {"Check": "Jobs without application deadline", "Count": jobs_no_dl},
            ]
        )
        st.dataframe(dq_df, hide_index=True, width="stretch", alt="Data quality checks summary")

elif section == "Audit log":
    with st.container(border=True):
        st.subheader("Audit trail", icon=":material/receipt_long:")
        if not len(audit_df):
            st.info("No audit events recorded yet.")
        else:
            with st.container(horizontal=True):
                actor_filter = st.selectbox("Actor", ["All"] + sorted(audit_df["actor"].dropna().unique().tolist()), key="aud_actor")
                entity_filter = st.selectbox("Entity", ["All"] + sorted(audit_df["entity"].dropna().unique().tolist()), key="aud_entity")
            shown = audit_df
            if actor_filter != "All":
                shown = shown[shown["actor"] == actor_filter]
            if entity_filter != "All":
                shown = shown[shown["entity"] == entity_filter]
            st.dataframe(shown, hide_index=True, width="stretch", alt="Audit log table")
            c1, c2 = st.columns(2)
            c1.download_button("Export CSV", to_csv_text(shown), "audit_log.csv", "text/csv", icon=":material/download:")
            c2.download_button(
                "Export XLSX",
                to_xlsx_bytes(shown, "AuditLog"),
                "audit_log.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                icon=":material/table_view:",
            )

else:
    with st.container(border=True):
        st.subheader("PlacementQ operating principles", icon=":material/menu_book:")
        st.markdown(
            "1. **Deterministic eligibility:** Mandatory criteria (`graduation_min`, `pgdm_min`, `experience_min_years`, `specialization`) "
            "strictly govern eligibility. Missing evidence is routed to `needs-verification`.\n"
            "2. **Transparent discovery matching:** Skill overlap from student profiles and linked resumes is a discovery signal only and never overrides eligibility.\n"
            "3. **Human-in-the-loop extraction:** JD and resume parsers propose fields for human review; nothing is committed without confirmation.\n"
            "4. **Descriptive cohort analytics:** Small cohorts (`n < 3`) suppress offer rates to avoid misleading conclusions; associations do not imply causality.\n"
            "5. **Theme support:** Toggle Light or Dark mode anytime from Streamlit's top-right menu (`Settings -> Theme`)."
        )
    with st.container(border=True):
        st.subheader("Supported CSV / XLSX templates", icon=":material/table_chart:")
        st.code(
            "student_profiles.csv:   student_id,name,email,specialization,graduation_pct,pgdm_pct,experience_years,skills\n"
            "job_descriptions.csv:   job_id,company,title,jd_text,graduation_min,pgdm_min,experience_min_years,specialization,preferred_skills\n"
            "applications.csv:       application_id,student_id,job_id,applied_at,stage[,rejection_reason]\n"
            "selection_results.csv:  application_id,stage,result,occurred_at[,rejection_reason]\n"
            "faculty_feedback.csv:   student_id,faculty_id,date,communication,teamwork,comments"
        )
