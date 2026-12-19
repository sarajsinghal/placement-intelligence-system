"""PlacementQ — Recruitment Calendar workspace."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_info_row, render_kpi_row, render_page_header
from app.ui_helpers import (
    current_actor,
    get_db,
    load_jobs_df,
    load_offers_df,
    load_recruitment_events_df,
)
from core.storage import record_audit

render_page_header(
    "Recruitment Calendar",
    "Unified schedule of application deadlines, assessments, group discussions, interviews, and offer deadlines.",
    current_actor(),
)

con = get_db()
jobs = load_jobs_df(con)
offers = load_offers_df(con)
cal_events = load_recruitment_events_df(con)

# Build unified schedule from jobs, offers, and recruitment_events
items: list[dict] = []
for j in jobs.to_dict("records"):
    dl = str(j.get("application_deadline") or "").strip()
    if dl:
        items.append(
            {
                "date": dl[:10],
                "time": "23:59",
                "type": "Application Deadline",
                "title": f"{j.get('title') or j['job_id']} deadline",
                "company": j.get("company") or "",
                "job_id": j["job_id"],
                "location": j.get("location") or "Online",
                "source": "Jobs",
            }
        )

for o in offers.to_dict("records"):
    odl = str(o.get("offer_deadline") or "").strip()
    if odl:
        items.append(
            {
                "date": odl[:10],
                "time": "18:00",
                "type": "Offer Deadline",
                "title": f"Offer {o['offer_id']} ({o['student_id']})",
                "company": o["job_id"],
                "job_id": o["job_id"],
                "location": o.get("acceptance_status") or "Pending",
                "source": "Offers",
            }
        )

for ev in cal_events.to_dict("records"):
    items.append(
        {
            "date": str(ev.get("event_date") or "")[:10],
            "time": str(ev.get("event_time") or "—"),
            "type": str(ev.get("event_type") or "Other"),
            "title": str(ev.get("title") or ""),
            "company": str(ev.get("company") or ""),
            "job_id": str(ev.get("job_id") or ""),
            "location": str(ev.get("location_or_link") or ""),
            "source": "Scheduled Event",
        }
    )

cal_df = pd.DataFrame(items).sort_values(["date", "time"]) if items else pd.DataFrame()
today_str = date.today().isoformat()
upcoming_cnt = int((cal_df["date"] >= today_str).sum()) if len(cal_df) else 0
interviews_cnt = int(cal_df["type"].isin(["Group Discussion", "Personal Interview", "Assessment"]).sum()) if len(cal_df) else 0
deadlines_cnt = int(cal_df["type"].isin(["Application Deadline", "Offer Deadline"]).sum()) if len(cal_df) else 0

render_kpi_row(
    [
        {"label": "Total Scheduled Items", "value": f"{len(cal_df)}", "tone": "blue", "icon": "briefcase"},
        {"label": "Upcoming Events", "value": f"{upcoming_cnt}", "tone": "green", "icon": "check"},
        {"label": "Assessments & Interviews", "value": f"{interviews_cnt}", "tone": "purple", "icon": "users"},
        {"label": "Deadlines", "value": f"{deadlines_cnt}", "tone": "orange", "icon": "trending"},
    ]
)

col_sched, col_form = st.columns([3, 2])
with col_sched:
    with st.container(border=True):
        st.subheader("Schedule", icon=":material/calendar_month:")
        if not len(cal_df):
            render_empty_state(
                "No recruitment events scheduled",
                "Add job deadlines, offer deadlines, or schedule assessments/interviews using the form on the right.",
                icon=":material/event_available:",
            )
        else:
            with st.container(horizontal=True):
                window = st.segmented_control("Timeframe", ["Upcoming", "All", "Past"], default="Upcoming", key="cal_window")
                types = sorted(cal_df["type"].unique().tolist())
                type_filter = st.multiselect("Event types", types, default=types, key="cal_types")

            view = cal_df[cal_df["type"].isin(type_filter)]
            if window == "Upcoming":
                view = view[view["date"] >= today_str]
            elif window == "Past":
                view = view[view["date"] < today_str]

            if not len(view):
                st.info("No events match the selected timeframe and filters.")
            else:
                for row in view.to_dict("records"):
                    tone = "red" if "Deadline" in row["type"] else ("purple" if "Interview" in row["type"] or "Discussion" in row["type"] else "blue")
                    render_info_row(
                        f"{row['date']} · {row['title']}",
                        f"{row['type']} · {row['company'] or 'General'} · {row['location'] or 'TBD'}",
                        right_badge=row["time"],
                        tone=tone,
                    )
                st.dataframe(view, hide_index=True, width="stretch", alt="Recruitment calendar table")

with col_form:
    with st.container(border=True):
        st.subheader("Schedule recruitment event", icon=":material/event_note:")
        job_choices = ["<None>"] + (jobs["job_id"].tolist() if len(jobs) else [])
        with st.form("cal_event_form"):
            ev_title = st.text_input("Event title *", placeholder="e.g. FinCorp GD Round 1")
            ev_type = st.selectbox(
                "Event type",
                ["Assessment", "Group Discussion", "Personal Interview", "Pre-Placement Talk", "Application Deadline", "Offer Deadline", "Other"],
            )
            c1, c2 = st.columns(2)
            ev_date = c1.date_input("Date *")
            ev_time = c2.text_input("Time", value="10:00 AM")
            ev_job = st.selectbox("Linked job (optional)", job_choices)
            ev_company = st.text_input("Company")
            ev_loc = st.text_input("Location / meeting link")
            ev_notes = st.text_area("Notes", height=70)
            if st.form_submit_button("Add to calendar", type="primary"):
                if not ev_title.strip():
                    st.error("Event title is required.")
                else:
                    linked_jid = None if ev_job == "<None>" else ev_job
                    with con:
                        con.execute(
                            """
                            INSERT INTO recruitment_events(title, event_type, event_date, event_time, job_id, company, location_or_link, notes)
                            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                ev_title.strip(),
                                ev_type,
                                ev_date.isoformat(),
                                ev_time.strip(),
                                linked_jid,
                                ev_company.strip() or None,
                                ev_loc.strip() or None,
                                ev_notes.strip() or None,
                            ),
                        )
                        record_audit(con, actor=current_actor(), action="schedule-event", entity="recruitment_events", entity_id=ev_title.strip())
                    st.success("Event added to recruitment calendar.", icon=":material/check_circle:")
                    st.rerun()
