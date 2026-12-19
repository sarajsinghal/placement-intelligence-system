"""PlacementQ — Company & Recruiter Management workspace."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_kpi_row, render_page_header
from app.ui_helpers import (
    current_actor,
    get_db,
    load_applications_df,
    load_companies_df,
    load_jobs_df,
    load_offers_df,
    to_csv_text,
    to_xlsx_bytes,
)
from core.engine import OFFER_STAGES
from core.storage import record_audit

render_page_header(
    "Companies",
    "Manage recruiter relationships, company profiles, job history, and hiring outcomes.",
    current_actor(),
)

con = get_db()
companies = load_companies_df(con)
jobs = load_jobs_df(con)
apps = load_applications_df(con)
offers = load_offers_df(con)

# Metrics
active_partners = len(companies)
total_hired = int(apps["stage"].astype(str).str.lower().isin(OFFER_STAGES).sum()) if len(apps) else 0
avg_ctc = (
    round(float(jobs["ctc_lpa"].dropna().mean()), 2)
    if len(jobs) and len(jobs["ctc_lpa"].dropna())
    else 0.0
)

render_kpi_row(
    [
        {"label": "Registered Companies", "value": f"{active_partners}", "tone": "blue", "icon": "briefcase"},
        {"label": "Total Roles Posted", "value": f"{len(jobs)}", "tone": "purple", "icon": "target"},
        {"label": "Offers / Placements", "value": f"{total_hired}", "tone": "green", "icon": "award"},
        {"label": "Avg Role CTC (LPA)", "value": f"{avg_ctc:.1f}L" if avg_ctc else "—", "tone": "orange", "icon": "trending"},
    ]
)

section = st.segmented_control(
    "Workspace",
    ["Company directory", "Company profile", "Add company"],
    default="Company directory",
    key="companies_section",
)

if section == "Company directory":
    if not len(companies):
        render_empty_state(
            "No companies registered yet",
            "Use 'Add company' to register recruiter contacts, industry, and sector details.",
            icon=":material/apartment:",
        )
    else:
        with st.container(horizontal=True, vertical_alignment="bottom"):
            q = st.text_input("Search companies", placeholder="Name, ID, industry, or recruiter", type="search", key="co_search")
            industries = ["All"] + sorted([x for x in companies["industry"].dropna().astype(str).unique() if x.strip()])
            ind_filter = st.selectbox("Industry", industries, key="co_ind_filter")

        view_df = companies.copy()
        if q.strip():
            needle = q.strip()
            view_df = view_df[
                view_df["name"].astype(str).str.contains(needle, case=False, na=False)
                | view_df["company_id"].astype(str).str.contains(needle, case=False, na=False)
                | view_df["recruiter_name"].astype(str).str.contains(needle, case=False, na=False)
            ]
        if ind_filter != "All":
            view_df = view_df[view_df["industry"].astype(str) == ind_filter]

        st.dataframe(
            view_df[["company_id", "name", "industry", "sector", "location", "recruiter_name", "recruiter_email", "recruiter_phone"]],
            hide_index=True,
            width="stretch",
            alt="Registered companies directory",
        )
        c1, c2 = st.columns([1, 1])
        c1.download_button("Export CSV", to_csv_text(view_df), "companies.csv", "text/csv", icon=":material/download:")
        c2.download_button(
            "Export XLSX",
            to_xlsx_bytes(view_df, "Companies"),
            "companies.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/table_view:",
        )

elif section == "Company profile":
    if not len(companies):
        render_empty_state("No companies to inspect", "Register a company first.", icon=":material/apartment:")
    else:
        co_names = dict(zip(companies["company_id"], companies["name"]))
        selected_cid = st.selectbox(
            "Select company",
            companies["company_id"].tolist(),
            format_func=lambda cid: f"{cid} · {co_names.get(cid, '')}",
            key="co_profile_select",
        )
        co = companies[companies["company_id"] == selected_cid].iloc[0]
        co_jobs = jobs[(jobs["company_id"] == selected_cid) | (jobs["company"].astype(str).str.lower() == str(co["name"]).lower())] if len(jobs) else jobs
        co_job_ids = set(co_jobs["job_id"].astype(str)) if len(co_jobs) else set()
        co_apps = apps[apps["job_id"].astype(str).isin(co_job_ids)] if len(apps) and co_job_ids else apps.iloc[0:0]
        co_offers = int(co_apps["stage"].astype(str).str.lower().isin(OFFER_STAGES).sum()) if len(co_apps) else 0

        left, right = st.columns([2, 3])
        with left:
            with st.container(border=True):
                st.subheader(str(co["name"]), icon=":material/apartment:")
                st.caption(f"{co.get('industry') or 'Industry N/A'} · {co.get('sector') or 'Sector N/A'}")
                st.markdown(f"**Location:** {co.get('location') or '—'}")
                st.markdown(f"**Website:** {co.get('website') or '—'}")
                st.markdown(f"**Recruiter:** {co.get('recruiter_name') or '—'}")
                st.markdown(f"**Email:** {co.get('recruiter_email') or '—'}")
                st.markdown(f"**Phone:** {co.get('recruiter_phone') or '—'}")
                if co.get("notes"):
                    st.caption(f"Notes: {co['notes']}")

        with right:
            with st.container(border=True):
                st.subheader("Hiring activity & job history", icon=":material/work:")
                with st.container(horizontal=True):
                    st.metric("Roles", len(co_jobs), border=True)
                    st.metric("Applicants", len(co_apps), border=True)
                    st.metric("Offers / Placed", co_offers, border=True)
                if len(co_jobs):
                    st.dataframe(
                        co_jobs[["job_id", "title", "ctc_lpa", "location", "application_deadline", "status", "version"]],
                        hide_index=True,
                        width="stretch",
                        alt="Jobs posted by selected company",
                    )
                else:
                    st.info("No job roles linked to this company yet.")

else:
    with st.container(border=True):
        st.subheader("Register or update company", icon=":material/add_business:")
        with st.form("company_form"):
            c1, c2 = st.columns(2)
            cid = c1.text_input("Company ID *", placeholder="e.g. COMP-001")
            cname = c2.text_input("Company name *")
            industry = c1.text_input("Industry", placeholder="e.g. Consulting, FinTech, FMCG")
            sector = c2.text_input("Sector", placeholder="e.g. BFSI, Technology, Retail")
            location = c1.text_input("Headquarters / Location")
            website = c2.text_input("Website")
            r_name = c1.text_input("Primary recruiter name")
            r_email = c2.text_input("Recruiter email")
            r_phone = c1.text_input("Recruiter phone")
            notes = st.text_area("Relationship notes", height=90)
            if st.form_submit_button("Save company", type="primary"):
                if not cid.strip() or not cname.strip():
                    st.error("Company ID and Company name are required.")
                else:
                    with con:
                        con.execute(
                            """
                            INSERT INTO companies(company_id, name, industry, sector, website, recruiter_name, recruiter_email, recruiter_phone, location, notes)
                            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(company_id) DO UPDATE SET
                                name=excluded.name, industry=excluded.industry, sector=excluded.sector,
                                website=excluded.website, recruiter_name=excluded.recruiter_name,
                                recruiter_email=excluded.recruiter_email, recruiter_phone=excluded.recruiter_phone,
                                location=excluded.location, notes=excluded.notes
                            """,
                            (
                                cid.strip(), cname.strip(), industry.strip() or None, sector.strip() or None,
                                website.strip() or None, r_name.strip() or None, r_email.strip() or None,
                                r_phone.strip() or None, location.strip() or None, notes.strip() or None,
                            ),
                        )
                        record_audit(con, actor=current_actor(), action="save-company", entity="company", entity_id=cid.strip(), details=cname.strip())
                    st.success(f"Company {cname.strip()} ({cid.strip()}) saved.", icon=":material/check_circle:")
                    st.rerun()
