"""PlacementQ — Executive Dashboard (Hirecentive-inspired SaaS overview & analytics)."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from app.design_system import (
    render_empty_state,
    render_info_row,
    render_kpi_row,
    render_page_header,
)
from app.ui_helpers import (
    current_actor,
    get_db,
    load_applications_df,
    load_audit_df,
    load_companies_df,
    load_events_df,
    load_jobs_df,
    load_offers_df,
    load_students_df,
    to_csv_text,
)
from core.engine import stage_conversion_analytics
from core.intelligence import (
    company_recruitment_performance,
    compute_placement_metrics,
    ctc_distribution_analysis,
    specialization_placement_analysis,
)

render_page_header(
    "Dashboard",
    "Live placement KPIs, recruitment deadlines, top recruiters, and cohort performance from your workspace database.",
    current_actor(),
)

con = get_db()
students = load_students_df(con)
companies = load_companies_df(con)
jobs = load_jobs_df(con)
apps = load_applications_df(con)
events = load_events_df(con)
offers = load_offers_df(con)
audit_df = load_audit_df(con, limit=12)

# Header toolbar: Overview / Analytics switch + Export
summary_export = pd.DataFrame(
    [
        {
            "total_students": len(students),
            "total_companies": len(companies),
            "total_jobs": len(jobs),
            "total_applications": len(apps),
            "offers_table_count": len(offers),
        }
    ]
)
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    dash_tab = st.segmented_control(
        "Dashboard view",
        ["Overview", "Analytics"],
        default="Overview",
        label_visibility="collapsed",
        key="home_dash_tab",
    )
    st.download_button(
        "Download",
        to_csv_text(summary_export),
        "placementq_dashboard_summary.csv",
        "text/csv",
        icon=":material/download:",
        type="primary",
        width="content",
    )

# Compute exact KPIs from database via intelligence engine
stu_records = students.to_dict("records") if len(students) else []
job_records = jobs.to_dict("records") if len(jobs) else []
app_records = apps.to_dict("records") if len(apps) else []
offer_records = offers.to_dict("records") if len(offers) else []

metrics = compute_placement_metrics(stu_records, job_records, app_records, offer_records)
spec_rows = specialization_placement_analysis(stu_records, app_records, offer_records)
comp_perf = company_recruitment_performance(job_records, app_records, offer_records)
ctc_dist = ctc_distribution_analysis(offer_records, job_records)

render_kpi_row(
    [
        {
            "label": "Total Students",
            "value": f"{metrics['total_students']:,}",
            "tone": "blue",
            "icon": "users",
            "subtitle": f"{len(spec_rows)} specializations",
        },
        {
            "label": "Students Placed",
            "value": f"{metrics['unique_students_placed']:,}",
            "tone": "green",
            "icon": "target",
            "delta": f"{metrics['offers_received']} offers · {metrics['pending_offers']} pending" if metrics["offers_received"] else None,
            "subtitle": f"{metrics['unique_students_with_offers']} with offers ({metrics['multiple_offer_students']} multi-offer)",
        },
        {
            "label": "Placement Rate",
            "value": f"{metrics['placement_rate_pct']:.1f}%",
            "tone": "orange",
            "icon": "trending",
            "subtitle": f"Offer reach: {metrics['offer_reach_rate_pct']:.1f}% of cohort",
        },
        {
            "label": "Active Jobs",
            "value": f"{metrics['active_jobs']:,}",
            "tone": "purple",
            "icon": "briefcase",
            "subtitle": f"{metrics['total_jobs']} total roles · {len(companies)} companies",
        },
    ]
)

if dash_tab == "Overview":
    # Quick Actions bar
    with st.container(border=True):
        st.subheader("Quick actions", icon=":material/bolt:")
        st.caption("Jump directly to core placement workflows.")
        qa1, qa2, qa3, qa4, qa5 = st.columns(5)
        if qa1.button("Add Student", icon=":material/person_add:", width="stretch", key="qa_add_stu"):
            st.session_state["students_section"] = "Resume parser & linkage"
            st.switch_page("app_pages/students_resumes.py")
        if qa2.button("Import Students", icon=":material/upload_file:", width="stretch", key="qa_imp_stu"):
            st.session_state["students_section"] = "Bulk import"
            st.switch_page("app_pages/students_resumes.py")
        if qa3.button("Add Company", icon=":material/add_business:", width="stretch", key="qa_add_co"):
            st.session_state["companies_section"] = "Add company"
            st.switch_page("app_pages/companies.py")
        if qa4.button("Add Job", icon=":material/work_outline:", width="stretch", key="qa_add_job"):
            st.session_state["jobs_section"] = "Manual role & bulk CSV"
            st.switch_page("app_pages/jobs_eligibility.py")
        if qa5.button("Record Application", icon=":material/add_task:", width="stretch", key="qa_rec_app"):
            st.session_state["tracker_section"] = "Application Pipeline"
            st.switch_page("app_pages/job_tracker_pipeline.py")

    # 3-column operational highlights: Upcoming Deadlines | Top Recruiters | Needs Attention
    c1, c2, c3 = st.columns(3)

    with c1:
        with st.container(border=True):
            st.subheader("Upcoming deadlines", icon=":material/schedule:")
            st.caption("Active roles with application deadlines")
            today = date.today()
            upcoming_rows = []
            if len(jobs):
                app_counts = apps.groupby("job_id").size().to_dict() if len(apps) else {}
                for j in jobs.to_dict("records"):
                    dl_str = str(j.get("application_deadline") or "").strip()
                    if not dl_str or str(j.get("status") or "Active") != "Active":
                        continue
                    try:
                        dl_date = date.fromisoformat(dl_str[:10])
                        days_left = (dl_date - today).days
                        if days_left >= 0:
                            upcoming_rows.append((days_left, j, int(app_counts.get(j["job_id"], 0))))
                    except ValueError:
                        continue
            upcoming_rows.sort(key=lambda x: x[0])
            if not upcoming_rows:
                st.info("No upcoming job deadlines configured. Set deadlines in Jobs & Eligibility.")
            else:
                for days_left, j, cnt in upcoming_rows[:4]:
                    tone = "red" if days_left <= 3 else ("orange" if days_left <= 7 else "blue")
                    badge = "Today" if days_left == 0 else f"{days_left}d left"
                    render_info_row(
                        str(j.get("title") or j["job_id"]),
                        f"{j.get('company') or 'Company'} · {cnt} applied",
                        right_badge=badge,
                        tone=tone,
                    )

    with c2:
        with st.container(border=True):
            st.subheader("Top recruiters", icon=":material/apartment:")
            st.caption("Companies ranked by accepted & offered hires")
            top_cos = [c for c in comp_perf if c["offers"] > 0]
            if not top_cos:
                st.info("No offers or placements recorded yet.")
            else:
                for c in top_cos[:4]:
                    ctc_text = f"Avg {c['avg_ctc_lpa']} LPA" if c.get("avg_ctc_lpa") is not None else "CTC not set"
                    render_info_row(
                        c["company"],
                        f"{ctc_text} · {c['conversion_pct']}% conv",
                        right_badge=f"{c['offers']} offers ({c['accepted']} acc)",
                        tone="green",
                    )

    with c3:
        with st.container(border=True):
            st.subheader("Needs attention", icon=":material/warning:")
            st.caption("Specializations below 75% accepted placement rate")
            dept_alerts = [r for r in spec_rows if r["placement_rate_pct"] < 75.0]
            dept_alerts.sort(key=lambda x: x["placement_rate_pct"])
            if not dept_alerts:
                st.info("No specialization alerts (or no students added yet).")
            else:
                for r in dept_alerts[:4]:
                    tone = "red" if r["placement_rate_pct"] < 40 else "orange"
                    render_info_row(
                        r["specialization"],
                        f"{r['placed_students']} / {r['total_students']} placed ({r['students_with_offers']} w/ offers)",
                        right_badge=f"{r['placement_rate_pct']:.1f}%",
                        tone=tone,
                    )

    # Bottom row: Department-wise status + Recent Activity
    b_left, b_right = st.columns([3, 2])
    with b_left:
        with st.container(border=True):
            st.subheader("Department-wise placement status", icon=":material/school:")
            if not spec_rows:
                st.info("Add students to view specialization-wise placement metrics.")
            else:
                dept_df = pd.DataFrame(
                    [
                        {
                            "Specialization": r["specialization"],
                            "Total": r["total_students"],
                            "Placed": r["placed_students"],
                            "With Offers": r["students_with_offers"],
                            "Placement %": r["placement_rate_pct"],
                        }
                        for r in spec_rows
                    ]
                )
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "axis"},
                        "legend": {"data": ["Total", "Placed", "With Offers"]},
                        "dataset": {"source": dept_df.to_dict("records")},
                        "xAxis": {"type": "category"},
                        "yAxis": {"type": "value", "minInterval": 1},
                        "series": [
                            {"name": "Total", "type": "bar", "encode": {"x": "Specialization", "y": "Total"}, "itemStyle": {"color": "#93C5FD", "borderRadius": [4, 4, 0, 0]}},
                            {"name": "With Offers", "type": "bar", "encode": {"x": "Specialization", "y": "With Offers"}, "itemStyle": {"color": "#F59E0B", "borderRadius": [4, 4, 0, 0]}},
                            {"name": "Placed", "type": "bar", "encode": {"x": "Specialization", "y": "Placed"}, "itemStyle": {"color": "#10B981", "borderRadius": [4, 4, 0, 0]}},
                        ],
                    },
                    alt="Department-wise total vs placed students",
                )
                st.dataframe(dept_df, hide_index=True, width="stretch", alt="Department-wise placement table")

    with b_right:
        with st.container(border=True):
            st.subheader("Recent recruitment activity", icon=":material/history:")
            if not len(audit_df):
                st.info("No recruitment activity recorded yet.")
            else:
                for row in audit_df.head(6).to_dict("records"):
                    render_info_row(
                        f"{row.get('action', '')} · {row.get('entity', '')}",
                        f"ID: {row.get('entity_id') or '-'} · By {row.get('actor') or 'system'}",
                        right_badge=str(row.get("occurred_at") or "")[:10],
                        tone="gray",
                    )

else:
    # Analytics view
    if not len(apps):
        render_empty_state(
            "No application data for analytics",
            "Record applications or import placement records to view funnel, trend, and recruiter charts.",
            icon=":material/analytics:",
        )
    else:
        col1, col2 = st.columns(2)
        with col1:
            with st.container(border=True):
                st.subheader("Placement funnel", icon=":material/filter_alt:")
                conv = stage_conversion_analytics(apps.to_dict("records"), events.to_dict("records") if len(events) else [])
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "axis"},
                        "dataset": {"source": conv},
                        "xAxis": {"type": "category", "axisLabel": {"rotate": 20}},
                        "yAxis": {"type": "value", "minInterval": 1},
                        "series": [
                            {
                                "type": "bar",
                                "encode": {"x": "stage", "y": "reached_count"},
                                "itemStyle": {"color": "#2563EB", "borderRadius": [4, 4, 0, 0]},
                            }
                        ],
                    },
                    alt="Placement funnel reach across stages",
                )

        with col2:
            with st.container(border=True):
                st.subheader("Salary & CTC distribution", icon=":material/payments:")
                if ctc_dist["count"]:
                    st.caption(
                        f"Min: {ctc_dist['min_lpa']}L · Median: {ctc_dist['median_lpa']}L · "
                        f"Mean: {ctc_dist['mean_lpa']}L · Max: {ctc_dist['max_lpa']}L"
                    )
                    st.echarts_chart(
                        {
                            "tooltip": {"trigger": "axis"},
                            "dataset": {"source": ctc_dist["bands"]},
                            "xAxis": {"type": "category"},
                            "yAxis": {"type": "value", "minInterval": 1},
                            "series": [
                                {
                                    "type": "bar",
                                    "encode": {"x": "band", "y": "count"},
                                    "itemStyle": {"color": "#7C3AED", "borderRadius": [4, 4, 0, 0]},
                                }
                            ],
                        },
                        alt="Salary and CTC band distribution",
                    )
                else:
                    st.info("No offer CTC values recorded yet.")

        col3, col4 = st.columns(2)
        with col3:
            with st.container(border=True):
                st.subheader("Application & offer trend", icon=":material/show_chart:")
                trend_df = apps.copy()
                trend_df["month"] = pd.to_datetime(trend_df["applied_at"], errors="coerce").dt.to_period("M").astype(str)
                trend_df = trend_df[trend_df["month"] != "NaT"]
                if len(trend_df):
                    monthly = (
                        trend_df.groupby("month")
                        .agg(
                            applications=("application_id", "count"),
                            offers=("stage", lambda s: int(s.astype(str).str.lower().isin({"offer", "accepted"}).sum())),
                        )
                        .reset_index()
                        .sort_values("month")
                    )
                    st.echarts_chart(
                        {
                            "tooltip": {"trigger": "axis"},
                            "legend": {"data": ["applications", "offers"]},
                            "dataset": {"source": monthly.to_dict("records")},
                            "xAxis": {"type": "category"},
                            "yAxis": {"type": "value", "minInterval": 1},
                            "series": [
                                {"name": "applications", "type": "line", "encode": {"x": "month", "y": "applications"}, "smooth": True, "itemStyle": {"color": "#2563EB"}},
                                {"name": "offers", "type": "line", "encode": {"x": "month", "y": "offers"}, "smooth": True, "itemStyle": {"color": "#10B981"}},
                            ],
                        },
                        alt="Monthly applications and offers trend",
                    )
                else:
                    st.info("No valid timestamps on applications to plot monthly trends.")

        with col4:
            with st.container(border=True):
                st.subheader("Offer & acceptance summary", icon=":material/verified:")
                with st.container(horizontal=True):
                    st.metric("Offers received", metrics["offers_received"], border=True)
                    st.metric("Accepted", metrics["accepted_offers"], border=True)
                    st.metric("Pending", metrics["pending_offers"], border=True)
                    st.metric("Acceptance rate", f"{metrics['offer_acceptance_pct']}%", border=True)
                if comp_perf:
                    st.dataframe(pd.DataFrame(comp_perf).head(8), hide_index=True, width="stretch", alt="Company recruitment performance")
