"""PlacementQ — Offers & Joining Management workspace."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_kpi_row, render_page_header
from app.ui_helpers import (
    current_actor,
    get_db,
    load_applications_df,
    load_jobs_df,
    load_offers_df,
    load_students_df,
    to_csv_text,
    to_xlsx_bytes,
)
from core.storage import record_audit

render_page_header(
    "Offers",
    "Track offer letters, CTC packages, acceptance status, and candidate joining milestones.",
    current_actor(),
)

con = get_db()
offers = load_offers_df(con)
apps = load_applications_df(con)
students = load_students_df(con)
jobs = load_jobs_df(con)

total_off = len(offers)
acc_cnt = int((offers["acceptance_status"] == "Accepted").sum()) if len(offers) else 0
pend_cnt = int((offers["acceptance_status"] == "Pending").sum()) if len(offers) else 0
avg_ctc = round(float(offers["ctc_lpa"].dropna().mean()), 2) if len(offers) and len(offers["ctc_lpa"].dropna()) else 0.0

render_kpi_row(
    [
        {"label": "Total Offers", "value": f"{total_off}", "tone": "blue", "icon": "award"},
        {"label": "Accepted", "value": f"{acc_cnt}", "tone": "green", "icon": "check"},
        {"label": "Pending Response", "value": f"{pend_cnt}", "tone": "orange", "icon": "target"},
        {"label": "Avg Offer CTC (LPA)", "value": f"{avg_ctc:.1f}L" if avg_ctc else "—", "tone": "purple", "icon": "trending"},
    ]
)

col_list, col_form = st.columns([3, 2])
with col_list:
    with st.container(border=True):
        st.subheader("Offer directory", icon=":material/description:")
        if not len(offers):
            render_empty_state(
                "No offers recorded yet",
                "Record an offer from the form on the right, or move an application to 'Offer' / 'Accepted' in Job Tracker.",
                icon=":material/workspace_premium:",
            )
        else:
            status_f = st.pills("Acceptance status", ["Pending", "Accepted", "Declined"], selection_mode="multi", default=["Pending", "Accepted", "Declined"], key="off_status_filter")
            view_off = offers[offers["acceptance_status"].isin(status_f or [])]
            st.dataframe(view_off, hide_index=True, width="stretch", alt="Offers directory table")
            c1, c2 = st.columns(2)
            c1.download_button("Export CSV", to_csv_text(view_off), "offers.csv", "text/csv", icon=":material/download:")
            c2.download_button(
                "Export XLSX",
                to_xlsx_bytes(view_off, "Offers"),
                "offers.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                icon=":material/table_view:",
            )

with col_form:
    with st.container(border=True):
        st.subheader("Record or update offer", icon=":material/edit_document:")
        if not len(apps):
            st.info("Record an application in Job Tracker first before issuing an offer.")
        else:
            app_choices = apps["application_id"].tolist()
            with st.form("offer_form"):
                sel_app = st.selectbox("Application ID *", app_choices, key="off_app_sel")
                app_row = apps[apps["application_id"] == sel_app].iloc[0]
                existing_off = offers[offers["application_id"] == sel_app]
                def_ctc = float(existing_off.iloc[0]["ctc_lpa"]) if len(existing_off) and pd.notna(existing_off.iloc[0]["ctc_lpa"]) else None
                off_id = st.text_input("Offer ID *", value=existing_off.iloc[0]["offer_id"] if len(existing_off) else f"OFF-{sel_app}")
                c1, c2 = st.columns(2)
                ctc = c1.number_input("CTC (LPA)", min_value=0.0, max_value=200.0, value=def_ctc, placeholder="e.g. 14.5")
                off_date = c2.date_input("Offer date")
                off_dl = st.date_input("Acceptance deadline", value=None)
                acc_status = c1.selectbox("Acceptance status", ["Pending", "Accepted", "Declined"])
                join_status = c2.selectbox("Joining status", ["Pending", "Confirmed", "Joined", "Deferred", "Withdrawn"])
                notes = st.text_area("Offer notes", height=70)
                if st.form_submit_button("Save offer", type="primary"):
                    if not off_id.strip():
                        st.error("Offer ID is required.")
                    else:
                        with con:
                            con.execute(
                                """
                                INSERT INTO offers(offer_id, application_id, student_id, job_id, ctc_lpa, offer_date, offer_deadline, acceptance_status, joining_status, notes)
                                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                ON CONFLICT(application_id) DO UPDATE SET
                                    offer_id=excluded.offer_id, ctc_lpa=excluded.ctc_lpa,
                                    offer_date=excluded.offer_date, offer_deadline=excluded.offer_deadline,
                                    acceptance_status=excluded.acceptance_status, joining_status=excluded.joining_status,
                                    notes=excluded.notes, updated_at=CURRENT_TIMESTAMP
                                """,
                                (
                                    off_id.strip(),
                                    sel_app,
                                    app_row["student_id"],
                                    app_row["job_id"],
                                    ctc,
                                    off_date.isoformat(),
                                    off_dl.isoformat() if off_dl else None,
                                    acc_status,
                                    join_status,
                                    notes.strip() or None,
                                ),
                            )
                            new_app_stage = "Accepted" if acc_status == "Accepted" else ("Rejected" if acc_status == "Declined" else "Offer")
                            con.execute("UPDATE applications SET stage=? WHERE application_id=?", (new_app_stage, sel_app))
                            con.execute(
                                "INSERT INTO stage_events(application_id, stage, result, actor) VALUES(?, ?, ?, ?)",
                                (sel_app, new_app_stage, f"Offer {acc_status}", current_actor()),
                            )
                            record_audit(con, actor=current_actor(), action="save-offer", entity="offers", entity_id=off_id.strip(), details=acc_status)
                        st.success(f"Offer {off_id.strip()} saved ({acc_status}).", icon=":material/check_circle:")
                        st.rerun()
