"""PlacementQ Intelligence Engine: accurate metrics, readiness scoring, and recruitment insights.

All calculations are deterministic, transparent, and strictly separated from any
external/AI-generated hiring decisions.
"""
from __future__ import annotations

from collections import Counter
import json
import math
import statistics
from typing import Any

from core.engine import (
    OFFER_STAGES,
    _number,
    assess_eligibility,
    skill_match,
    student_feedback_summary,
)

SHORTLIST_OR_BEYOND = {
    "shortlisted",
    "screening",
    "assessment",
    "group discussion",
    "gd",
    "personal interview",
    "pi1",
    "pi2",
    "offer",
    "accepted",
}


def compute_placement_metrics(
    students: list[dict[str, Any]],
    jobs: list[dict[str, Any]],
    apps: list[dict[str, Any]],
    offers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute placement KPIs using the existing current-stage and offer definitions.

    Definitions:
    * ``total_students``, ``total_jobs``, and ``total_applications`` are row counts;
      ``active_jobs`` counts jobs whose status is exactly ``Active``.
    * ``offers_received``, ``pending_offers``, ``accepted_offers``, and
      ``declined_offers`` are per-application offer counts. The offers table is
      authoritative; an Offer/Accepted application without an offer row supplies
      one fallback offer.
    * ``unique_students_placed`` counts students with an accepted offer;
      ``unique_students_with_offers`` excludes declined offers;
      ``multiple_offer_students`` counts the latter group with at least two offers.
      ``placement_rate_pct`` and ``offer_reach_rate_pct`` divide those respective
      unique-student counts by ``total_students``.
    * ``shortlisted_applications`` counts current application stages in
      SHORTLIST_OR_BEYOND; ``app_to_shortlist_pct`` divides that count by all
      applications. These do not reconstruct earlier stage-event reach.
      ``shortlist_to_offer_pct`` divides offer count by shortlisted application
      count; ``offer_acceptance_pct`` divides accepted offers by all offers.
    * ``avg_ctc_lpa`` and ``median_ctc_lpa`` use non-declined effective offers
      with a CTC, falling back to the linked job CTC when offer CTC is absent.
      Historical stage reach and conversion are separately reported by
      stage_conversion_analytics.
    """
    offers = offers or []
    total_students = len(students)
    student_ids = {str(s["student_id"]) for s in students}
    job_ctc_map = {str(j["job_id"]): _number(j.get("ctc_lpa")) for j in jobs}

    # Build canonical offer records keyed by application_id
    offer_by_app: dict[str, dict[str, Any]] = {}
    for o in offers:
        aid = str(o.get("application_id") or "")
        if aid:
            offer_by_app[aid] = o

    # Collect all offer-level events (combining offers table + Offer/Accepted applications without offer row)
    effective_offers: list[dict[str, Any]] = []
    for o in offers:
        sid = str(o.get("student_id") or "")
        if student_ids and sid not in student_ids:
            continue
        status = str(o.get("acceptance_status") or "Pending").strip()
        ctc = _number(o.get("ctc_lpa"))
        if ctc is None:
            ctc = job_ctc_map.get(str(o.get("job_id") or ""))
        effective_offers.append({"student_id": sid, "job_id": str(o.get("job_id") or ""), "status": status, "ctc_lpa": ctc})

    for a in apps:
        aid = str(a.get("application_id") or "")
        sid = str(a.get("student_id") or "")
        stg = str(a.get("stage") or "").strip().lower()
        if aid not in offer_by_app and stg in OFFER_STAGES and (not student_ids or sid in student_ids):
            status = "Accepted" if stg == "accepted" else "Pending"
            effective_offers.append(
                {"student_id": sid, "job_id": str(a.get("job_id") or ""), "status": status, "ctc_lpa": job_ctc_map.get(str(a.get("job_id") or ""))}
            )

    offers_received = len(effective_offers)
    accepted_offers = sum(1 for o in effective_offers if o["status"].lower() == "accepted")
    pending_offers = sum(1 for o in effective_offers if o["status"].lower() == "pending")
    declined_offers = sum(1 for o in effective_offers if o["status"].lower() == "declined")

    offers_per_student = Counter(o["student_id"] for o in effective_offers if o["status"].lower() != "declined")
    unique_students_with_offers = len(offers_per_student)
    multiple_offer_students = sum(1 for cnt in offers_per_student.values() if cnt >= 2)
    unique_students_placed = len({o["student_id"] for o in effective_offers if o["status"].lower() == "accepted"})

    # Unique applications reaching Shortlisted or any later stage
    shortlisted_apps = {
        str(a.get("application_id"))
        for a in apps
        if str(a.get("stage") or "").strip().lower() in SHORTLIST_OR_BEYOND
    }
    total_apps = len(apps)
    app_to_shortlist_pct = round(100.0 * len(shortlisted_apps) / total_apps, 1) if total_apps else 0.0
    shortlist_to_offer_pct = round(100.0 * offers_received / len(shortlisted_apps), 1) if shortlisted_apps else 0.0
    offer_acceptance_pct = round(100.0 * accepted_offers / offers_received, 1) if offers_received else 0.0

    placement_rate_pct = round(100.0 * unique_students_placed / total_students, 1) if total_students else 0.0
    offer_reach_rate_pct = round(100.0 * unique_students_with_offers / total_students, 1) if total_students else 0.0

    ctcs = [o["ctc_lpa"] for o in effective_offers if o["ctc_lpa"] is not None and o["status"].lower() != "declined"]
    avg_ctc = round(sum(ctcs) / len(ctcs), 2) if ctcs else None
    median_ctc = round(statistics.median(ctcs), 2) if ctcs else None

    return {
        "total_students": total_students,
        "total_jobs": len(jobs),
        "active_jobs": sum(1 for j in jobs if str(j.get("status") or "Active") == "Active"),
        "total_applications": total_apps,
        "shortlisted_applications": len(shortlisted_apps),
        "offers_received": offers_received,
        "pending_offers": pending_offers,
        "accepted_offers": accepted_offers,
        "declined_offers": declined_offers,
        "unique_students_placed": unique_students_placed,
        "unique_students_with_offers": unique_students_with_offers,
        "multiple_offer_students": multiple_offer_students,
        "placement_rate_pct": placement_rate_pct,
        "offer_reach_rate_pct": offer_reach_rate_pct,
        "app_to_shortlist_pct": app_to_shortlist_pct,
        "shortlist_to_offer_pct": shortlist_to_offer_pct,
        "offer_acceptance_pct": offer_acceptance_pct,
        "avg_ctc_lpa": avg_ctc,
        "median_ctc_lpa": median_ctc,
    }


def specialization_placement_analysis(
    students: list[dict[str, Any]],
    apps: list[dict[str, Any]],
    offers: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Compute placement metrics per specialization using unique-student denominators."""
    offers = offers or []
    accepted_sids = {str(o["student_id"]) for o in offers if str(o.get("acceptance_status") or "").lower() == "accepted"}
    accepted_sids.update(str(a["student_id"]) for a in apps if str(a.get("stage") or "").lower() == "accepted")
    offered_sids = {str(o["student_id"]) for o in offers if str(o.get("acceptance_status") or "").lower() != "declined"}
    offered_sids.update(str(a["student_id"]) for a in apps if str(a.get("stage") or "").lower() in OFFER_STAGES)

    by_spec: dict[str, list[str]] = {}
    for s in students:
        spec = str(s.get("specialization") or "Unspecified").strip() or "Unspecified"
        by_spec.setdefault(spec, []).append(str(s["student_id"]))

    rows = []
    for spec, sids in sorted(by_spec.items()):
        total = len(sids)
        placed = sum(1 for sid in sids if sid in accepted_sids)
        with_offer = sum(1 for sid in sids if sid in offered_sids)
        rows.append(
            {
                "specialization": spec,
                "total_students": total,
                "placed_students": placed,
                "students_with_offers": with_offer,
                "placement_rate_pct": round(100.0 * placed / total, 1) if total else 0.0,
                "offer_reach_pct": round(100.0 * with_offer / total, 1) if total else 0.0,
            }
        )
    return sorted(rows, key=lambda r: r["placement_rate_pct"], reverse=True)


def company_recruitment_performance(
    jobs: list[dict[str, Any]],
    apps: list[dict[str, Any]],
    offers: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Compute per-company hiring performance, conversion, and actual offer CTCs."""
    offers = offers or []
    job_map = {str(j["job_id"]): j for j in jobs}
    by_comp: dict[str, dict[str, Any]] = {}

    for j in jobs:
        comp = str(j.get("company") or "Unspecified").strip() or "Unspecified"
        entry = by_comp.setdefault(
            comp,
            {"company": comp, "roles": 0, "applications": 0, "offers": 0, "accepted": 0, "hired_students": set(), "ctcs": []},
        )
        entry["roles"] += 1

    for a in apps:
        j = job_map.get(str(a.get("job_id") or ""), {})
        comp = str(j.get("company") or "Unspecified").strip() or "Unspecified"
        entry = by_comp.setdefault(
            comp,
            {"company": comp, "roles": 0, "applications": 0, "offers": 0, "accepted": 0, "hired_students": set(), "ctcs": []},
        )
        entry["applications"] += 1

    offer_apps_seen: set[str] = set()
    for o in offers:
        aid = str(o.get("application_id") or "")
        offer_apps_seen.add(aid)
        j = job_map.get(str(o.get("job_id") or ""), {})
        comp = str(j.get("company") or "Unspecified").strip() or "Unspecified"
        entry = by_comp.setdefault(
            comp,
            {"company": comp, "roles": 0, "applications": 0, "offers": 0, "accepted": 0, "hired_students": set(), "ctcs": []},
        )
        st_lower = str(o.get("acceptance_status") or "Pending").lower()
        if st_lower != "declined":
            entry["offers"] += 1
            entry["hired_students"].add(str(o.get("student_id") or ""))
            ctc = _number(o.get("ctc_lpa")) or _number(j.get("ctc_lpa"))
            if ctc is not None:
                entry["ctcs"].append(ctc)
        if st_lower == "accepted":
            entry["accepted"] += 1

    for a in apps:
        aid = str(a.get("application_id") or "")
        stg = str(a.get("stage") or "").lower()
        if aid not in offer_apps_seen and stg in OFFER_STAGES:
            j = job_map.get(str(a.get("job_id") or ""), {})
            comp = str(j.get("company") or "Unspecified").strip() or "Unspecified"
            entry = by_comp[comp]
            entry["offers"] += 1
            entry["hired_students"].add(str(a.get("student_id") or ""))
            ctc = _number(j.get("ctc_lpa"))
            if ctc is not None:
                entry["ctcs"].append(ctc)
            if stg == "accepted":
                entry["accepted"] += 1

    results = []
    for comp, d in by_comp.items():
        ctcs = d["ctcs"]
        results.append(
            {
                "company": comp,
                "roles": d["roles"],
                "applications": d["applications"],
                "offers": d["offers"],
                "accepted": d["accepted"],
                "unique_students_offered": len(d["hired_students"]),
                "conversion_pct": round(100.0 * d["offers"] / d["applications"], 1) if d["applications"] else 0.0,
                "avg_ctc_lpa": round(sum(ctcs) / len(ctcs), 2) if ctcs else None,
            }
        )
    return sorted(results, key=lambda r: (r["accepted"], r["offers"], r["applications"]), reverse=True)


def ctc_distribution_analysis(offers: list[dict[str, Any]], jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute salary/CTC distribution bands from non-declined offers."""
    job_ctc = {str(j["job_id"]): _number(j.get("ctc_lpa")) for j in jobs}
    ctcs: list[float] = []
    for o in offers:
        if str(o.get("acceptance_status") or "").lower() == "declined":
            continue
        val = _number(o.get("ctc_lpa"))
        if val is None:
            val = job_ctc.get(str(o.get("job_id") or ""))
        if val is not None:
            ctcs.append(val)

    buckets = {"< 10 LPA": 0, "10 - 14 LPA": 0, "14 - 18 LPA": 0, "18+ LPA": 0}
    for c in ctcs:
        if c < 10:
            buckets["< 10 LPA"] += 1
        elif c < 14:
            buckets["10 - 14 LPA"] += 1
        elif c < 18:
            buckets["14 - 18 LPA"] += 1
        else:
            buckets["18+ LPA"] += 1

    return {
        "count": len(ctcs),
        "min_lpa": round(min(ctcs), 2) if ctcs else None,
        "median_lpa": round(statistics.median(ctcs), 2) if ctcs else None,
        "mean_lpa": round(sum(ctcs) / len(ctcs), 2) if ctcs else None,
        "max_lpa": round(max(ctcs), 2) if ctcs else None,
        "bands": [{"band": k, "count": v} for k, v in buckets.items()],
    }


def assess_student_readiness(
    student: dict[str, Any],
    feedback_info: dict[str, Any] | None = None,
    has_resume: bool = False,
    target_job_rules: dict[str, Any] | None = None,
    resume_text: str = "",
) -> dict[str, Any]:
    """Transparent, rule-based student readiness scoring (0-100) with explicit reasons.

    Advisory only: completely separate from deterministic mandatory eligibility.
    """
    feedback_info = feedback_info or {}
    reasons: list[str] = []
    recommendations: list[str] = []
    intervention_flags: list[str] = []

    # 1. Academic foundation (0-30 pts)
    pgdm = _number(student.get("pgdm_pct"))
    grad = _number(student.get("graduation_pct"))
    acad_pts = 0
    if pgdm is not None:
        acad_pts += round(min(pgdm, 100.0) * 0.20)
        if pgdm < 60.0:
            intervention_flags.append(f"Low PGDM % ({pgdm}%)")
            recommendations.append("Prioritize academic tutoring and roles without strict 60% PGDM cutoffs.")
    else:
        intervention_flags.append("Missing PGDM %")
        recommendations.append("Update PGDM percentage in student profile.")

    if grad is not None:
        acad_pts += round(min(grad, 100.0) * 0.10)
    else:
        intervention_flags.append("Missing Graduation %")
    reasons.append(f"Academics: {acad_pts}/30 pts (PGDM={pgdm if pgdm is not None else 'N/A'}, Grad={grad if grad is not None else 'N/A'})")

    # 2. Work experience (0-15 pts)
    exp = _number(student.get("experience_years"))
    exp_pts = min(15, round((exp or 0.0) * 5))
    reasons.append(f"Experience: {exp_pts}/15 pts ({exp if exp is not None else 0} yrs)")

    # 3. Faculty communication & teamwork (0-30 pts)
    avg_comm = _number(feedback_info.get("avg_communication"))
    avg_team = _number(feedback_info.get("avg_teamwork"))
    comm_pts = 0
    if avg_comm is not None:
        comm_pts += round((avg_comm / 5.0) * 20)
        if avg_comm < 2.5:
            intervention_flags.append(f"Low communication rating ({avg_comm}/5)")
            recommendations.append("Enroll in faculty mock PI & communication coaching.")
    else:
        intervention_flags.append("No faculty feedback")
        recommendations.append("Schedule baseline faculty rubric evaluation.")
    if avg_team is not None:
        comm_pts += round((avg_team / 5.0) * 10)
    reasons.append(f"Faculty readiness: {comm_pts}/30 pts (Comm={avg_comm if avg_comm is not None else 'N/A'}, Team={avg_team if avg_team is not None else 'N/A'})")

    # 4. Skills & resume completeness (0-25 pts)
    raw_skills = [s.strip() for s in str(student.get("skills") or "").split(",") if s.strip() and s.strip().lower() != "nan"]
    skill_pts = min(15, len(raw_skills) * 3)
    resume_pts = 10 if has_resume else 0
    if not has_resume:
        intervention_flags.append("No linked resume")
        recommendations.append("Upload and link a structured resume PDF.")
    if len(raw_skills) < 3:
        recommendations.append("Expand verified technical/domain skills in profile.")

    missing_target_skills: list[str] = []
    if target_job_rules and target_job_rules.get("preferred_skills"):
        sm = skill_match(str(student.get("skills") or ""), str(target_job_rules.get("preferred_skills") or ""), resume_text=resume_text)
        missing_target_skills = sm["missing"]
        if missing_target_skills:
            recommendations.append(f"Bridge target JD skill gaps: {', '.join(missing_target_skills[:5])}.")

    reasons.append(f"Skills & resume: {skill_pts + resume_pts}/25 pts ({len(raw_skills)} skills, resume={'Yes' if has_resume else 'No'})")

    total_score = min(100, acad_pts + exp_pts + comm_pts + skill_pts + resume_pts)
    tier = "Placement Ready" if total_score >= 75 else ("Developing" if total_score >= 55 else "Needs Intervention")
    needs_intervention = len(intervention_flags) > 0 and (total_score < 60 or any("Low " in f for f in intervention_flags))

    return {
        "student_id": str(student.get("student_id") or ""),
        "name": str(student.get("name") or ""),
        "readiness_score": total_score,
        "tier": tier,
        "needs_intervention": needs_intervention,
        "intervention_flags": intervention_flags,
        "missing_target_skills": missing_target_skills,
        "reasons": reasons,
        "recommendations": recommendations or ["Maintain mock interview practice and target aligned roles."],
        "disclaimer": "Advisory readiness score only; not a hiring decision or mandatory eligibility check.",
    }


def cohort_skill_gap_report(
    students: list[dict[str, Any]],
    jobs: list[dict[str, Any]],
    resumes_by_student: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Compare preferred skills across active JDs against student profiles and linked resumes."""
    resumes_by_student = resumes_by_student or {}
    demand: Counter[str] = Counter()
    for j in jobs:
        if str(j.get("status") or "Active") != "Active":
            continue
        rules = json.loads(j.get("rules_json") or "{}") if isinstance(j.get("rules_json"), str) else (j.get("rules_json") or {})
        pref = str(rules.get("preferred_skills") or "")
        for token in pref.split(","):
            clean = token.strip().lower()
            if clean:
                demand[clean] += 1

    total_stu = len(students)
    rows = []
    for skill, job_cnt in demand.most_common(15):
        matched_cnt = 0
        for s in students:
            sid = str(s["student_id"])
            sm = skill_match(str(s.get("skills") or ""), skill, resume_text=resumes_by_student.get(sid, ""))
            if sm["matched"]:
                matched_cnt += 1
        coverage = round(100.0 * matched_cnt / total_stu, 1) if total_stu else 0.0
        rows.append(
            {
                "skill": skill,
                "active_jobs_requiring": job_cnt,
                "students_with_skill": matched_cnt,
                "cohort_coverage_pct": coverage,
                "gap_pct": round(100.0 - coverage, 1),
            }
        )
    return rows


def generate_recruitment_insights(
    students: list[dict[str, Any]],
    jobs: list[dict[str, Any]],
    apps: list[dict[str, Any]],
    offers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Produce explainable recruitment insights on eligibility bottlenecks and hiring outcomes."""
    offers = offers or []
    eligibility_blocks: Counter[str] = Counter()
    for j in jobs:
        if str(j.get("status") or "Active") != "Active":
            continue
        rules = json.loads(j.get("rules_json") or "{}") if isinstance(j.get("rules_json"), str) else (j.get("rules_json") or {})
        for s in students:
            elig = assess_eligibility(s, rules)
            for chk in elig["checks"]:
                if chk["status"] in {"fail", "missing"}:
                    eligibility_blocks[f"{chk['criterion']} ({chk['status']})"] += 1

    comp_perf = company_recruitment_performance(jobs, apps, offers)
    spec_perf = specialization_placement_analysis(students, apps, offers)
    insights: list[str] = []

    if eligibility_blocks:
        top_blocker, blk_cnt = eligibility_blocks.most_common(1)[0]
        insights.append(f"Top recurring eligibility bottleneck across active roles: {top_blocker} ({blk_cnt} student-role checks).")

    strong_cos = [c for c in comp_perf if c["applications"] >= 3 and c["offers"] > 0]
    if strong_cos:
        best_co = max(strong_cos, key=lambda c: c["conversion_pct"])
        insights.append(f"Highest offer conversion among recruiters in this dataset (n>=3 apps): {best_co['company']} at {best_co['conversion_pct']}% ({best_co['offers']}/{best_co['applications']} apps).")

    if spec_perf:
        top_spec = spec_perf[0]
        low_spec = spec_perf[-1]
        insights.append(f"Strongest specialization placement rate: {top_spec['specialization']} ({top_spec['placement_rate_pct']}%); lowest: {low_spec['specialization']} ({low_spec['placement_rate_pct']}%).")

    return {
        "eligibility_bottlenecks": [{"criterion": k, "occurrences": v} for k, v in eligibility_blocks.most_common(10)],
        "company_performance": comp_perf,
        "specialization_performance": spec_perf,
        "insights": insights,
    }
