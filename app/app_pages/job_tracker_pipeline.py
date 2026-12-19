"""PlacementQ — Job Tracker & Application Pipeline workspace."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_kpi_row, render_page_header
from app.ui_helpers import (
    current_actor,
    get_db,
    load_applications_df,
    load_events_df,
    load_jobs_df,
    load_students_df,
    render_import_result,
    to_csv_text,
)
from core.engine import (
    PIPELINE_STAGES,
    REJECTION_REASONS,
    assess_eligibility,
    funnel_summary,
    stage_conversion_analytics,
)
from core.importers import import_applications_df, import_selection_results_df
from core.storage import record_audit

render_page_header(
    "Job Tracker",
    "Track active/closed roles, manage 8 progression stages plus Rejected/Withdrawn outcomes, and import bulk selection results.",
    current_actor(),
)

con = get_db()
students = load_students_df(con)
jobs = load_jobs_df(con)
apps = load_applications_df(con)
events = load_events_df(con)

summary = funnel_summary(apps.to_dict("records") if len(apps) else [], events.to_dict("records") if len(events) else [])

render_kpi_row(
    [
        {"label": "Total Applications", "value": f"{summary['applications']}", "tone": "blue", "icon": "users"},
        {"label": "Offers Extended", "value": f"{summary['offers']}", "tone": "green", "icon": "award"},
        {"label": "Accepted Offers", "value": f"{summary['accepted']}", "tone": "purple", "icon": "check"},
        {"label": "Rejected / Withdrawn", "value": f"{summary['rejected'] + summary['withdrawn']}", "tone": "orange", "icon": "trending"},
    ]
)

section = st.segmented_control(
    "Workspace",
    ["Job Tracker", "Application Pipeline", "Bulk imports", "Conversion analytics"],
    default="Job Tracker",
    key="tracker_section",
)

if section == "Job Tracker":
    if not len(jobs):
        render_empty_state("No job roles tracked yet", "Create or import a job role in Jobs & Eligibility.", icon=":material/folder_open:")
    else:
        status_filter = st.pills("Role status", ["Active", "Closed", "On Hold"], selection_mode="multi", default=["Active", "Closed", "On Hold"], key="jt_status_filter")
        app_counts = apps.groupby("job_id").size().to_dict() if len(apps) else {}
        stu_records = students.to_dict("records") if len(students) else []

        tracker_rows = []
        for j in jobs.to_dict("records"):
            j_status = str(j.get("status") or "Active")
            if status_filter and j_status not in status_filter:
                continue
            rules = json.loads(j.get("rules_json") or "{}")
            elig_cnt = sum(1 for s in stu_records if assess_eligibility(s, rules)["classification"] == "eligible")
            tracker_rows.append(
                {
                    "job_id": j["job_id"],
                    "company": j.get("company") or "",
                    "title": j.get("title") or "",
                    "status": j_status,
                    "ctc_lpa": j.get("ctc_lpa"),
                    "application_deadline": j.get("application_deadline") or "—",
                    "applicants": int(app_counts.get(j["job_id"], 0)),
                    "eligible_candidates": elig_cnt,
                    "rule_version": f"v{int(j.get('version') or 1)}",
                }
            )
        t_df = pd.DataFrame(tracker_rows)
        st.dataframe(t_df, hide_index=True, width="stretch", alt="Job tracker table")

elif section == "Application Pipeline":
    if not len(students) or not len(jobs):
        render_empty_state(
            "Students and jobs required",
            "Add at least one student and one job role before recording nominations.",
            icon=":material/track_changes:",
        )
    else:
        col_nom, col_upd = st.columns(2)
        with col_nom:
            with st.container(border=True):
                st.subheader("Record nomination", icon=":material/add_task:")
                with st.form("app_nomination_form"):
                    sid = st.selectbox("Student", students["student_id"].tolist(), key="nom_sid")
                    jid = st.selectbox("Job", jobs["job_id"].tolist(), key="nom_jid")
                    suggested_id = f"APP-{sid}-{jid}"
                    app_id = st.text_input("Application ID *", value=suggested_id)
                    stage = st.selectbox("Initial stage", PIPELINE_STAGES, key="nom_stage")
                    if st.form_submit_button("Record nomination", type="primary"):
                        clean_id = app_id.strip()
                        if not clean_id:
                            st.error("Application ID cannot be empty.")
                        else:
                            try:
                                now_iso = pd.Timestamp.now().isoformat()
                                with con:
                                    job_ver_row = con.execute("SELECT version FROM jobs WHERE job_id=?", (jid,)).fetchone()
                                    job_ver = int(job_ver_row[0]) if job_ver_row else 1
                                    con.execute(
                                        """
                                        INSERT INTO applications(application_id, student_id, job_id, job_version, applied_at, stage)
                                        VALUES(?, ?, ?, ?, ?, ?)
                                        """,
                                        (clean_id, sid, jid, job_ver, now_iso, stage),
                                    )
                                    con.execute(
                                        """
                                        INSERT INTO stage_events(application_id, stage, result, occurred_at, actor)
                                        VALUES(?, ?, ?, ?, ?)
                                        """,
                                        (clean_id, stage, "Recorded", now_iso, current_actor()),
                                    )
                                    record_audit(con, actor=current_actor(), action="nomination", entity="application", entity_id=clean_id)
                                st.success(f"Nomination {clean_id} recorded.", icon=":material/check_circle:")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Could not save nomination (duplicate ID or student/job pair): {exc}")

        with col_upd:
            with st.container(border=True):
                st.subheader("Update stage / outcome", icon=":material/update:")
                if not len(apps):
                    st.info("Record a nomination first to update stages.")
                else:
                    selected_app = st.selectbox("Application ID", apps["application_id"].tolist(), key="upd_app_id")
                    cur_row = apps[apps["application_id"] == selected_app].iloc[0]
                    cur_stage = str(cur_row["stage"])
                    st.caption(f"Current stage: **{cur_stage}**")
                    with st.expander("Eligibility at application time vs current job rules"):
                        student_row = students[students["student_id"] == cur_row["student_id"]]
                        job_row = jobs[jobs["job_id"] == cur_row["job_id"]]
                        historical_version = int(cur_row.get("job_version") or 1)
                        historical_row = con.execute(
                            "SELECT rules_json FROM job_rule_versions WHERE job_id=? AND version=?",
                            (cur_row["job_id"], historical_version),
                        ).fetchone()
                        if student_row.empty:
                            st.info("The linked student record is unavailable; eligibility cannot be assessed.")
                        elif job_row.empty:
                            st.info("The linked job record is unavailable; eligibility cannot be assessed.")
                        elif not historical_row:
                            st.warning(
                                f"Historical rules v{historical_version} are unavailable. "
                                "Current-rule eligibility is shown separately."
                            )
                            current_rules = json.loads(job_row.iloc[0]["rules_json"] or "{}")
                            current_assessment = assess_eligibility(student_row.iloc[0].to_dict(), current_rules)
                            st.markdown(f"**Current rules (v{int(job_row.iloc[0]['version'] or 1)}):** {current_assessment['classification']}")
                            st.json(current_rules)
                        else:
                            historical_rules = json.loads(historical_row["rules_json"] or "{}")
                            current_rules = json.loads(job_row.iloc[0]["rules_json"] or "{}")
                            student_record = student_row.iloc[0].to_dict()
                            historical_assessment = assess_eligibility(student_record, historical_rules)
                            current_assessment = assess_eligibility(student_record, current_rules)
                            st.markdown(
                                f"**Application-time rules (v{historical_version}):** "
                                f"{historical_assessment['classification']} — "
                                f"{historical_assessment['explanation']}"
                            )
                            st.json(historical_rules)
                            st.markdown(
                                f"**Current rules (v{int(job_row.iloc[0]['version'] or 1)}):** "
                                f"{current_assessment['classification']} — "
                                f"{current_assessment['explanation']}"
                            )
                            st.json(current_rules)
                    new_stage = st.selectbox("New stage", PIPELINE_STAGES, index=PIPELINE_STAGES.index(cur_stage) if cur_stage in PIPELINE_STAGES else 0, key="upd_new_stage")
                    rej_reason = ""
                    if new_stage == "Rejected":
                        rej_reason = st.selectbox("Structured rejection reason", REJECTION_REASONS, key="upd_rej_reason")
                    note = st.text_input("Outcome / panel note (optional)", key="upd_note")
                    if st.button("Save stage transition", type="primary", key="btn_save_stage"):
                        if cur_stage == new_stage and not note.strip():
                            st.warning("Select a new stage or enter a note to record a stage event.")
                        else:
                            now_iso = pd.Timestamp.now().isoformat()
                            clean_rej = rej_reason if new_stage == "Rejected" else None
                            with con:
                                con.execute(
                                    """
                                    INSERT INTO stage_events(application_id, stage, result, rejection_reason, occurred_at, actor)
                                    VALUES(?, ?, ?, ?, ?, ?)
                                    """,
                                    (selected_app, new_stage, note.strip() or None, clean_rej, now_iso, current_actor()),
                                )
                                if clean_rej is not None:
                                    con.execute(
                                        "UPDATE applications SET stage=?, rejection_reason=? WHERE application_id=?",
                                        (new_stage, clean_rej, selected_app),
                                    )
                                else:
                                    con.execute(
                                        "UPDATE applications SET stage=? WHERE application_id=?",
                                        (new_stage, selected_app),
                                    )
                                # Auto-create offer record if stage reaches Offer or Accepted
                                if new_stage in {"Offer", "Accepted"}:
                                    existing_off = con.execute("SELECT offer_id FROM offers WHERE application_id=?", (selected_app,)).fetchone()
                                    if not existing_off:
                                        j_ctc = con.execute("SELECT ctc_lpa FROM jobs WHERE job_id=?", (cur_row["job_id"],)).fetchone()
                                        ctc_val = j_ctc[0] if j_ctc else None
                                        acc_st = "Accepted" if new_stage == "Accepted" else "Pending"
                                        con.execute(
                                            """
                                            INSERT INTO offers(offer_id, application_id, student_id, job_id, ctc_lpa, offer_date, acceptance_status)
                                            VALUES(?, ?, ?, ?, ?, ?, ?)
                                            """,
                                            (f"OFF-{selected_app}", selected_app, cur_row["student_id"], cur_row["job_id"], ctc_val, pd.Timestamp.now().date().isoformat(), acc_st),
                                        )
                                    elif new_stage == "Accepted":
                                        con.execute("UPDATE offers SET acceptance_status='Accepted' WHERE application_id=?", (selected_app,))
                                record_audit(con, actor=current_actor(), action="stage-update", entity="application", entity_id=selected_app, details=new_stage)
                            st.success(f"Updated {selected_app} to {new_stage}.", icon=":material/check_circle:")
                            st.rerun()

    if len(apps):
        with st.container(border=True):
            st.subheader("Applications & stage history", icon=":material/table_view:")
            st.dataframe(apps, hide_index=True, width="stretch", alt="Applications table")
            st.download_button(
                "Download applications CSV",
                to_csv_text(apps),
                "applications.csv",
                "text/csv",
                icon=":material/download:",
            )

elif section == "Bulk imports":
    col_a, col_b = st.columns(2)
    with col_a:
        with st.container(border=True):
            st.subheader("Import applications (CSV / XLSX)", icon=":material/upload_file:")
            st.caption("Required: `application_id`, `student_id`, `job_id`. Optional: `applied_at`, `stage`, `rejection_reason`.")
            app_file = st.file_uploader("Upload applications file", type=["csv", "xlsx"], key="bulk_apps_upload")
            if app_file is not None:
                df_a = pd.read_csv(app_file) if app_file.name.lower().endswith(".csv") else pd.read_excel(app_file)
                st.dataframe(df_a.head(30), hide_index=True, width="stretch", alt="Applications preview")
                if st.button("Validate & import applications", type="primary", key="btn_imp_apps"):
                    res = import_applications_df(con, df_a, actor=current_actor(), source_name=app_file.name)
                    render_import_result(res, "application")
                    if res["imported"]:
                        st.rerun()

    with col_b:
        with st.container(border=True):
            st.subheader("Import selection results (CSV / XLSX)", icon=":material/fact_check:")
            st.caption("Required: `application_id`, `stage`. Optional: `result`, `rejection_reason`, `occurred_at`.")
            res_file = st.file_uploader("Upload selection results file", type=["csv", "xlsx"], key="bulk_results_upload")
            if res_file is not None:
                df_r = pd.read_csv(res_file) if res_file.name.lower().endswith(".csv") else pd.read_excel(res_file)
                st.dataframe(df_r.head(30), hide_index=True, width="stretch", alt="Selection results preview")
                if st.button("Validate & import selection results", type="primary", key="btn_imp_results"):
                    res = import_selection_results_df(con, df_r, actor=current_actor(), source_name=res_file.name)
                    render_import_result(res, "selection result")
                    if res["imported"]:
                        st.rerun()

else:
    if not len(apps):
        render_empty_state("No pipeline data yet", "Record or import applications to view stage conversion and drop-off analytics.", icon=":material/insights:")
    else:
        conv_rows = stage_conversion_analytics(apps.to_dict("records"), events.to_dict("records") if len(events) else [])
        conv_df = pd.DataFrame(conv_rows)
        with st.container(border=True):
            st.subheader("Stage-to-stage conversion & drop-off", icon=":material/filter_alt:")
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "dataset": {"source": conv_rows},
                    "xAxis": {"type": "category", "axisLabel": {"rotate": 20}},
                    "yAxis": {"type": "value", "minInterval": 1},
                    "series": [
                        {
                            "name": "Reached",
                            "type": "bar",
                            "encode": {"x": "stage", "y": "reached_count"},
                            "itemStyle": {"color": "#2563EB", "borderRadius": [4, 4, 0, 0]},
                        }
                    ],
                },
                alt="Stage conversion reach chart",
            )
            st.dataframe(conv_df, hide_index=True, width="stretch", alt="Stage conversion table")
