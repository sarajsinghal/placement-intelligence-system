"""Deterministic structured resume information extraction.

Extracts candidate profile fields (name, email, specialization, academic scores,
experience years, and skill tokens) from resume text without using any external LLM.
"""
from __future__ import annotations

import re
from typing import Any

KNOWN_SKILLS = [
    "python", "sql", "postgresql", "mysql", "excel", "ms excel", "power bi", "powerbi",
    "tableau", "r", "sas", "spss", "stata", "statistics", "machine learning", "deep learning",
    "nlp", "pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "spark", "hadoop",
    "aws", "azure", "gcp", "docker", "git", "looker", "qlik", "dbt", "airflow",
    "financial modeling", "valuation", "dcf", "equity research", "corporate finance",
    "accounting", "tally", "sap", "erp", "crm", "salesforce", "hubspot",
    "digital marketing", "seo", "sem", "google analytics", "market research", "brand management",
    "b2b sales", "account management", "supply chain", "logistics", "operations",
    "six sigma", "lean", "project management", "agile", "scrum", "jira",
    "product management", "stakeholder management", "communication", "presentation",
    "negotiation", "business analysis", "requirements gathering", "consulting",
    "hr analytics", "talent acquisition", "compensation", "organizational behavior",
]

SPECIALIZATION_KEYWORDS = {
    "Finance": ["finance", "finances", "banking", "investment", "equity", "fintech", "accounting"],
    "Marketing": ["marketing", "brand", "digital marketing", "sales", "growth"],
    "Analytics": ["analytics", "data science", "business intelligence", "data analyst"],
    "Operations": ["operations", "supply chain", "logistics", "procurement", "manufacturing"],
    "HR": ["human resources", "hr", "talent", "people operations", "organizational behavior"],
    "Consulting": ["consulting", "strategy", "management consulting"],
    "IT": ["information technology", "software", "product management", "systems"],
}


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def extract_resume_fields(text: str) -> dict[str, Any]:
    """Extract structured candidate fields and provenance notes from resume text."""
    raw_text = text or ""
    lines = [_clean(line) for line in raw_text.splitlines() if _clean(line)]
    notes: list[str] = []

    # Email
    email_match = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", raw_text)
    email = email_match.group(0).lower() if email_match else ""

    # Best-effort candidate name from explicit label or first non-contact heading line
    name = ""
    for line in lines[:8]:
        m_name = re.match(r"^(?:name|candidate\s*name)\s*[:\-]\s*(.+)$", line, flags=re.I)
        if m_name:
            name = _clean(m_name.group(1))
            break
    if not name:
        for line in lines[:5]:
            if "@" in line or re.search(r"\d{5,}", line):
                continue
            if re.search(r"\b(?:resume|curriculum vitae|cv|profile|summary)\b", line, flags=re.I):
                continue
            words = line.split()
            if 1 <= len(words) <= 5 and all(re.match(r"^[A-Za-z.\-']+$", w) for w in words):
                name = line
                break

    # Explicit or contextual academic percentages
    graduation_pct: float | None = None
    pgdm_pct: float | None = None
    for line in lines:
        if graduation_pct is None:
            m_grad = re.search(
                r"(?:graduation|b\.?\s*tech|b\.?\s*com|b\.?\s*sc|bba|ba|be|ug|undergraduate)[^%\n]{0,40}?(\d{2}(?:\.\d{1,2})?)\s*%",
                line,
                flags=re.I,
            )
            if m_grad:
                val = float(m_grad.group(1))
                if 0 <= val <= 100:
                    graduation_pct = val
        if pgdm_pct is None:
            m_pgdm = re.search(
                r"(?:pgdm|mba|post\s*graduate|pg)[^%\n]{0,40}?(\d{2}(?:\.\d{1,2})?)\s*%",
                line,
                flags=re.I,
            )
            if m_pgdm:
                val = float(m_pgdm.group(1))
                if 0 <= val <= 100:
                    pgdm_pct = val

    # Experience years
    experience_years: float | None = None
    for line in lines:
        m_exp = re.search(
            r"(?:total\s+)?(?:work\s+)?experience\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:\+?\s*)?(?:years?|yrs?)",
            line,
            flags=re.I,
        )
        if not m_exp:
            m_exp = re.search(
                r"(\d+(?:\.\d+)?)\s*(?:\+?\s*)?(?:years?|yrs?)\s+(?:of\s+)?(?:work\s+)?experience",
                line,
                flags=re.I,
            )
        if m_exp:
            val = float(m_exp.group(1))
            if 0 <= val <= 50:
                experience_years = val
                break

    # Specialization detection
    specialization = ""
    for line in lines:
        m_spec = re.match(r"^(?:speciali[sz]ation|major|stream|track)\s*[:\-]\s*(.+)$", line, flags=re.I)
        if m_spec:
            specialization = _clean(m_spec.group(1))
            break
    if not specialization:
        lower_text = raw_text.lower()
        scores: list[tuple[int, str]] = []
        for spec_name, kws in SPECIALIZATION_KEYWORDS.items():
            hits = sum(1 for kw in kws if re.search(rf"\b{re.escape(kw)}\b", lower_text))
            if hits:
                scores.append((hits, spec_name))
        if scores:
            scores.sort(reverse=True)
            specialization = scores[0][1]

    # Skill extraction: combine explicit Skills section + known skill taxonomy scan
    found_skills: list[str] = []
    seen_lower: set[str] = set()

    for line in lines:
        m_sk = re.match(r"^(?:technical\s+|key\s+|core\s+)?skills\s*[:\-]\s*(.+)$", line, flags=re.I)
        if m_sk:
            for item in re.split(r"[,;|•/]", m_sk.group(1)):
                cleaned = _clean(item)
                if cleaned and len(cleaned) <= 45 and cleaned.lower() not in seen_lower:
                    seen_lower.add(cleaned.lower())
                    found_skills.append(cleaned)

    lower_full = raw_text.lower()
    for skill in KNOWN_SKILLS:
        pattern = rf"(?<![a-z0-9]){re.escape(skill)}(?![a-z0-9])"
        if re.search(pattern, lower_full) and skill not in seen_lower:
            seen_lower.add(skill)
            found_skills.append(skill.title() if len(skill) > 3 else skill.upper())

    if not email:
        notes.append("Email not detected; verify candidate identity manually.")
    if graduation_pct is None:
        notes.append("Graduation percentage not detected.")
    if pgdm_pct is None:
        notes.append("PGDM percentage not detected.")
    if not found_skills:
        notes.append("No structured skills detected; review and enter skills manually.")

    return {
        "fields": {
            "name": name,
            "email": email,
            "specialization": specialization,
            "graduation_pct": graduation_pct,
            "pgdm_pct": pgdm_pct,
            "experience_years": experience_years,
            "skills": ", ".join(found_skills),
        },
        "skill_list": found_skills,
        "notes": notes,
    }
