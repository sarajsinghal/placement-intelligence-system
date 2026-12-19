"""PlacementQ — Placement Intelligence, Readiness, Recruitment Insights & Reporting."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_kpi_row, render_page_header
from app.ui_helpers import (
    current_actor,
    get_database_config,
    get_db,
    load_applications_df,
    load_events_df,
    load_feedback_df,
    load_jobs_df,
    load_offers_df,
    load_resumes_df,
    load_students_df,
    render_import_result,
    to_csv_text,
    to_xlsx_bytes,
)
from core.engine import (
    assess_eligibility,
    descriptive_root_causes,
    funnel_summary,
    rejection_breakdown,
    stage_conversion_analytics,
    student_feedback_summary,
)
from core.importers import import_feedback_df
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
from core.storage import record_audit

render_page_header(
    "Reports & Insights",
    "Placement intelligence, readiness scoring, skill-gap diagnostics, recruitment insights, and PDF/CSV/XLSX reports.",
    current_actor(),
)

db_config = get_database_config()
con = get_db(db_config)
students = load_students_df(con)
jobs = load_jobs_df(con)
feedback = load_feedback_df(con)
apps = load_applications_df(con)
events = load_events_df(con)
offers = load_offers_df(con)
resumes = load_resumes_df(con)

# Global Intelligence Filters
with st.container(horizontal=True, vertical_alignment="bottom"):
    specs = ["All"] + sorted(students["specialization"].dropna().astype(str).unique().tolist()) if len(students) else ["All"]
    f_spec = st.selectbox("Specialization", specs, key="rep_filter_spec")
    comps = ["All"] + sorted([c for c in jobs["company"].dropna().astype(str).unique() if c.strip()]) if len(jobs) else ["All"]
    f_comp = st.selectbox("Company", comps, key="rep_filter_comp")
    f_cycle = st.selectbox("Recruitment cycle", ["All", "Active", "Closed"], key="rep_filter_cycle")
    years = ["All"]
    if len(apps):
        app_years = sorted(pd.to_datetime(apps["applied_at"], errors="coerce").dropna().dt.year.astype(str).unique().tolist(), reverse=True)
        years += app_years
    f_year = st.selectbox("Academic / application year", years, key="rep_filter_year")

# Apply filters consistently across students, jobs, apps, offers, events
f_students = students.copy()
if f_spec != "All" and len(f_students):
    f_students = f_students[f_students["specialization"].astype(str) == f_spec]

f_jobs = jobs.copy()
if f_comp != "All" and len(f_jobs):
    f_jobs = f_jobs[f_jobs["company"].astype(str) == f_comp]
if f_cycle != "All" and len(f_jobs):
    f_jobs = f_jobs[f_jobs["status"].fillna("Active").astype(str) == f_cycle]

stu_id_set = set(f_students["student_id"].astype(str)) if len(f_students) else set()
job_id_set = set(f_jobs["job_id"].astype(str)) if len(f_jobs) else set()

f_apps = apps.copy()
if len(f_apps):
    if f_spec != "All":
        f_apps = f_apps[f_apps["student_id"].astype(str).isin(stu_id_set)]
    if f_comp != "All" or f_cycle != "All":
        f_apps = f_apps[f_apps["job_id"].astype(str).isin(job_id_set)]
    if f_year != "All":
        f_apps = f_apps[pd.to_datetime(f_apps["applied_at"], errors="coerce").dt.year.astype(str) == f_year]

app_id_set = set(f_apps["application_id"].astype(str)) if len(f_apps) else set()
f_events = events[events["application_id"].astype(str).isin(app_id_set)] if len(events) else events
f_offers = offers[offers["application_id"].astype(str).isin(app_id_set)] if len(offers) else offers

stu_recs = f_students.to_dict("records") if len(f_students) else []
job_recs = f_jobs.to_dict("records") if len(f_jobs) else []
app_recs = f_apps.to_dict("records") if len(f_apps) else []
offer_recs = f_offers.to_dict("records") if len(f_offers) else []
event_recs = f_events.to_dict("records") if len(f_events) else []

metrics = compute_placement_metrics(stu_recs, job_recs, app_recs, offer_recs)
fb_summary = student_feedback_summary(feedback.to_dict("records") if len(feedback) else [])
conv_list = stage_conversion_analytics(app_recs, event_recs)
spec_rows = specialization_placement_analysis(stu_recs, app_recs, offer_recs)
comp_rows = company_recruitment_performance(job_recs, app_recs, offer_recs)
ctc_dist = ctc_distribution_analysis(offer_recs, job_recs)
rec_insights = generate_recruitment_insights(stu_recs, job_recs, app_recs, offer_recs)

resume_by_stu: dict[str, str] = {}
if len(resumes):
    for r in resumes.to_dict("records"):
        sid = str(r["student_id"])
        if sid not in resume_by_stu and r.get("extracted_text"):
            resume_by_stu[sid] = str(r["extracted_text"])

skill_gaps = cohort_skill_gap_report(stu_recs, job_recs, resume_by_stu)

render_kpi_row(
    [
        {"label": "Placement Rate (Accepted)", "value": f"{metrics['placement_rate_pct']:.1f}%", "tone": "green", "icon": "target", "subtitle": f"{metrics['unique_students_placed']} / {metrics['total_students']} unique students"},
        {"label": "App to Shortlist", "value": f"{metrics['app_to_shortlist_pct']:.1f}%", "tone": "blue", "icon": "trending", "subtitle": f"{metrics['shortlisted_applications']} / {metrics['total_applications']} apps"},
        {"label": "Shortlist to Offer", "value": f"{metrics['shortlist_to_offer_pct']:.1f}%", "tone": "purple", "icon": "award", "subtitle": f"{metrics['offers_received']} offers ({metrics['pending_offers']} pending)"},
        {"label": "Offer Acceptance", "value": f"{metrics['offer_acceptance_pct']:.1f}%", "tone": "orange", "icon": "check", "subtitle": f"{metrics['accepted_offers']} accepted · {metrics['multiple_offer_students']} multi-offer"},
    ]
)

section = st.segmented_control(
    "Workspace",
    ["Cohort & rejection insights", "Readiness & skill gaps", "Faculty feedback", "Bulk feedback import", "Reports & exports"],
    default="Cohort & rejection insights",
    key="insights_section",
)

if section == "Readiness & skill gaps":
    if not stu_recs:
        render_empty_state("No students match filters", "Add students or adjust filters to compute readiness and skill-gap diagnostics.", icon=":material/psychology:")
    else:
        readiness_list = [
            assess_student_readiness(
                s,
                feedback_info=fb_summary.get(str(s["student_id"]), {}),
                has_resume=str(s["student_id"]) in resume_by_stu,
                resume_text=resume_by_stu.get(str(s["student_id"]), ""),
            )
            for s in stu_recs
        ]
        need_int = [r for r in readiness_list if r["needs_intervention"]]

        with st.container(horizontal=True):
            st.metric("Placement Ready (>=75)", sum(1 for r in readiness_list if r["tier"] == "Placement Ready"), border=True)
            st.metric("Developing (55-74)", sum(1 for r in readiness_list if r["tier"] == "Developing"), border=True)
            st.metric("Needs Intervention", len(need_int), border=True)

        st.caption("Advisory readiness scores are transparent, rule-based indicators and are never used for mandatory eligibility or hiring decisions.")

        col_gap, col_int = st.columns(2)
        with col_gap:
            with st.container(border=True):
                st.subheader("Cohort skill-gap report", icon=":material/build:")
                if skill_gaps:
                    gap_df = pd.DataFrame(skill_gaps)
                    st.dataframe(gap_df, hide_index=True, width="stretch", alt="Cohort skill gap report")
                else:
                    st.info("No preferred skills defined on active jobs.")

        with col_int:
            with st.container(border=True):
                st.subheader("Students requiring faculty intervention", icon=":material/support_agent:")
                if need_int:
                    int_df = pd.DataFrame(
                        [
                            {
                                "student_id": r["student_id"],
                                "name": r["name"],
                                "score": r["readiness_score"],
                                "flags": "; ".join(r["intervention_flags"]),
                                "next_step": r["recommendations"][0] if r["recommendations"] else "",
                            }
                            for r in sorted(need_int, key=lambda x: x["readiness_score"])
                        ]
                    )
                    st.dataframe(int_df, hide_index=True, width="stretch", alt="Students requiring faculty intervention")
                else:
                    st.success("No students currently flagged for urgent intervention.")

        with st.container(border=True):
            st.subheader("Explainable recruitment intelligence", icon=":material/lightbulb:")
            for line in rec_insights["insights"]:
                st.markdown(f"- {line}")
            if rec_insights["eligibility_bottlenecks"]:
                st.markdown("**Recurring eligibility bottlenecks:**")
                st.dataframe(pd.DataFrame(rec_insights["eligibility_bottlenecks"]), hide_index=True, width="stretch", alt="Recurring eligibility bottlenecks")

elif section == "Faculty feedback":
    col_form, col_table = st.columns([2, 3])
    with col_form:
        with st.container(border=True):
            st.subheader("Submit faculty feedback", icon=":material/rate_review:")
            if not len(students):
                st.info("Add students first before submitting faculty feedback.")
            else:
                with st.form("faculty_feedback_form"):
                    sid = st.selectbox("Student", students["student_id"].tolist(), key="fb_sid")
                    faculty_id = st.text_input("Faculty ID *", value=current_actor())
                    fb_date = st.date_input("Evaluation date")
                    comm = st.slider("Communication (1-5)", min_value=1.0, max_value=5.0, value=3.5, step=0.5)
                    team = st.slider("Teamwork (1-5)", min_value=1.0, max_value=5.0, value=3.5, step=0.5)
                    comments = st.text_area("Coaching notes / observations", height=100)
                    if st.form_submit_button("Save evaluation", type="primary"):
                        if not faculty_id.strip():
                            st.error("Faculty ID is required.")
                        else:
                            rubric_json = json.dumps({"communication": comm, "teamwork": team})
                            with con:
                                con.execute(
                                    "INSERT INTO feedback(student_id, faculty_id, date, rubric_json, comments) VALUES(?, ?, ?, ?, ?)",
                                    (sid, faculty_id.strip(), fb_date.isoformat(), rubric_json, comments.strip()),
                                )
                                record_audit(con, actor=current_actor(), action="add-feedback", entity="feedback", entity_id=sid)
                            st.success(f"Feedback recorded for {sid}.", icon=":material/check_circle:")
                            st.rerun()

    with col_table:
        with st.container(border=True):
            st.subheader("Student readiness summary", icon=":material/psychology:")
            if not fb_summary:
                st.info("No faculty feedback evaluations recorded yet.")
            else:
                readiness_df = pd.DataFrame(
                    [
                        {
                            "student_id": sid,
                            "evaluations": info["feedback_count"],
                            "avg_communication": info["avg_communication"],
                            "avg_teamwork": info["avg_teamwork"],
                            "communication_band": info["communication_band"],
                        }
                        for sid, info in sorted(fb_summary.items())
                    ]
                )
                st.dataframe(readiness_df, hide_index=True, width="stretch", alt="Student communication readiness summary")

    if len(feedback):
        with st.container(border=True):
            st.subheader("Feedback log", icon=":material/list_alt:")
            st.dataframe(feedback, hide_index=True, width="stretch", alt="Faculty feedback log")

elif section == "Bulk feedback import":
    with st.container(border=True):
        st.subheader("Import faculty feedback (CSV / XLSX)", icon=":material/upload_file:")
        st.caption("Required columns: `student_id`, `communication`, `teamwork` (1–5 scale). Optional: `faculty_id`, `date`, `comments`.")
        fb_file = st.file_uploader("Upload faculty_feedback file", type=["csv", "xlsx"], key="bulk_fb_upload")
        if fb_file is not None:
            df_f = pd.read_csv(fb_file) if fb_file.name.lower().endswith(".csv") else pd.read_excel(fb_file)
            st.dataframe(df_f.head(50), hide_index=True, width="stretch", alt="Faculty feedback preview")
            if st.button("Validate & import feedback", type="primary", key="btn_imp_fb"):
                res = import_feedback_df(con, df_f, actor=current_actor(), source_name=fb_file.name)
                render_import_result(res, "feedback")
                if res["imported"]:
                    st.rerun()

elif section == "Reports & exports":
    filter_desc = f"Spec={f_spec}, Company={f_comp}, Cycle={f_cycle}, Year={f_year}"
    with st.container(border=True):
        st.subheader("Executive PDF Intelligence Report", icon=":material/picture_as_pdf:")
        st.caption(
            f"{db_config.report_label} — "
            + f"Matches current dashboard KPIs and active filters ({filter_desc})."
        )
        pdf_bytes = generate_placement_pdf_report(
            metrics=metrics,
            spec_rows=spec_rows,
            company_rows=comp_rows,
            skill_gaps=skill_gaps,
            insights=rec_insights["insights"],
            dataset_label=db_config.report_label,
            filter_summary=filter_desc,
        )
        st.download_button(
            "Download Executive PDF Report",
            pdf_bytes,
            "placementq_intelligence_report.pdf",
            "application/pdf",
            type="primary",
            icon=":material/download:",
        )

    with st.container(border=True):
        st.subheader("Exportable placement datasets (CSV & XLSX)", icon=":material/download:")
        datasets = [
            ("Student records", f_students, "students_report"),
            ("Applications", f_apps, "applications_report"),
            ("Recruitment outcomes (stage events)", f_events, "recruitment_outcomes"),
            ("Offers", f_offers, "offers_report"),
            ("Faculty feedback", feedback, "faculty_feedback_report"),
            ("Skill-gap report", pd.DataFrame(skill_gaps), "skill_gap_report"),
        ]
        for label, df_item, fname in datasets:
            c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="center")
            c1.markdown(f"**{label}** ({len(df_item)} rows)")
            c2.download_button("CSV", to_csv_text(df_item), f"{fname}.csv", "text/csv", key=f"exp_csv_{fname}", width="stretch")
            c3.download_button(
                "XLSX",
                to_xlsx_bytes(df_item, label),
                f"{fname}.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"exp_xlsx_{fname}",
                width="stretch",
            )

        if len(f_jobs) and len(f_students):
            sel_j = st.selectbox("Select role for Job Eligibility export", f_jobs["job_id"].tolist(), key="rep_elig_job")
            j_row = f_jobs[f_jobs["job_id"] == sel_j].iloc[0]
            rules = json.loads(j_row["rules_json"] or "{}")
            elig_df = pd.DataFrame(
                [
                    {
                        "student_id": s["student_id"],
                        "name": s["name"],
                        "specialization": s.get("specialization") or "",
                        "classification": assess_eligibility(s, rules)["classification"],
                        "explanation": assess_eligibility(s, rules)["explanation"],
                    }
                    for s in stu_recs
                ]
            )
            c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="center")
            c1.markdown(f"**Job eligibility ({sel_j})** ({len(elig_df)} rows)")
            c2.download_button("CSV", to_csv_text(elig_df), f"eligibility_{sel_j}.csv", "text/csv", key="exp_elig_csv", width="stretch")
            c3.download_button(
                "XLSX",
                to_xlsx_bytes(elig_df, "Eligibility"),
                f"eligibility_{sel_j}.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="exp_elig_xlsx",
                width="stretch",
            )

else:
    if not app_recs:
        render_empty_state(
            "Application outcome data needed",
            "Record or import applications (or adjust filters) to view cohort outcomes and rejection patterns.",
            icon=":material/insights:",
        )
    else:
        student_map = {s["student_id"]: s for s in stu_recs}
        rows = []
        for app in app_recs:
            sid = str(app["student_id"])
            s = student_map.get(sid)
            if s:
                exp_years = s.get("experience_years")
                exp_band = (
                    "Unknown"
                    if exp_years is None or pd.isna(exp_years)
                    else ("Prior experience" if float(exp_years) > 0 else "No prior experience")
                )
                comm_band = fb_summary.get(sid, {}).get("communication_band", "No Feedback")
                rows.append(
                    {
                        "specialization": s.get("specialization") or "Unknown",
                        "experience_band": exp_band,
                        "communication_band": comm_band,
                        "outcome": app.get("stage", "unknown"),
                    }
                )

        if rows:
            report = descriptive_root_causes(rows)
            st.info(report["method"], icon=":material/info:")

            dims = list(report["dimensions"].items())
            cols = st.columns(len(dims))
            for col, (dim, items) in zip(cols, dims):
                with col:
                    with st.container(border=True):
                        st.markdown(f"**{dim.replace('_', ' ').title()}**")
                        st.dataframe(pd.DataFrame(items), hide_index=True, width="stretch", alt=f"{dim} cohort comparison")

            rej_rows = rejection_breakdown(app_recs, event_recs)
            with st.container(border=True):
                st.subheader("Structured rejection analysis", icon=":material/cancel:")
                if rej_rows:
                    rej_df = pd.DataFrame(rej_rows)
                    st.echarts_chart(
                        {
                            "tooltip": {"trigger": "axis"},
                            "dataset": {"source": rej_df.to_dict("records")},
                            "xAxis": {"type": "category", "axisLabel": {"rotate": 15}},
                            "yAxis": {"type": "value", "minInterval": 1},
                            "series": [
                                {
                                    "type": "bar",
                                    "encode": {"x": "rejection_reason", "y": "count"},
                                    "itemStyle": {"color": "#EF4444", "borderRadius": [4, 4, 0, 0]},
                                }
                            ],
                        },
                        alt="Rejected applications by structured reason",
                    )
                    st.dataframe(rej_df, hide_index=True, width="stretch", alt="Rejection reason breakdown")
                else:
                    st.caption("No rejected applications recorded yet.")

            st.download_button(
                "Download cohort & rejection summary JSON",
                json.dumps({"metrics": metrics, "cohort_report": report, "rejections": rej_rows}, indent=2),
                "cohort_insights_summary.json",
                "application/json",
                icon=":material/download:",
            )
