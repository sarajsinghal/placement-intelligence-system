"""PlacementQ — Jobs, CTC/Deadlines, Rule Versioning & Eligibility Matching page."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from app.design_system import render_empty_state, render_kpi_row, render_page_header
from app.ui_helpers import (
    current_actor,
    get_db,
    load_companies_df,
    load_jobs_df,
    load_resumes_df,
    load_students_df,
    render_import_result,
    to_csv_text,
)
from core.engine import assess_eligibility, skill_match
from core.importers import import_jobs_df
from core.jd_reader import extract_from_rows, extract_from_text, normalize_candidate
from core.pdf_ocr import extract_pdf_text
from core.storage import record_audit, save_job_with_version

render_page_header(
    "Jobs & Eligibility",
    "Manage job descriptions, CTC & deadlines, versioned rule history, and deterministic student eligibility.",
    current_actor(),
)

con = get_db()
jobs = load_jobs_df(con)
companies = load_companies_df(con)
students = load_students_df(con)
resumes = load_resumes_df(con)

active_cnt = int((jobs["status"].fillna("Active") == "Active").sum()) if len(jobs) else 0
avg_ctc = round(float(jobs["ctc_lpa"].dropna().mean()), 2) if len(jobs) and len(jobs["ctc_lpa"].dropna()) else 0.0

render_kpi_row(
    [
        {"label": "Total Roles", "value": f"{len(jobs)}", "tone": "blue", "icon": "briefcase"},
        {"label": "Active Roles", "value": f"{active_cnt}", "tone": "green", "icon": "check"},
        {"label": "Avg CTC (LPA)", "value": f"{avg_ctc:.1f}L" if avg_ctc else "—", "tone": "orange", "icon": "award"},
        {"label": "Eligible Pool Size", "value": f"{len(students)}", "tone": "purple", "icon": "users"},
    ]
)

section = st.segmented_control(
    "Workspace",
    ["Eligibility & matching", "Job directory", "Upload JD & extract", "Manual role & bulk CSV", "Rule version history"],
    default="Eligibility & matching",
    key="jobs_section",
)

company_options = ["<None / Manual>"] + (companies["company_id"].tolist() if len(companies) else [])
company_names = dict(zip(companies["company_id"], companies["name"])) if len(companies) else {}

if section == "Job directory":
    if not len(jobs):
        render_empty_state("No jobs posted yet", "Add a job manually or upload a JD to populate the directory.", icon=":material/work:")
    else:
        st.dataframe(
            jobs[["job_id", "company", "title", "ctc_lpa", "location", "employment_type", "application_deadline", "status", "version"]],
            hide_index=True,
            width="stretch",
            alt="Job directory",
        )

elif section == "Upload JD & extract":
    with st.container(border=True):
        st.subheader("JD Reader Agent (offline & human-reviewed)", icon=":material/document_scanner:")
        st.caption("Extracts candidate fields locally from PDF, XLSX, or CSV. Human confirmation is required before saving.")
        jd_file = st.file_uploader("Upload job description", type=["pdf", "xlsx", "csv"], key="jd_reader_upload")
        if jd_file:
            try:
                extracted_text = ""
                raw_fields = {}
                if jd_file.name.lower().endswith(".pdf"):
                    pdf_res = extract_pdf_text(jd_file.getvalue())
                    extracted_text = pdf_res.text
                    st.caption(f"Read {pdf_res.page_count} page(s). {pdf_res.message}")
                    if not extracted_text.strip():
                        st.error("No readable text extracted. Enter details manually or check PDF quality.")
                    else:
                        raw_fields = extract_from_text(extracted_text)
                        with st.expander("Extracted JD text"):
                            st.text(extracted_text[:12000])
                else:
                    frame = pd.read_csv(jd_file) if jd_file.name.lower().endswith(".csv") else pd.read_excel(jd_file)
                    st.dataframe(frame.head(100), hide_index=True, width="stretch", alt="Uploaded JD spreadsheet")
                    raw_fields = extract_from_rows([frame.columns.tolist()] + frame.fillna("").values.tolist())
                    extracted_text = frame.to_csv(index=False)

                candidate = normalize_candidate(raw_fields)
                suggested = candidate["fields"]
                for note in candidate["notes"]:
                    st.warning(note, icon=":material/warning:")

                with st.form("jd_extraction_review"):
                    r1, r2 = st.columns(2)
                    rev_id = r1.text_input("Job ID *", value=str(suggested.get("job_id") or ""))
                    rev_cid = r2.selectbox(
                        "Link to registered company (optional)",
                        company_options,
                        format_func=lambda v: v if v == "<None / Manual>" else f"{v} · {company_names.get(v, '')}",
                    )
                    rev_company = r1.text_input("Company name", value=str(suggested.get("company") or ""))
                    rev_title = r2.text_input("Role title *", value=str(suggested.get("title") or ""))
                    rev_spec = r1.text_input("Mandatory specialization(s)", value=str(suggested.get("specialization") or ""))
                    rev_loc = r2.text_input("Location", value="")
                    c_a, c_b, c_c, c_d = st.columns(4)
                    rev_ctc = c_a.number_input("CTC (LPA)", min_value=0.0, max_value=200.0, value=None, placeholder="Not set")
                    rev_type = c_b.selectbox("Employment type", ["Full-time", "Internship", "PPO", "Contract"])
                    rev_dl = c_c.date_input("Application deadline", value=None)
                    rev_status = c_d.selectbox("Status", ["Active", "Closed", "On Hold"])
                    r3, r4, r5 = st.columns(3)
                    rev_grad = r3.number_input("Graduation min (%)", min_value=0.0, max_value=100.0, value=suggested.get("graduation_min"), placeholder="Not set", key="ext_grad")
                    rev_pgdm = r4.number_input("PGDM min (%)", min_value=0.0, max_value=100.0, value=suggested.get("pgdm_min"), placeholder="Not set", key="ext_pgdm")
                    rev_exp = r5.number_input("Experience min (yrs)", min_value=0.0, max_value=50.0, value=suggested.get("experience_min_years"), placeholder="Not set", key="ext_exp")
                    rev_skills = st.text_input("Preferred skills (comma-separated)", value=str(suggested.get("preferred_skills") or ""))
                    rev_jd = st.text_area("Full JD text", value=extracted_text[:20000], height=140)
                    confirmed = st.checkbox("I reviewed these extracted fields against the original JD", key="jd_review_confirmed")
                    save_btn = st.form_submit_button("Save reviewed job", type="primary")

                if save_btn:
                    if not confirmed:
                        st.error("Confirm that you reviewed the extracted fields before saving.")
                    elif not rev_id.strip() or not rev_title.strip():
                        st.error("Job ID and role title are required.")
                    else:
                        linked_cid = None if rev_cid == "<None / Manual>" else rev_cid
                        comp_name = rev_company.strip() or (company_names.get(linked_cid, "") if linked_cid else "")
                        rules = {
                            "graduation_min": rev_grad,
                            "pgdm_min": rev_pgdm,
                            "experience_min_years": rev_exp,
                            "specialization": rev_spec.strip(),
                            "preferred_skills": rev_skills.strip(),
                        }
                        with con:
                            ver = save_job_with_version(
                                con,
                                job_id=rev_id.strip(),
                                company_id=linked_cid,
                                company=comp_name,
                                title=rev_title.strip(),
                                jd_text=rev_jd,
                                rules=rules,
                                actor=current_actor(),
                                ctc_lpa=rev_ctc,
                                location=rev_loc,
                                employment_type=rev_type,
                                application_deadline=rev_dl.isoformat() if rev_dl else "",
                                status=rev_status,
                                commit=False,
                            )
                            record_audit(con, actor=current_actor(), action="save-extracted-role", entity="job", entity_id=rev_id.strip(), details=f"v{ver}")
                        st.success(f"Saved {rev_id.strip()} as rule version v{ver}.", icon=":material/check_circle:")
                        st.rerun()
            except Exception as exc:
                st.error(f"Could not read JD file: {exc}")

elif section == "Manual role & bulk CSV":
    col_form, col_bulk = st.columns([3, 2])
    with col_form:
        with st.container(border=True):
            st.subheader("Create or update role", icon=":material/edit_note:")
            with st.form("manual_job_form"):
                c1, c2 = st.columns(2)
                jid = c1.text_input("Job ID *")
                sel_cid = c2.selectbox(
                    "Registered company (optional)",
                    company_options,
                    format_func=lambda v: v if v == "<None / Manual>" else f"{v} · {company_names.get(v, '')}",
                )
                company = c1.text_input("Company name")
                title = c2.text_input("Role title *")
                spec = c1.text_input("Mandatory specialization(s) (optional)")
                loc = c2.text_input("Location")
                ca, cb, cc, cd = st.columns(4)
                ctc = ca.number_input("CTC (LPA)", min_value=0.0, max_value=200.0, value=None, placeholder="Not set")
                emp_type = cb.selectbox("Type", ["Full-time", "Internship", "PPO", "Contract"])
                dl = cc.date_input("Deadline", value=None)
                j_status = cd.selectbox("Status", ["Active", "Closed", "On Hold"])
                x, y, z = st.columns(3)
                grad = x.number_input("Graduation min (%)", min_value=0.0, max_value=100.0, value=None, placeholder="Not set")
                pgdm = y.number_input("PGDM min (%)", min_value=0.0, max_value=100.0, value=None, placeholder="Not set")
                exp = z.number_input("Experience min (yrs)", min_value=0.0, max_value=50.0, value=None, placeholder="Not set")
                pref = st.text_input("Preferred skills (comma-separated)")
                jd = st.text_area("JD text", height=100)
                if st.form_submit_button("Save role version", type="primary"):
                    if not jid.strip() or not title.strip():
                        st.error("Job ID and role title are required.")
                    else:
                        linked_cid = None if sel_cid == "<None / Manual>" else sel_cid
                        comp_name = company.strip() or (company_names.get(linked_cid, "") if linked_cid else "")
                        rules = {
                            "graduation_min": grad,
                            "pgdm_min": pgdm,
                            "experience_min_years": exp,
                            "specialization": spec.strip(),
                            "preferred_skills": pref.strip(),
                        }
                        with con:
                            ver = save_job_with_version(
                                con,
                                job_id=jid.strip(),
                                company_id=linked_cid,
                                company=comp_name,
                                title=title.strip(),
                                jd_text=jd,
                                rules=rules,
                                actor=current_actor(),
                                ctc_lpa=ctc,
                                location=loc,
                                employment_type=emp_type,
                                application_deadline=dl.isoformat() if dl else "",
                                status=j_status,
                                commit=False,
                            )
                            record_audit(con, actor=current_actor(), action="save-role", entity="job", entity_id=jid.strip(), details=f"v{ver}")
                        st.success(f"Saved {jid.strip()} as rule version v{ver}.", icon=":material/check_circle:")
                        st.rerun()

    with col_bulk:
        with st.container(border=True):
            st.subheader("Bulk import JDs (CSV / XLSX)", icon=":material/upload_file:")
            st.caption("Columns: `job_id`, `company`, `title`, `jd_text`, `graduation_min`, `pgdm_min`, `experience_min_years`, `specialization`, `preferred_skills`.")
            jd_bulk = st.file_uploader("Upload job_descriptions file", type=["csv", "xlsx"], key="jd_bulk_upload")
            if jd_bulk is not None:
                df_j = pd.read_csv(jd_bulk) if jd_bulk.name.lower().endswith(".csv") else pd.read_excel(jd_bulk)
                st.dataframe(df_j.head(20), hide_index=True, width="stretch", alt="Job descriptions preview")
                if st.button("Validate & import jobs", type="primary", key="btn_imp_jobs"):
                    res = import_jobs_df(con, df_j, actor=current_actor(), source_name=jd_bulk.name)
                    render_import_result(res, "job")
                    if res["imported"]:
                        st.rerun()

elif section == "Rule version history":
    versions_df = pd.read_sql_query(
        "SELECT job_id, version, company, title, rules_json, created_at, actor FROM job_rule_versions ORDER BY job_id, version DESC",
        con,
    )
    if not len(versions_df):
        render_empty_state("No rule versions recorded", "Save a job role to start tracking immutable rule version history.", icon=":material/history:")
    else:
        with st.container(border=True):
            st.subheader("Versioned job-rule history", icon=":material/history:")
            job_filter = st.selectbox("Filter by Job ID", ["All"] + sorted(versions_df["job_id"].unique().tolist()), key="ver_job_filter")
            shown = versions_df if job_filter == "All" else versions_df[versions_df["job_id"] == job_filter]
            st.dataframe(shown, hide_index=True, width="stretch", alt="Job rule version history")

else:
    if not len(jobs) or not len(students):
        render_empty_state(
            "Students and roles required",
            "Add at least one student and one job role to run deterministic eligibility and skill-overlap matching.",
            icon=":material/fact_check:",
        )
    else:
        job_titles = dict(zip(jobs["job_id"], jobs["title"]))
        selected_job = st.selectbox(
            "Select role to assess",
            jobs["job_id"].tolist(),
            format_func=lambda v: f"{v} · {job_titles.get(v, '')}",
            key="elig_job_select",
        )
        job_row = jobs[jobs["job_id"] == selected_job].iloc[0]
        rules = json.loads(job_row["rules_json"] or "{}")

        resume_text_by_student: dict[str, str] = {}
        if len(resumes):
            for r in resumes.to_dict("records"):
                sid = str(r["student_id"])
                if sid not in resume_text_by_student and r.get("extracted_text"):
                    resume_text_by_student[sid] = str(r["extracted_text"])

        results = []
        for s in students.to_dict("records"):
            sid = str(s["student_id"])
            elig = assess_eligibility(s, rules)
            match = skill_match(str(s.get("skills") or ""), str(rules.get("preferred_skills") or ""), resume_text=resume_text_by_student.get(sid, ""))
            results.append(
                {
                    "student_id": sid,
                    "name": s["name"],
                    "specialization": s.get("specialization") or "",
                    "classification": elig["classification"],
                    "explanation": elig["explanation"],
                    "skill_match_pct": match["score_pct"],
                    "matched_skills": ", ".join(match["matched"]),
                    "from_resume": ", ".join(match["matched_from_resume"]),
                    "missing_skills": ", ".join(match["missing"]),
                }
            )
        result_df = pd.DataFrame(results)

        with st.container(horizontal=True):
            st.metric("Eligible", int((result_df["classification"] == "eligible").sum()), border=True)
            st.metric("Needs verification", int((result_df["classification"] == "needs-verification").sum()), border=True)
            st.metric("Ineligible", int((result_df["classification"] == "ineligible").sum()), border=True)
            st.metric("Rule version", f"v{int(job_row['version'])}", border=True)

        with st.container(horizontal=True, vertical_alignment="bottom"):
            search = st.text_input("Find student", placeholder="Name or Student ID", type="search", key="elig_search")
            classes = st.pills(
                "Classification",
                ["eligible", "needs-verification", "ineligible"],
                selection_mode="multi",
                default=["eligible", "needs-verification", "ineligible"],
                key="elig_class_pills",
            )

        visible = result_df[result_df["classification"].isin(classes or [])]
        if search.strip():
            needle = search.strip()
            visible = visible[
                visible["name"].astype(str).str.contains(needle, case=False, na=False)
                | visible["student_id"].astype(str).str.contains(needle, case=False, na=False)
            ]

        st.dataframe(
            visible,
            column_config={"skill_match_pct": st.column_config.ProgressColumn("Skill overlap %", min_value=0, max_value=100, format="%d%%")},
            hide_index=True,
            width="stretch",
            alt="Student eligibility and skill overlap table",
        )
        st.caption("Mandatory thresholds determine eligibility. Preferred-skill overlap (including linked resume text) is a discovery signal only.")
        st.download_button(
            "Download eligibility CSV",
            to_csv_text(result_df),
            f"eligibility_{selected_job}_v{int(job_row['version'])}.csv",
            "text/csv",
            icon=":material/download:",
        )
