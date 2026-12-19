"""Deterministic eligibility, resume/skill matching, funnel, and cohort analytics."""
from __future__ import annotations

from collections import Counter
import json
import re
from typing import Any

PIPELINE_STAGES = [
    "Nominated",
    "Applied",
    "Shortlisted",
    "Assessment",
    "Group Discussion",
    "Personal Interview",
    "Offer",
    "Accepted",
    "Rejected",
    "Withdrawn",
]

# The ordered funnel reports the eight forward-progression stages. Rejected and
# Withdrawn remain application outcomes, not additional forward-conversion steps.
FUNNEL_ORDER = [
    "Nominated",
    "Applied",
    "Shortlisted",
    "Assessment",
    "Group Discussion",
    "Personal Interview",
    "Offer",
    "Accepted",
]

STAGE_ALIASES = {
    "screening": "Shortlisted",
    "gd": "Group Discussion",
    "pi1": "Personal Interview",
    "pi2": "Personal Interview",
}

REJECTION_REASONS = [
    "Technical / Domain Gap",
    "Communication / Soft Skills",
    "Case / Problem Solving",
    "Culture / Role Fit",
    "Eligibility / Document Mismatch",
    "Compensation / Location",
    "Candidate Withdrew",
    "Other",
]

OFFER_STAGES = {"offer", "accepted"}
SELECTED_STAGES = {"offer", "accepted", "rejected offer"}

SKILL_ALIASES = {
    "ms excel": "excel",
    "microsoft excel": "excel",
    "powerbi": "power bi",
    "power-bi": "power bi",
    "postgres": "postgresql",
    "ml": "machine learning",
    "dl": "deep learning",
    "ga": "google analytics",
    "ga4": "google analytics",
    "fin modeling": "financial modeling",
    "b2b": "b2b sales",
    "hr": "human resources",
}


def _number(value: Any) -> float | None:
    try:
        if value is None or str(value).strip() == "" or str(value).strip().lower() == "nan":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _norm_skill(token: str) -> str:
    cleaned = re.sub(r"\s+", " ", token.strip().lower())
    return SKILL_ALIASES.get(cleaned, cleaned)


def _split_skills(raw: str) -> set[str]:
    return {
        _norm_skill(x)
        for x in re.split(r"[,;|\n]", raw or "")
        if x.strip() and x.strip().lower() != "nan"
    }


def assess_eligibility(student: dict, job: dict) -> dict:
    """Apply explicit mandatory thresholds; missing evidence is never treated as pass."""
    checks = []
    requirements = [
        ("graduation_min", "graduation_pct", "Graduation percentage"),
        ("pgdm_min", "pgdm_pct", "PGDM percentage"),
        ("experience_min_years", "experience_years", "Experience years"),
    ]
    for rule, field, label in requirements:
        threshold = _number(job.get(rule))
        if threshold is None:
            continue
        actual = _number(student.get(field))
        checks.append(
            {
                "criterion": label,
                "required": threshold,
                "actual": actual,
                "status": "missing" if actual is None else ("pass" if actual >= threshold else "fail"),
            }
        )

    raw_spec = str(job.get("specialization") or "").strip()
    if raw_spec and raw_spec.lower() != "nan":
        allowed_specs = [s.strip().lower() for s in re.split(r"[,;|/]", raw_spec) if s.strip()]
        actual = str(student.get("specialization") or "").strip()
        if actual.lower() == "nan":
            actual = ""
        checks.append(
            {
                "criterion": "Specialization",
                "required": raw_spec,
                "actual": actual or None,
                "status": "missing"
                if not actual
                else ("pass" if actual.lower() in allowed_specs else "fail"),
            }
        )

    statuses = {c["status"] for c in checks}
    result = (
        "ineligible"
        if "fail" in statuses
        else ("needs-verification" if "missing" in statuses else "eligible")
    )
    return {
        "classification": result,
        "checks": checks,
        "explanation": (
            "One or more mandatory criteria failed."
            if result == "ineligible"
            else (
                "Required evidence is incomplete; review before deciding."
                if result == "needs-verification"
                else "All configured mandatory criteria passed."
            )
        ),
    }


def skill_match(student_skills: str, preferred_skills: str, resume_text: str = "") -> dict:
    """Transparent token + resume overlap for discovery only; not an eligibility decision."""
    have = _split_skills(student_skills)
    want = _split_skills(preferred_skills)
    resume_lower = (resume_text or "").lower()

    matched_profile: list[str] = []
    matched_resume: list[str] = []
    missing: list[str] = []

    for skill in sorted(want):
        if skill in have:
            matched_profile.append(skill)
        else:
            candidates = [skill] + [alias for alias, canonical in SKILL_ALIASES.items() if canonical == skill]
            if resume_lower and any(
                re.search(rf"(?<![a-z0-9]){re.escape(cand)}(?![a-z0-9])", resume_lower)
                for cand in candidates
            ):
                matched_resume.append(skill)
            else:
                missing.append(skill)

    matched = sorted(set(matched_profile) | set(matched_resume))
    return {
        "score_pct": round(100 * len(matched) / len(want)) if want else None,
        "matched": matched,
        "matched_from_profile": sorted(matched_profile),
        "matched_from_resume": sorted(matched_resume),
        "missing": missing,
        "label": "Discovery signal only; not used for eligibility.",
    }


def _resolved_stages(applications: list[dict], events: list[dict] | None = None) -> dict[str, str]:
    """Resolve current stage per application, preferring latest event when available."""
    current: dict[str, str] = {
        str(a.get("application_id")): str(a.get("stage") or "Applied")
        for a in applications
        if a.get("application_id") is not None
    }
    for e in events or []:
        app_id = str(e.get("application_id"))
        if app_id in current or not applications:
            current[app_id] = str(e.get("stage") or current.get(app_id, "Applied"))
    return current


def funnel_summary(applications: list[dict], events: list[dict] | None = None) -> dict:
    """Count one resolved current stage per application and summarize current outcomes.

    When ordered events are supplied, the last event for an application overrides
    its stored stage. This is a current-stage snapshot, not historical stage reach.
    """
    current = _resolved_stages(applications, events)
    stage_counts = Counter(current.values())
    lower_stages = [s.lower() for s in current.values()]

    offers = sum(1 for s in lower_stages if s in OFFER_STAGES)
    accepted = sum(1 for s in lower_stages if s == "accepted")
    pending_offers = sum(1 for s in lower_stages if s == "offer")
    selected = sum(1 for s in lower_stages if s in SELECTED_STAGES)
    rejected = sum(1 for s in lower_stages if s == "rejected")
    withdrawn = sum(1 for s in lower_stages if s == "withdrawn")

    return {
        "applications": len(applications),
        "stages": dict(stage_counts),
        "offers": offers,
        "accepted": accepted,
        "pending_offers": pending_offers,
        "selected": selected,
        "rejected": rejected,
        "withdrawn": withdrawn,
    }


def stage_conversion_analytics(applications: list[dict], events: list[dict] | None = None) -> list[dict]:
    """Compute historical reach across the eight forward stages using stage events.

    A rejected or withdrawn application still counts at every earlier stage present
    in its event history; current terminal state does not erase prior reach.
    """
    if not applications:
        return []

    def _canon_stage(raw_stage: str) -> str:
        s = str(raw_stage or "Applied").strip()
        return STAGE_ALIASES.get(s.lower(), s)

    reached_by_app: dict[str, set[str]] = {}
    for app in applications:
        app_id = str(app.get("application_id"))
        reached_by_app[app_id] = {_canon_stage(str(app.get("stage") or "Applied"))}
    for ev in events or []:
        app_id = str(ev.get("application_id"))
        if app_id in reached_by_app and ev.get("stage"):
            reached_by_app[app_id].add(_canon_stage(str(ev["stage"])))

    rows: list[dict] = []
    prev_count: int | None = None
    total_apps = len(applications)
    for stage in FUNNEL_ORDER:
        count = sum(1 for stages in reached_by_app.values() if stage in stages)
        conv_from_prev = round(100 * count / prev_count, 1) if (prev_count and prev_count > 0) else None
        drop_from_prev = max(prev_count - count, 0) if prev_count is not None else 0
        pct_of_total = round(100 * count / total_apps, 1) if total_apps else 0.0
        rows.append(
            {
                "stage": stage,
                "reached_count": count,
                "pct_of_applications": pct_of_total,
                "conversion_from_prev_pct": conv_from_prev,
                "drop_off_from_prev": drop_from_prev,
            }
        )
        prev_count = count
    return rows


def communication_band_from_score(score: float | None) -> str:
    """Map average faculty communication rubric score (1-5) to a descriptive band."""
    if score is None:
        return "No Feedback"
    if score >= 4.0:
        return "High (>=4.0)"
    if score >= 2.5:
        return "Developing (2.5-3.9)"
    return "Needs Coaching (<2.5)"


def student_feedback_summary(feedback_rows: list[dict]) -> dict[str, dict[str, Any]]:
    """Aggregate communication & teamwork scores per student from faculty feedback."""
    grouped: dict[str, dict[str, list[float]]] = {}
    for row in feedback_rows:
        sid = str(row.get("student_id") or "").strip()
        if not sid:
            continue
        rubric_raw = row.get("rubric_json")
        rubric: dict[str, Any] = {}
        if isinstance(rubric_raw, dict):
            rubric = rubric_raw
        elif isinstance(rubric_raw, str) and rubric_raw.strip():
            try:
                rubric = json.loads(rubric_raw)
            except json.JSONDecodeError:
                rubric = {}

        comm = _number(row.get("communication", rubric.get("communication")))
        team = _number(row.get("teamwork", rubric.get("teamwork")))
        bucket = grouped.setdefault(sid, {"comm": [], "team": [], "count": []})
        bucket["count"].append(1.0)
        if comm is not None:
            bucket["comm"].append(comm)
        if team is not None:
            bucket["team"].append(team)

    summary: dict[str, dict[str, Any]] = {}
    for sid, vals in grouped.items():
        avg_comm = round(sum(vals["comm"]) / len(vals["comm"]), 2) if vals["comm"] else None
        avg_team = round(sum(vals["team"]) / len(vals["team"]), 2) if vals["team"] else None
        summary[sid] = {
            "feedback_count": len(vals["count"]),
            "avg_communication": avg_comm,
            "avg_teamwork": avg_team,
            "communication_band": communication_band_from_score(avg_comm),
        }
    return summary


def descriptive_root_causes(rows: list[dict], min_group: int = 3) -> dict:
    """Summarize observed outcomes by cohort; associations are not causal claims."""
    cohorts: dict[str, list[dict]] = {}
    for row in rows:
        for dim in ("specialization", "experience_band", "communication_band"):
            raw_val = row.get(dim)
            value = str(raw_val).strip() if raw_val is not None and str(raw_val).strip() not in ("", "nan") else "Unknown"
            cohorts.setdefault(dim, []).append(
                {"value": value, "outcome": str(row.get("outcome", "unknown")).lower()}
            )
    results = {}
    for dim, items in cohorts.items():
        groups: dict[str, list[str]] = {}
        for item in items:
            groups.setdefault(item["value"], []).append(item["outcome"])
        results[dim] = [
            {
                "group": k,
                "n": len(v),
                "offers": sum(x in OFFER_STAGES for x in v),
                "offer_rate_pct": round(100 * sum(x in OFFER_STAGES for x in v) / len(v), 1)
                if len(v) >= min_group
                else None,
                "warning": None if len(v) >= min_group else f"Small sample (n<{min_group}); rate suppressed.",
            }
            for k, v in sorted(groups.items())
        ]
    return {
        "method": "Descriptive cohort comparison; associations only, not causal findings.",
        "dimensions": results,
    }


def rejection_breakdown(applications: list[dict], events: list[dict] | None = None) -> list[dict]:
    """Summarize rejected applications by structured rejection reason."""
    reason_by_app: dict[str, str] = {}
    for ev in events or []:
        if str(ev.get("stage", "")).lower() == "rejected" and ev.get("rejection_reason"):
            reason_by_app[str(ev["application_id"])] = str(ev["rejection_reason"]).strip()

    counts: Counter[str] = Counter()
    for app in applications:
        if str(app.get("stage", "")).lower() == "rejected":
            app_id = str(app.get("application_id"))
            reason = str(app.get("rejection_reason") or "").strip() or reason_by_app.get(app_id, "")
            counts[reason or "Unspecified"] += 1

    total = sum(counts.values())
    return [
        {
            "rejection_reason": reason,
            "count": count,
            "share_pct": round(100 * count / total, 1) if total else 0.0,
        }
        for reason, count in counts.most_common()
    ]
