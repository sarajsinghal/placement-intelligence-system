"""Deterministic, internally consistent synthetic dataset generator for PlacementQ.

Generates realistic fictional PGDM placement records into an isolated SQLite database
without touching production/live placement.db.
"""
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import random
import sqlite3
from typing import Any

from core.engine import REJECTION_REASONS
from core.storage import connect, record_audit, save_job_with_version

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Bhavna", "Chirag", "Deepika", "Dev", "Divya",
    "Esha", "Gaurav", "Harsh", "Isha", "Karan", "Kavya", "Manish", "Meera", "Nikhil", "Nisha",
    "Pooja", "Pranav", "Priya", "Rahul", "Rhea", "Rohan", "Sakshi", "Siddharth", "Sneha", "Vikram",
]

LAST_NAMES = [
    "Sharma", "Verma", "Nair", "Patel", "Rao", "Kulkarni", "Mehta", "Gupta", "Iyer", "Reddy",
    "Joshi", "Malhotra", "Bhat", "Desai", "Kapoor", "Menon", "Saxena", "Chauhan", "Bansal", "Agarwal",
]

SPECIALIZATIONS = ["Finance", "Marketing", "Analytics", "Operations", "HR"]

SPEC_SKILLS = {
    "Finance": ["Financial Modeling", "Excel", "SQL", "Valuation", "Accounting", "Power BI", "Bloomberg"],
    "Marketing": ["Digital Marketing", "Market Research", "Excel", "CRM", "Google Analytics", "B2B Sales", "Brand Management"],
    "Analytics": ["Python", "SQL", "Power BI", "Tableau", "Excel", "Machine Learning", "Statistics"],
    "Operations": ["Supply Chain", "Excel", "SQL", "Six Sigma", "SAP", "Logistics", "Project Management"],
    "HR": ["HR Analytics", "Talent Acquisition", "Excel", "Communication", "Organizational Behavior", "Negotiation"],
}

COMPANIES = [
    ("COMP-001", "Meridian Capital", "Financial Services", "BFSI", "Mumbai", "Neha Kulkarni", "neha@meridiancap.example"),
    ("COMP-002", "Vanguard Analytics", "Technology", "Data & AI", "Bengaluru", "Ritesh Nair", "ritesh@vanguardai.example"),
    ("COMP-003", "Apex Consumer Goods", "FMCG", "Consumer", "Gurugram", "Sonal Mehta", "sonal@apexfmcg.example"),
    ("COMP-004", "Crestline Consulting", "Consulting", "Strategy", "Mumbai", "Vikash Rao", "vikash@crestline.example"),
    ("COMP-005", "NovaFin Systems", "FinTech", "Payments", "Pune", "Anjali Desai", "anjali@novafin.example"),
    ("COMP-006", "Stratos Logistics", "Logistics", "Supply Chain", "Chennai", "Arvind Iyer", "arvind@stratos.example"),
    ("COMP-007", "Pulse HealthTech", "Healthcare", "Digital Health", "Hyderabad", "Kavita Menon", "kavita@pulsehealth.example"),
    ("COMP-008", "Horizon Retail", "Retail", "E-Commerce", "Bengaluru", "Sameer Joshi", "sameer@horizonretail.example"),
    ("COMP-009", "Atlas Advisory", "Consulting", "Risk & Tax", "Delhi", "Priyanka Bhat", "priyanka@atlasadv.example"),
    ("COMP-010", "Vertex Cloud", "Technology", "Enterprise SaaS", "Pune", "Tarun Kapoor", "tarun@vertexcloud.example"),
]

ROLE_TEMPLATES = [
    ("Financial Analyst", "Finance", 60.0, 65.0, 0.0, 12.5, "Excel, SQL, Financial Modeling"),
    ("Investment Banking Associate", "Finance", 65.0, 70.0, 1.0, 18.0, "Valuation, Financial Modeling, Excel"),
    ("Data & BI Analyst", "Analytics", 60.0, 65.0, 0.0, 13.0, "Python, SQL, Power BI"),
    ("Product Analyst", "Analytics, Marketing", 60.0, 62.0, 0.5, 14.0, "SQL, Excel, Tableau"),
    ("Brand Management Trainee", "Marketing", 58.0, 60.0, 0.0, 11.5, "Market Research, Digital Marketing, Brand Management"),
    ("Enterprise Sales Specialist", "Marketing", 55.0, 60.0, 1.0, 10.5, "B2B Sales, CRM, Communication"),
    ("Management Consultant", "Finance, Analytics", 65.0, 72.0, 1.5, 19.5, "Excel, SQL, Communication"),
    ("Supply Chain Analyst", "Operations", 60.0, 62.0, 0.0, 11.0, "Supply Chain, Excel, SAP"),
    ("Operations Excellence Lead", "Operations", 60.0, 65.0, 2.0, 15.0, "Six Sigma, Logistics, Project Management"),
    ("HR Business Partner", "HR", 58.0, 62.0, 0.0, 10.0, "Talent Acquisition, HR Analytics, Communication"),
]


def populate_synthetic_db(db_path: str | Path, *, seed: int = 42) -> dict[str, Any]:
    """Create and populate an isolated SQLite database with realistic synthetic placement data."""
    rng = random.Random(seed)
    con = connect(db_path, auto_backup=False)
    today = date.today()

    # Skip if already populated
    existing_stu = con.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    if existing_stu >= 100:
        counts = {
            "students": existing_stu,
            "companies": con.execute("SELECT COUNT(*) FROM companies").fetchone()[0],
            "jobs": con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
            "applications": con.execute("SELECT COUNT(*) FROM applications").fetchone()[0],
            "offers": con.execute("SELECT COUNT(*) FROM offers").fetchone()[0],
            "feedback": con.execute("SELECT COUNT(*) FROM feedback").fetchone()[0],
        }
        con.close()
        return counts

    # 1. 100 Students across 5 specializations
    student_records: list[dict[str, Any]] = []
    with con:
        for i in range(1, 101):
            sid = f"STU-{i:03d}"
            fname = FIRST_NAMES[(i * 7 + rng.randint(0, 5)) % len(FIRST_NAMES)]
            lname = LAST_NAMES[(i * 3 + rng.randint(0, 5)) % len(LAST_NAMES)]
            name = f"{fname} {lname}"
            email = f"{fname.lower()}.{lname.lower()}.{i}@pgdm-demo.edu"
            spec = SPECIALIZATIONS[(i - 1) % len(SPECIALIZATIONS)]
            grad_pct = round(rng.uniform(56.0, 91.0), 1)
            pgdm_pct = round(rng.uniform(58.0, 89.0), 1)
            exp_years = round(rng.choice([0.0, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0]), 1)
            pool = SPEC_SKILLS[spec]
            chosen_skills = rng.sample(pool, k=rng.randint(3, min(5, len(pool))))
            skills_str = ", ".join(chosen_skills)
            student_records.append(
                {
                    "student_id": sid,
                    "name": name,
                    "specialization": spec,
                    "graduation_pct": grad_pct,
                    "pgdm_pct": pgdm_pct,
                    "experience_years": exp_years,
                    "skills": skills_str,
                }
            )
            con.execute(
                """
                INSERT OR IGNORE INTO students(student_id, name, email, specialization, graduation_pct, pgdm_pct, experience_years, skills, profile_json)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, name, email, spec, grad_pct, pgdm_pct, exp_years, skills_str, json.dumps({"batch": "PGDM-2026", "synthetic": True})),
            )
            # Link synthetic resumes for 60% of students
            if i % 5 != 0:
                resume_txt = (
                    f"{name}\n{email}\nSpecialization: {spec}\n"
                    f"Graduation: {grad_pct}%\nPGDM: {pgdm_pct}%\n"
                    f"Work Experience: {exp_years} years\nSkills: {skills_str}\n"
                )
                con.execute(
                    "INSERT INTO resumes(student_id, filename, extracted_text, parsed_json, used_ocr) VALUES(?, ?, ?, ?, 0)",
                    (sid, f"{sid}_resume.pdf", resume_txt, json.dumps({"skills": skills_str, "specialization": spec})),
                )

    # 2. 10 Companies
    with con:
        for cid, cname, ind, sec, loc, rname, remail in COMPANIES:
            con.execute(
                """
                INSERT OR IGNORE INTO companies(company_id, name, industry, sector, website, recruiter_name, recruiter_email, recruiter_phone, location)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (cid, cname, ind, sec, f"https://{cname.lower().replace(' ', '')}.example", rname, remail, "+91-98000-00000", loc),
            )

    # 3. 20 Job Opportunities (2 per company)
    job_records: list[dict[str, Any]] = []
    for idx in range(20):
        jid = f"JOB-{idx + 1:03d}"
        comp = COMPANIES[idx % len(COMPANIES)]
        tmpl = ROLE_TEMPLATES[idx % len(ROLE_TEMPLATES)]
        title, spec, grad_min, pgdm_min, exp_min, ctc, pref_skills = tmpl
        if idx >= 10:
            title = f"{title} II"
            ctc = round(ctc + 1.5, 1)
        status = "Active" if idx < 16 else "Closed"
        dl_offset = rng.randint(2, 28) if status == "Active" else -rng.randint(3, 15)
        deadline = (today + timedelta(days=dl_offset)).isoformat()
        rules = {
            "graduation_min": grad_min,
            "pgdm_min": pgdm_min,
            "experience_min_years": exp_min,
            "specialization": spec,
            "preferred_skills": pref_skills,
        }
        save_job_with_version(
            con,
            job_id=jid,
            company_id=comp[0],
            company=comp[1],
            title=title,
            jd_text=f"Synthetic JD for {title} at {comp[1]}. Preferred skills: {pref_skills}.",
            rules=rules,
            actor="synthetic-seed",
            ctc_lpa=ctc,
            location=comp[4],
            employment_type="Full-time" if idx % 6 != 0 else "PPO",
            application_deadline=deadline,
            status=status,
        )
        job_records.append({"job_id": jid, "company": comp[1], "title": title, "ctc_lpa": ctc, "rules": rules})

    # 4. Internally consistent Applications, Stage Events, Rejections & Offers
    stage_paths = [
        (["Nominated", "Applied"], "Applied"),
        (["Nominated", "Applied", "Shortlisted"], "Shortlisted"),
        (["Nominated", "Applied", "Shortlisted", "Assessment"], "Assessment"),
        (["Nominated", "Applied", "Shortlisted", "Assessment", "Group Discussion"], "Group Discussion"),
        (["Nominated", "Applied", "Shortlisted", "Assessment", "Group Discussion", "Personal Interview"], "Personal Interview"),
        (["Nominated", "Applied", "Shortlisted", "Assessment", "Group Discussion", "Personal Interview", "Offer"], "Offer"),
        (["Nominated", "Applied", "Shortlisted", "Assessment", "Group Discussion", "Personal Interview", "Offer", "Accepted"], "Accepted"),
        (["Nominated", "Applied", "Shortlisted", "Group Discussion", "Rejected"], "Rejected"),
        (["Nominated", "Applied", "Shortlisted", "Assessment", "Group Discussion", "Personal Interview", "Rejected"], "Rejected"),
    ]

    app_counter = 1
    offer_counter = 1
    used_pairs: set[tuple[str, str]] = set()
    placed_students: set[str] = set()

    with con:
        for stu in student_records:
            # Each student applies to 1-3 jobs
            num_apps = rng.randint(1, 3)
            candidate_jobs = rng.sample(job_records, k=num_apps)
            for job in candidate_jobs:
                pair = (stu["student_id"], job["job_id"])
                if pair in used_pairs:
                    continue
                used_pairs.add(pair)
                app_id = f"APP-{app_counter:04d}"
                app_counter += 1

                # Weight outcomes realistically; avoid giving same student multiple Accepted offers
                if stu["student_id"] in placed_students:
                    path, final_stage = rng.choice(stage_paths[:5] + stage_paths[7:])
                else:
                    weights = [12, 12, 10, 10, 10, 8, 18, 10, 10]
                    path, final_stage = rng.choices(stage_paths, weights=weights, k=1)[0]

                if final_stage in {"Offer", "Accepted"}:
                    placed_students.add(stu["student_id"])

                rej_reason = rng.choice(REJECTION_REASONS) if final_stage == "Rejected" else None
                days_ago = rng.randint(5, 65)
                applied_dt = today - timedelta(days=days_ago)

                con.execute(
                    """
                    INSERT INTO applications(application_id, student_id, job_id, job_version, applied_at, stage, rejection_reason)
                    VALUES(?, ?, ?, 1, ?, ?, ?)
                    """,
                    (app_id, stu["student_id"], job["job_id"], applied_dt.isoformat(), final_stage, rej_reason),
                )

                for step_idx, stg in enumerate(path):
                    ev_dt = applied_dt + timedelta(days=step_idx * 2)
                    ev_rej = rej_reason if stg == "Rejected" else None
                    con.execute(
                        """
                        INSERT INTO stage_events(application_id, stage, result, rejection_reason, occurred_at, actor)
                        VALUES(?, ?, ?, ?, ?, ?)
                        """,
                        (app_id, stg, "Completed" if stg != "Rejected" else "Rejected", ev_rej, ev_dt.isoformat(), "synthetic-seed"),
                    )

                if final_stage in {"Offer", "Accepted"}:
                    off_id = f"OFF-{offer_counter:04d}"
                    offer_counter += 1
                    acc_status = "Accepted" if final_stage == "Accepted" else "Pending"
                    join_status = rng.choice(["Confirmed", "Joined"]) if acc_status == "Accepted" else "Pending"
                    off_date = (applied_dt + timedelta(days=len(path) * 2)).isoformat()
                    off_dl = (today + timedelta(days=rng.randint(3, 14))).isoformat()
                    con.execute(
                        """
                        INSERT INTO offers(offer_id, application_id, student_id, job_id, ctc_lpa, offer_date, offer_deadline, acceptance_status, joining_status, notes)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (off_id, app_id, stu["student_id"], job["job_id"], job["ctc_lpa"], off_date, off_dl, acc_status, join_status, "Synthetic demo offer"),
                    )

    # 5. Faculty Feedback across students
    with con:
        for stu in student_records:
            for fac_idx in range(rng.randint(1, 2)):
                comm = round(rng.uniform(1.8, 5.0), 1)
                team = round(rng.uniform(2.0, 5.0), 1)
                fb_date = (today - timedelta(days=rng.randint(5, 45))).isoformat()
                con.execute(
                    "INSERT INTO feedback(student_id, faculty_id, date, rubric_json, comments) VALUES(?, ?, ?, ?, ?)",
                    (
                        stu["student_id"],
                        f"FAC-{(fac_idx + 1):02d}",
                        fb_date,
                        json.dumps({"communication": comm, "teamwork": team}),
                        "Synthetic faculty rubric evaluation.",
                    ),
                )

    # 6. Recruitment Calendar Events
    event_types = ["Assessment", "Group Discussion", "Personal Interview", "Pre-Placement Talk"]
    with con:
        for i in range(10):
            job = job_records[i]
            ev_type = event_types[i % len(event_types)]
            ev_date = (today + timedelta(days=rng.randint(1, 21))).isoformat()
            hour = 10 + (i % 5)
            time_str = f"{hour if hour <= 12 else hour - 12}:00 {'AM' if hour < 12 else 'PM'}"
            con.execute(
                """
                INSERT INTO recruitment_events(title, event_type, event_date, event_time, job_id, company, location_or_link, notes)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"{job['company']} — {ev_type}",
                    ev_type,
                    ev_date,
                    time_str,
                    job["job_id"],
                    job["company"],
                    "Auditorium / Placement Wing",
                    "Synthetic recruitment event",
                ),
            )

    record_audit(con, actor="synthetic-seed", action="seed-demo-db", entity="database", entity_id="100-students", details="Populated isolated synthetic demo database")
    counts = {
        "students": con.execute("SELECT COUNT(*) FROM students").fetchone()[0],
        "companies": con.execute("SELECT COUNT(*) FROM companies").fetchone()[0],
        "jobs": con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
        "applications": con.execute("SELECT COUNT(*) FROM applications").fetchone()[0],
        "offers": con.execute("SELECT COUNT(*) FROM offers").fetchone()[0],
        "feedback": con.execute("SELECT COUNT(*) FROM feedback").fetchone()[0],
    }
    con.close()
    return counts
