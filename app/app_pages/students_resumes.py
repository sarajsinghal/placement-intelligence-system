"""PlacementQ — Students, Profiles, Bulk Imports & Resume Management page."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_kpi_row, render_page_header
from app.ui_helpers import (
    ROOT,
    current_actor,
    get_db,
    load_applications_df,
    load_feedback_df,
    load_jobs_df,
    load_resumes_df,
    load_students_df,
    render_import_result,
    to_csv_text,
    to_xlsx_bytes,
)
from core.engine import assess_eligibility, student_feedback_summary
from core.importers import import_students_df
from core.intelligence import assess_student_readiness
from core.pdf_ocr import extract_pdf_text
from core.resume_parser import extract_resume_fields
from core.storage import record_audit

render_page_header(
    "Students",
    "Student directory, individual profiles, eligibility & application history, bulk imports, and resume linkage.",
    current_actor(),
)

con = get_db()
students = load_students_df(con)
jobs = load_jobs_df(con)
apps = load_applications_df(con)
feedback = load_feedback_df(con)
resumes = load_resumes_df(con)
fb_summary = student_feedback_summary(feedback.to_dict("records") if len(feedback) else [])

render_kpi_row(
    [
        {"label": "Total Students", "value": f"{len(students)}", "tone": "blue", "icon": "users"},
        {"label": "Linked Resumes", "value": f"{len(resumes)}", "tone": "purple", "icon": "briefcase"},
        {"label": "Students Evaluated", "value": f"{len(fb_summary)}", "tone": "green", "icon": "check"},
        {"label": "Specializations", "value": f"{students['specialization'].dropna().nunique() if len(students) else 0}", "tone": "orange", "icon": "award"},
    ]
)

section = st.segmented_control(
    "Workspace",
    ["Student directory", "Student profile", "Bulk import", "Resume parser & linkage"],
    default="Student directory",
    key="students_section",
)

if section == "Student directory":
    if not len(students):
        render_empty_state(
            "No students in workspace",
            "Use 'Bulk import' to upload a student_profiles CSV/XLSX file, or add a candidate via 'Resume parser & linkage'.",
            icon=":material/group_add:",
        )
    else:
        resume_counts = resumes.groupby("student_id").size().to_dict() if len(resumes) else {}
        enriched = students.copy()
        enriched["resumes"] = enriched["student_id"].map(lambda sid: int(resume_counts.get(sid, 0)))
        enriched["comm_score"] = enriched["student_id"].map(lambda sid: fb_summary.get(sid, {}).get("avg_communication"))
        enriched["readiness_band"] = enriched["student_id"].map(
            lambda sid: fb_summary.get(sid, {}).get("communication_band", "No Feedback")
        )

        with st.container(horizontal=True, vertical_alignment="bottom"):
            q = st.text_input("Search students", placeholder="Name, ID, email, or skill", type="search", key="stu_search")
            specs = ["All"] + sorted(enriched["specialization"].dropna().astype(str).unique().tolist())
            spec_filter = st.selectbox("Specialization", specs, key="stu_spec_filter")
            band_filter = st.selectbox(
                "Communication band",
                ["All", "High (>=4.0)", "Developing (2.5-3.9)", "Needs Coaching (<2.5)", "No Feedback"],
                key="stu_band_filter",
            )

        view_df = enriched
        if q.strip():
            needle = q.strip()
            mask = (
                view_df["name"].astype(str).str.contains(needle, case=False, na=False)
                | view_df["student_id"].astype(str).str.contains(needle, case=False, na=False)
                | view_df["email"].astype(str).str.contains(needle, case=False, na=False)
                | view_df["skills"].astype(str).str.contains(needle, case=False, na=False)
            )
            view_df = view_df[mask]
        if spec_filter != "All":
            view_df = view_df[view_df["specialization"].astype(str) == spec_filter]
        if band_filter != "All":
            view_df = view_df[view_df["readiness_band"] == band_filter]

        display_cols = [
            "student_id", "name", "email", "specialization",
            "graduation_pct", "pgdm_pct", "experience_years",
            "comm_score", "readiness_band", "resumes", "skills",
        ]
        st.dataframe(
            view_df[display_cols],
            column_config={
                "student_id": "Student ID",
                "name": "Name",
                "email": "Email",
                "specialization": "Specialization",
                "graduation_pct": st.column_config.NumberColumn("Grad %", format="%.1f"),
                "pgdm_pct": st.column_config.NumberColumn("PGDM %", format="%.1f"),
                "experience_years": st.column_config.NumberColumn("Exp (yrs)", format="%.1f"),
                "comm_score": st.column_config.NumberColumn("Comm (1-5)", format="%.2f"),
                "readiness_band": "Readiness band",
                "resumes": st.column_config.NumberColumn("Resumes", format="%d"),
                "skills": "Skills",
            },
            hide_index=True,
            width="stretch",
            alt="Student directory with readiness and resume counts",
        )
        c1, c2 = st.columns([1, 1])
        c1.download_button("Export CSV", to_csv_text(view_df[display_cols]), "students_directory.csv", "text/csv", icon=":material/download:")
        c2.download_button(
            "Export XLSX",
            to_xlsx_bytes(view_df[display_cols], "Students"),
            "students_directory.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/table_view:",
        )

elif section == "Student profile":
    if not len(students):
        render_empty_state("No students available", "Import or add a student first to view their profile.", icon=":material/person:")
    else:
        stu_names = dict(zip(students["student_id"], students["name"]))
        selected_sid = st.selectbox(
            "Select student",
            students["student_id"].tolist(),
            format_func=lambda sid: f"{sid} · {stu_names.get(sid, '')}",
            key="stu_profile_select",
        )
        stu = students[students["student_id"] == selected_sid].iloc[0].to_dict()
        stu_fb = fb_summary.get(selected_sid, {})
        stu_resumes = resumes[resumes["student_id"] == selected_sid] if len(resumes) else resumes
        stu_apps = apps[apps["student_id"] == selected_sid] if len(apps) else apps

        col_l, col_r = st.columns([2, 3])
        with col_l:
            with st.container(border=True):
                st.subheader(str(stu["name"]), icon=":material/person:")
                st.caption(f"ID: {selected_sid} · {stu.get('specialization') or 'Specialization N/A'}")
                st.markdown(f"**Email:** {stu.get('email') or '—'}")
                st.markdown(f"**Graduation %:** {stu.get('graduation_pct') if stu.get('graduation_pct') is not None else '—'}")
                st.markdown(f"**PGDM %:** {stu.get('pgdm_pct') if stu.get('pgdm_pct') is not None else '—'}")
                st.markdown(f"**Experience (yrs):** {stu.get('experience_years') if stu.get('experience_years') is not None else '—'}")
                st.markdown(f"**Skills:** {stu.get('skills') or '—'}")
                st.markdown(f"**Communication readiness:** {stu_fb.get('communication_band', 'No Feedback')}")
                extra = json.loads(stu.get("profile_json") or "{}")
                if extra:
                    st.caption(f"Additional attributes: {json.dumps(extra)}")

            with st.container(border=True):
                readiness = assess_student_readiness(
                    stu,
                    feedback_info=stu_fb,
                    has_resume=bool(len(stu_resumes)),
                    resume_text=str(stu_resumes.iloc[0]["extracted_text"]) if len(stu_resumes) else "",
                )
                st.subheader(f"Readiness score: {readiness['readiness_score']}/100 ({readiness['tier']})", icon=":material/psychology:")
                for rsn in readiness["reasons"]:
                    st.caption(f"• {rsn}")
                if readiness["recommendations"]:
                    st.markdown("**Preparation recommendations:**")
                    for rec in readiness["recommendations"]:
                        st.markdown(f"- {rec}")
                st.caption(readiness["disclaimer"])

        with col_r:
            with st.container(border=True):
                st.subheader("Eligibility history across roles", icon=":material/fact_check:")
                if not len(jobs):
                    st.info("No jobs configured yet.")
                else:
                    elig_rows = []
                    for j in jobs.to_dict("records"):
                        rules = json.loads(j.get("rules_json") or "{}")
                        res = assess_eligibility(stu, rules)
                        elig_rows.append(
                            {
                                "job_id": j["job_id"],
                                "company": j.get("company") or "",
                                "title": j.get("title") or "",
                                "status": res["classification"],
                                "explanation": res["explanation"],
                            }
                        )
                    st.dataframe(pd.DataFrame(elig_rows), hide_index=True, width="stretch", alt="Student eligibility across jobs")

        with st.container(border=True):
            st.subheader("Application & resume history", icon=":material/history:")
            a_col, r_col = st.columns(2)
            with a_col:
                st.markdown("**Applications**")
                if len(stu_apps):
                    st.dataframe(stu_apps[["application_id", "job_id", "stage", "applied_at", "rejection_reason"]], hide_index=True, width="stretch", alt="Student applications")
                else:
                    st.caption("No applications recorded for this student.")
            with r_col:
                st.markdown("**Linked resumes**")
                if len(stu_resumes):
                    st.dataframe(stu_resumes[["resume_id", "filename", "used_ocr", "uploaded_at"]], hide_index=True, width="stretch", alt="Student linked resumes")
                else:
                    st.caption("No resumes linked yet.")

elif section == "Bulk import":
    with st.container(border=True):
        st.subheader("Import student profiles (CSV / XLSX)", icon=":material/upload_file:")
        st.caption("Required columns: `student_id`, `name`. Optional: `email`, `specialization`, `graduation_pct`, `pgdm_pct`, `experience_years`, `skills`.")
        uploaded = st.file_uploader("Select student profile spreadsheet(s)", type=["csv", "xlsx"], accept_multiple_files=True, key="student_bulk_upload")
        if uploaded:
            for f in uploaded:
                try:
                    df = pd.read_csv(f) if f.name.lower().endswith(".csv") else pd.read_excel(f)
                    st.markdown(f"**{f.name}** — {len(df)} rows · {len(df.columns)} columns")
                    st.dataframe(df.head(50), hide_index=True, width="stretch", alt=f"Preview of {f.name}")
                    if st.button(f"Validate & import {f.name}", key=f"btn_imp_{f.name}", type="primary"):
                        res = import_students_df(con, df, actor=current_actor(), source_name=f.name)
                        render_import_result(res, "student")
                        if res["imported"]:
                            st.rerun()
                except Exception as exc:
                    st.error(f"Could not read {f.name}: {exc}")

    sample_profiles = ROOT / "data" / "demo_student_profiles.csv"
    if sample_profiles.exists():
        with st.container(border=True):
            st.subheader("Local synthetic dataset", icon=":material/science:")
            st.caption("Synthetic demo records detected in local `data/`. Clearly separated from production records.")
            if st.button("Load local synthetic sample records", key="load_local_samples_btn"):
                res = import_students_df(con, pd.read_csv(sample_profiles), actor="local-sample", source_name="demo_student_profiles.csv")
                render_import_result(res, "synthetic student")
                st.rerun()

else:
    with st.container(border=True):
        st.subheader("Add student or link resume", icon=":material/description:")
        st.caption("Upload a resume PDF (or paste text) to extract structured fields, or register a new student directly.")
        resume_file = st.file_uploader("Upload resume PDF", type=["pdf"], key="resume_pdf_upload")
        pasted_text = st.text_area("Or paste resume text directly", height=110, key="resume_paste_text")

        extracted_text = ""
        used_ocr = False
        filename = "manual_profile.txt"
        fields = {"name": "", "email": "", "specialization": "", "graduation_pct": None, "pgdm_pct": None, "experience_years": None, "skills": ""}

        if resume_file is not None:
            filename = resume_file.name
            try:
                pdf_res = extract_pdf_text(resume_file.getvalue())
                extracted_text = pdf_res.text
                used_ocr = pdf_res.used_ocr
                st.caption(f"{resume_file.name} · {pdf_res.page_count} page(s) · {pdf_res.message}")
            except Exception as exc:
                st.error(f"Could not extract PDF text: {exc}")
        elif pasted_text.strip():
            filename = "pasted_resume.txt"
            extracted_text = pasted_text.strip()

        if extracted_text.strip():
            parsed = extract_resume_fields(extracted_text)
            fields = parsed["fields"]
            for note in parsed["notes"]:
                st.warning(note, icon=":material/info:")

        student_choices = ["<Create new student>"] + (students["student_id"].tolist() if len(students) else [])
        student_names = dict(zip(students["student_id"], students["name"])) if len(students) else {}

        with st.form("resume_link_form"):
            target_choice = st.selectbox(
                "Target student",
                student_choices,
                format_func=lambda v: v if v == "<Create new student>" else f"{v} · {student_names.get(v, '')}",
            )
            c1, c2 = st.columns(2)
            new_sid = c1.text_input("Student ID (required if creating new)", value="" if target_choice == "<Create new student>" else target_choice)
            r_name = c2.text_input("Candidate name", value=fields["name"])
            r_email = c1.text_input("Email", value=fields["email"])
            r_spec = c2.text_input("Specialization", value=fields["specialization"])
            c3, c4, c5 = st.columns(3)
            r_grad = c3.number_input("Graduation %", min_value=0.0, max_value=100.0, value=fields["graduation_pct"], placeholder="Not set")
            r_pgdm = c4.number_input("PGDM %", min_value=0.0, max_value=100.0, value=fields["pgdm_pct"], placeholder="Not set")
            r_exp = c5.number_input("Experience (years)", min_value=0.0, max_value=50.0, value=fields["experience_years"], placeholder="Not set")
            r_skills = st.text_input("Skills & certifications (comma-separated)", value=fields["skills"])
            update_profile = st.checkbox("Update existing student profile from reviewed values", value=True)
            submitted = st.form_submit_button("Save student / link resume", type="primary")

        if submitted:
            sid = (target_choice if target_choice != "<Create new student>" else new_sid).strip()
            if not sid:
                st.error("Provide a valid Student ID.")
            elif target_choice == "<Create new student>" and not r_name.strip():
                st.error("Candidate name is required when creating a new student.")
            else:
                with con:
                    if target_choice == "<Create new student>":
                        con.execute(
                            """
                            INSERT INTO students(student_id, name, email, specialization, graduation_pct, pgdm_pct, experience_years, skills)
                            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(student_id) DO UPDATE SET
                                name=excluded.name, email=excluded.email, specialization=excluded.specialization,
                                graduation_pct=excluded.graduation_pct, pgdm_pct=excluded.pgdm_pct,
                                experience_years=excluded.experience_years, skills=excluded.skills
                            """,
                            (sid, r_name.strip(), r_email.strip() or None, r_spec.strip() or None, r_grad, r_pgdm, r_exp, r_skills.strip()),
                        )
                    elif update_profile:
                        con.execute(
                            """
                            UPDATE students SET
                                email=COALESCE(?, email),
                                specialization=COALESCE(?, specialization),
                                graduation_pct=COALESCE(?, graduation_pct),
                                pgdm_pct=COALESCE(?, pgdm_pct),
                                experience_years=COALESCE(?, experience_years),
                                skills=CASE WHEN ? != '' THEN ? ELSE skills END
                            WHERE student_id=?
                            """,
                            (r_email.strip() or None, r_spec.strip() or None, r_grad, r_pgdm, r_exp, r_skills.strip(), r_skills.strip(), sid),
                        )
                    if extracted_text.strip():
                        con.execute(
                            "INSERT INTO resumes(student_id, filename, extracted_text, parsed_json, used_ocr) VALUES(?, ?, ?, ?, ?)",
                            (sid, filename, extracted_text, json.dumps(fields), int(used_ocr)),
                        )
                    record_audit(con, actor=current_actor(), action="save-student-resume", entity="students", entity_id=sid, details=filename)
                st.success(f"Saved student {sid}" + (f" and linked '{filename}'." if extracted_text.strip() else "."), icon=":material/check_circle:")
                st.rerun()
