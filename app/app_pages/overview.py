"""PlacementQ — Executive Dashboard (Acadex + RecruitTrack refined light SaaS layout)."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from app.design_system import (
    render_empty_state,
    render_funnel_strip,
    render_info_row,
    render_job_cards,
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
    load_recruitment_events_df,
    load_students_df,
    to_csv_text,
    to_xlsx_bytes,
)
from core.intelligence import (
    company_recruitment_performance,
    compute_placement_metrics,
    ctc_distribution_analysis,
    specialization_placement_analysis,
)

render_page_header(
    "Dashboard",
    "Academic placement overview, recruitment funnel, active postings, and live hiring activity.",
    current_actor(),
)

con = get_db()
students = load_students_df(con)
companies = load_companies_df(con)
jobs = load_jobs_df(con)
apps = load_applications_df(con)
events = load_events_df(con)
offers = load_offers_df(con)
cal_events = load_recruitment_events_df(con)
audit_df = load_audit_df(con, limit=12)

stu_records = students.to_dict("records") if len(students) else []
job_records = jobs.to_dict("records") if len(jobs) else []
app_records = apps.to_dict("records") if len(apps) else []
offer_records = offers.to_dict("records") if len(offers) else []
event_records = events.to_dict("records") if len(events) else []

metrics = compute_placement_metrics(stu_records, job_records, app_records, offer_records)
spec_rows = specialization_placement_analysis(stu_records, app_records, offer_records)
comp_perf = company_recruitment_performance(job_records, app_records, offer_records)
ctc_dist = ctc_distribution_analysis(offer_records, job_records)

# Top action bar: View switch + Quick Actions + Exports
summary_export = pd.DataFrame([metrics])
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    dash_tab = st.segmented_control(
        "Dashboard view",
        ["Overview", "Analytics"],
        default="Overview",
        label_visibility="collapsed",
        key="home_dash_tab",
    )
    with st.container(horizontal=True):
        st.download_button(
            "Export CSV",
            to_csv_text(summary_export),
            "placementq_dashboard_summary.csv",
            "text/csv",
            icon=":material/download:",
            width="content",
        )
        st.download_button(
            "Export XLSX",
            to_xlsx_bytes(summary_export, "Dashboard"),
            "placementq_dashboard_summary.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/table_view:",
            type="primary",
            width="content",
        )

# TOP: Four KPI Cards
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

# Responsive Quick Actions strip (wraps cleanly on tablet without truncation)
with st.container(horizontal=True, vertical_alignment="center"):
    if st.button("Add Student", icon=":material/person_add:", width="content", key="qa_add_stu"):
        st.session_state["students_section"] = "Resume parser & linkage"
        st.switch_page("app_pages/students_resumes.py")
    if st.button("Import Students", icon=":material/upload_file:", width="content", key="qa_imp_stu"):
        st.session_state["students_section"] = "Bulk import"
        st.switch_page("app_pages/students_resumes.py")
    if st.button("Add Company", icon=":material/add_business:", width="content", key="qa_add_co"):
        st.session_state["companies_section"] = "Add company"
        st.switch_page("app_pages/companies.py")
    if st.button("Add Job", icon=":material/work_outline:", width="content", key="qa_add_job"):
        st.session_state["jobs_section"] = "Manual role & bulk CSV"
        st.switch_page("app_pages/jobs_eligibility.py")
    if st.button("Record Application", icon=":material/add_task:", width="content", key="qa_rec_app"):
        st.session_state["tracker_section"] = "Application Pipeline"
        st.switch_page("app_pages/job_tracker_pipeline.py")

# Build 5-stage RecruitTrack funnel: Applications -> Shortlisted -> Interviewed -> Offered -> Hired
reached_by_app: dict[str, set[str]] = {}
for a in app_records:
    aid = str(a.get("application_id"))
    reached_by_app[aid] = {str(a.get("stage") or "Applied").strip().lower()}
for ev in event_records:
    aid = str(ev.get("application_id"))
    if aid in reached_by_app and ev.get("stage"):
        reached_by_app[aid].add(str(ev["stage"]).strip().lower())

cnt_apps = len(app_records)
cnt_short = sum(1 for stgs in reached_by_app.values() if stgs & {"shortlisted", "screening", "assessment", "group discussion", "gd", "personal interview", "pi1", "pi2", "offer", "accepted"})
cnt_int = sum(1 for stgs in reached_by_app.values() if stgs & {"group discussion", "gd", "personal interview", "pi1", "pi2", "offer", "accepted"})
cnt_off = metrics["offers_received"]
cnt_hired = metrics["accepted_offers"]

funnel_steps = [
    {"label": "Applications", "count": cnt_apps, "pct": "100% baseline", "name": "Applications", "value": cnt_apps},
    {"label": "Shortlisted", "count": cnt_short, "pct": f"{round(100 * cnt_short / cnt_apps, 1) if cnt_apps else 0.0}% of apps", "name": "Shortlisted", "value": cnt_short},
    {"label": "Interviewed", "count": cnt_int, "pct": f"{round(100 * cnt_int / cnt_apps, 1) if cnt_apps else 0.0}% of apps", "name": "Interviewed", "value": cnt_int},
    {"label": "Offered", "count": cnt_off, "pct": f"{round(100 * cnt_off / cnt_apps, 1) if cnt_apps else 0.0}% of apps", "name": "Offered", "value": cnt_off},
    {"label": "Hired", "count": cnt_hired, "pct": f"{metrics['offer_acceptance_pct']:.1f}% of offers", "name": "Hired", "value": cnt_hired},
]

if dash_tab == "Overview":
    # MIDDLE ROW 1: Recruitment Funnel + Placement Performance
    m1_left, m1_right = st.columns(2)
    with m1_left:
        with st.container(border=True):
            st.subheader("Recruitment funnel", icon=":material/filter_alt:")
            st.caption("Applications → Shortlisted → Interviewed → Offered → Hired")
            if not cnt_apps:
                st.info("Record or import applications to view the recruitment funnel.")
            else:
                render_funnel_strip(funnel_steps)
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "item"},
                        "color": ["#2463C5", "#4B83DF", "#38BDF8", "#279B83", "#10B981"],
                        "series": [
                            {
                                "name": "Recruitment Funnel",
                                "type": "funnel",
                                "left": "12%",
                                "top": 12,
                                "bottom": 12,
                                "width": "72%",
                                "minSize": "22%",
                                "maxSize": "100%",
                                "sort": "none",
                                "gap": 3,
                                "label": {"show": True, "position": "inside", "formatter": "{b}: {c}"},
                                "data": [{"name": s["name"], "value": s["value"]} for s in funnel_steps],
                            }
                        ],
                    },
                    height=220,
                    alt="Five-stage recruitment funnel",
                )

    with m1_right:
        with st.container(border=True):
            st.subheader("Placement performance", icon=":material/show_chart:")
            st.caption("Monthly applications & offers trend")
            if not len(apps):
                st.info("Record applications to view placement performance trends.")
            else:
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
                            "legend": {"data": ["applications", "offers"], "bottom": 0},
                            "grid": {"top": 20, "bottom": 36, "left": 38, "right": 16},
                            "dataset": {"source": monthly.to_dict("records")},
                            "xAxis": {"type": "category"},
                            "yAxis": {"type": "value", "minInterval": 1},
                            "series": [
                                {"name": "applications", "type": "line", "encode": {"x": "month", "y": "applications"}, "smooth": True, "itemStyle": {"color": "#2463C5"}, "areaStyle": {"color": "rgba(36,99,197,0.08)"}},
                                {"name": "offers", "type": "line", "encode": {"x": "month", "y": "offers"}, "smooth": True, "itemStyle": {"color": "#279B83"}, "areaStyle": {"color": "rgba(39,155,131,0.10)"}},
                            ],
                        },
                        height=285,
                        alt="Monthly placement performance trend",
                    )
                else:
                    st.info("No valid timestamps on applications to plot monthly trends.")

    # MIDDLE ROW 2: Department-wise Placement Statistics + Company Recruitment Activity
    m2_left, m2_right = st.columns(2)
    with m2_left:
        with st.container(border=True):
            st.subheader("Department-wise placement", icon=":material/school:")
            st.caption("Total vs. placed students across specializations")
            if not spec_rows:
                st.info("Add students to view specialization-wise placement metrics.")
            else:
                dept_df = pd.DataFrame(
                    [
                        {
                            "Specialization": r["specialization"],
                            "Total": r["total_students"],
                            "Placed": r["placed_students"],
                            "Placement %": r["placement_rate_pct"],
                        }
                        for r in spec_rows
                    ]
                )
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "axis"},
                        "legend": {"data": ["Total", "Placed"], "bottom": 0},
                        "grid": {"top": 18, "bottom": 36, "left": 36, "right": 14},
                        "dataset": {"source": dept_df.to_dict("records")},
                        "xAxis": {"type": "category"},
                        "yAxis": {"type": "value", "minInterval": 1},
                        "series": [
                            {"name": "Total", "type": "bar", "encode": {"x": "Specialization", "y": "Total"}, "itemStyle": {"color": "#93C5FD", "borderRadius": [4, 4, 0, 0]}},
                            {"name": "Placed", "type": "bar", "encode": {"x": "Specialization", "y": "Placed"}, "itemStyle": {"color": "#279B83", "borderRadius": [4, 4, 0, 0]}},
                        ],
                    },
                    height=240,
                    alt="Department-wise total vs placed students",
                )

    with m2_right:
        with st.container(border=True):
            st.subheader("Company recruitment activity", icon=":material/apartment:")
            st.caption("Top recruiting partners by offers & conversion")
            active_cos = [c for c in comp_perf if c["applications"] > 0 or c["offers"] > 0]
            if not active_cos:
                st.info("No company recruitment activity recorded yet.")
            else:
                for c in active_cos[:5]:
                    ctc_txt = f"Avg {c['avg_ctc_lpa']}L" if c.get("avg_ctc_lpa") is not None else "CTC N/A"
                    render_info_row(
                        c["company"],
                        f"{c['applications']} apps · {ctc_txt} · {c['conversion_pct']}% conv",
                        right_badge=f"{c['offers']} offers",
                        tone="green" if c["offers"] > 0 else "blue",
                    )

    # LOWER: Active Job Postings + Recent Applications | Upcoming Recruitment Activities + Recent Placement Activity
    l_left, l_right = st.columns([3, 2])
    with l_left:
        with st.container(border=True):
            st.subheader("Active job postings", icon=":material/work:")
            app_counts = apps.groupby("job_id").size().to_dict() if len(apps) else {}
            active_jobs = [j for j in job_records if str(j.get("status") or "Active") == "Active"]
            if not active_jobs:
                st.info("No active job postings configured yet.")
            else:
                card_items = [
                    {
                        "title": str(j.get("title") or j["job_id"]),
                        "company": str(j.get("company") or "Company"),
                        "ctc": f"{j['ctc_lpa']} LPA" if j.get("ctc_lpa") is not None and not pd.isna(j.get("ctc_lpa")) else "CTC N/A",
                        "deadline": str(j.get("application_deadline") or "Open")[:10],
                        "applicants": int(app_counts.get(j["job_id"], 0)),
                        "status": "Active",
                    }
                    for j in active_jobs[:4]
                ]
                render_job_cards(card_items)

        with st.container(border=True):
            st.subheader("Recent applications", icon=":material/table_view:")
            if not len(apps):
                st.info("No applications recorded yet.")
            else:
                stu_names = dict(zip(students["student_id"], students["name"])) if len(students) else {}
                job_titles = dict(zip(jobs["job_id"], jobs["title"])) if len(jobs) else {}
                recent_apps = apps.head(10).copy()
                recent_apps["student"] = recent_apps["student_id"].map(lambda sid: f"{sid} · {stu_names.get(sid, '')}")
                recent_apps["role"] = recent_apps["job_id"].map(lambda jid: f"{jid} · {job_titles.get(jid, '')}")
                recent_apps["applied_date"] = recent_apps["applied_at"].astype(str).str.slice(0, 10)
                st.dataframe(
                    recent_apps[["application_id", "student", "role", "stage", "applied_date"]],
                    hide_index=True,
                    width="stretch",
                    alt="Recent applications table",
                )

    with l_right:
        with st.container(border=True):
            st.subheader("Upcoming recruitment activities", icon=":material/event:")
            today = date.today()
            upcoming_items: list[tuple[str, str, str, str, str]] = []
            for j in active_jobs:
                dl_str = str(j.get("application_deadline") or "").strip()
                if dl_str:
                    try:
                        days_left = (date.fromisoformat(dl_str[:10]) - today).days
                        if days_left >= 0:
                            tone = "red" if days_left <= 3 else ("orange" if days_left <= 7 else "blue")
                            upcoming_items.append((dl_str[:10], f"{j.get('title') or j['job_id']} deadline", str(j.get("company") or ""), f"{days_left}d left", tone))
                    except ValueError:
                        pass
            if len(cal_events):
                for ev in cal_events.to_dict("records"):
                    ev_dt = str(ev.get("event_date") or "")[:10]
                    if ev_dt >= today.isoformat():
                        upcoming_items.append((ev_dt, str(ev.get("title") or ""), f"{ev.get('event_type')} · {ev.get('event_time') or ''}", ev_dt, "purple"))
            upcoming_items.sort(key=lambda x: x[0])
            if not upcoming_items:
                st.info("No upcoming deadlines or recruitment events scheduled.")
            else:
                for _, title_txt, sub_txt, badge_txt, tone in upcoming_items[:5]:
                    render_info_row(title_txt, sub_txt, right_badge=badge_txt, tone=tone, schedule_style=True)

        with st.container(border=True):
            st.subheader("Recent placement activity", icon=":material/history:")
            if not len(audit_df):
                st.info("No recruitment activity recorded yet.")
            else:
                for row in audit_df.head(5).to_dict("records"):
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
            "Record applications or import placement records to view funnel, trend, and CTC charts.",
            icon=":material/analytics:",
        )
    else:
        col1, col2 = st.columns(2)
        with col1:
            with st.container(border=True):
                st.subheader("Recruitment funnel", icon=":material/filter_alt:")
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "item"},
                        "color": ["#2463C5", "#4B83DF", "#38BDF8", "#279B83", "#10B981"],
                        "series": [
                            {
                                "type": "funnel",
                                "left": "12%",
                                "top": 12,
                                "bottom": 12,
                                "width": "72%",
                                "sort": "none",
                                "label": {"show": True, "position": "inside", "formatter": "{b}: {c}"},
                                "data": [{"name": s["name"], "value": s["value"]} for s in funnel_steps],
                            }
                        ],
                    },
                    height=260,
                    alt="Recruitment funnel chart",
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
                                    "itemStyle": {"color": "#279B83", "borderRadius": [4, 4, 0, 0]},
                                }
                            ],
                        },
                        height=240,
                        alt="Salary and CTC band distribution",
                    )
                else:
                    st.info("No offer CTC values recorded yet.")

        col3, col4 = st.columns(2)
        with col3:
            with st.container(border=True):
                st.subheader("Department-wise outcomes", icon=":material/school:")
                if spec_rows:
                    st.dataframe(pd.DataFrame(spec_rows), hide_index=True, width="stretch", alt="Specialization placement outcomes")

        with col4:
            with st.container(border=True):
                st.subheader("Company recruitment performance", icon=":material/verified:")
                with st.container(horizontal=True):
                    st.metric("Offers received", metrics["offers_received"], border=True)
                    st.metric("Accepted", metrics["accepted_offers"], border=True)
                    st.metric("Pending", metrics["pending_offers"], border=True)
                    st.metric("Acceptance rate", f"{metrics['offer_acceptance_pct']}%", border=True)
                if comp_perf:
                    st.dataframe(pd.DataFrame(comp_perf).head(10), hide_index=True, width="stretch", alt="Company recruitment performance")
