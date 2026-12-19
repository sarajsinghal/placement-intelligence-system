"""Validated atomic CSV/XLSX importers for PlacementQ datasets."""
from __future__ import annotations

import json
import math
import sqlite3
from typing import Any

import pandas as pd

from core.storage import record_audit, save_job_with_version


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if pd.isna(val):
        return True
    return str(val).strip() == "" or str(val).strip().lower() == "nan"


def _clean_str(val: Any, default: str = "") -> str:
    return default if _is_missing(val) else str(val).strip()


def _clean_opt_str(val: Any) -> str | None:
    return None if _is_missing(val) else str(val).strip()


def _clean_float(val: Any) -> float | None:
    if _is_missing(val):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def import_students_df(
    con: sqlite3.Connection,
    df: pd.DataFrame,
    *,
    actor: str = "system",
    source_name: str = "upload",
) -> dict[str, Any]:
    """Validate and upsert student records atomically."""
    required = {"student_id", "name"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        return {"imported": 0, "skipped": len(df), "errors": [f"Missing required columns: {', '.join(sorted(missing_cols))}"], "warnings": []}

    errors: list[str] = []
    warnings: list[str] = []
    dup_ids = df[df["student_id"].notna() & df.duplicated("student_id", keep=False)]["student_id"].astype(str).unique().tolist()
    if dup_ids:
        warnings.append(f"Duplicate student_id values in file (last row wins): {', '.join(dup_ids[:10])}")

    known_cols = {"student_id", "name", "email", "specialization", "graduation_pct", "pgdm_pct", "experience_years", "skills"}
    prepared: list[tuple] = []
    skipped = 0

    for idx, row in enumerate(df.to_dict("records"), start=2):
        sid = _clean_str(row.get("student_id"))
        name = _clean_str(row.get("name"))
        if not sid or not name:
            skipped += 1
            errors.append(f"Row {idx}: student_id and name are required.")
            continue

        grad = _clean_float(row.get("graduation_pct"))
        pgdm = _clean_float(row.get("pgdm_pct"))
        exp = _clean_float(row.get("experience_years"))
        if grad is not None and not (0 <= grad <= 100):
            errors.append(f"Row {idx} ({sid}): graduation_pct={grad} out of 0-100 range.")
            skipped += 1
            continue
        if pgdm is not None and not (0 <= pgdm <= 100):
            errors.append(f"Row {idx} ({sid}): pgdm_pct={pgdm} out of 0-100 range.")
            skipped += 1
            continue
        if exp is not None and not (0 <= exp <= 50):
            errors.append(f"Row {idx} ({sid}): experience_years={exp} out of 0-50 range.")
            skipped += 1
            continue

        extra = {
            k: (None if _is_missing(v) else v)
            for k, v in row.items()
            if k not in known_cols
        }
        prepared.append(
            (
                sid,
                name,
                _clean_opt_str(row.get("email")),
                _clean_opt_str(row.get("specialization")),
                grad,
                pgdm,
                exp,
                _clean_str(row.get("skills")),
                json.dumps(extra, default=str),
            )
        )

    if prepared:
        try:
            with con:
                con.executemany(
                    """
                    INSERT INTO students(student_id, name, email, specialization, graduation_pct, pgdm_pct, experience_years, skills, profile_json)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(student_id) DO UPDATE SET
                        name=excluded.name,
                        email=excluded.email,
                        specialization=excluded.specialization,
                        graduation_pct=excluded.graduation_pct,
                        pgdm_pct=excluded.pgdm_pct,
                        experience_years=excluded.experience_years,
                        skills=excluded.skills,
                        profile_json=excluded.profile_json
                    """,
                    prepared,
                )
                record_audit(
                    con,
                    actor=actor,
                    action="import",
                    entity="students",
                    entity_id=source_name,
                    details=f"imported={len(prepared)}",
                )
        except sqlite3.Error as exc:
            return {
                "imported": 0,
                "skipped": len(df),
                "errors": [f"Import batch rolled back; no records imported: {exc}"],
                "warnings": warnings,
            }

    return {"imported": len(prepared), "skipped": skipped, "errors": errors, "warnings": warnings}


def import_applications_df(
    con: sqlite3.Connection,
    df: pd.DataFrame,
    *,
    actor: str = "system",
    source_name: str = "upload",
) -> dict[str, Any]:
    """Validate and import bulk applications with FK and duplicate checks."""
    required = {"application_id", "student_id", "job_id"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        return {"imported": 0, "skipped": len(df), "errors": [f"Missing required columns: {', '.join(sorted(missing_cols))}"], "warnings": []}

    existing_students = {r[0] for r in con.execute("SELECT student_id FROM students").fetchall()}
    job_versions = {r[0]: (r[1] or 1) for r in con.execute("SELECT job_id, version FROM jobs").fetchall()}
    existing_apps = {r[0] for r in con.execute("SELECT application_id FROM applications").fetchall()}
    existing_pairs = {(r[0], r[1]) for r in con.execute("SELECT student_id, job_id FROM applications").fetchall()}

    errors: list[str] = []
    warnings: list[str] = []
    app_rows: list[tuple] = []
    event_rows: list[tuple] = []
    skipped = 0

    for idx, row in enumerate(df.to_dict("records"), start=2):
        app_id = _clean_str(row.get("application_id"))
        sid = _clean_str(row.get("student_id"))
        jid = _clean_str(row.get("job_id"))
        if not app_id or not sid or not jid:
            skipped += 1
            errors.append(f"Row {idx}: application_id, student_id, and job_id are required.")
            continue
        if sid not in existing_students:
            skipped += 1
            errors.append(f"Row {idx} ({app_id}): unknown student_id '{sid}'.")
            continue
        if jid not in job_versions:
            skipped += 1
            errors.append(f"Row {idx} ({app_id}): unknown job_id '{jid}'.")
            continue
        if app_id in existing_apps or (sid, jid) in existing_pairs:
            skipped += 1
            warnings.append(f"Row {idx} ({app_id}): duplicate application or student/job nomination skipped.")
            continue

        stage = _clean_str(row.get("stage"), "Applied")
        applied_at = _clean_str(row.get("applied_at"), pd.Timestamp.now().isoformat())
        non_app = _clean_opt_str(row.get("non_application_reason"))
        rej_reason = _clean_opt_str(row.get("rejection_reason"))

        existing_apps.add(app_id)
        existing_pairs.add((sid, jid))
        app_rows.append((app_id, sid, jid, job_versions[jid], applied_at, stage, non_app, rej_reason))
        event_rows.append((app_id, stage, "Imported", rej_reason, applied_at, actor))

    if app_rows:
        try:
            with con:
                con.executemany(
                    """
                    INSERT INTO applications(application_id, student_id, job_id, job_version, applied_at, stage, non_application_reason, rejection_reason)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    app_rows,
                )
                con.executemany(
                    """
                    INSERT INTO stage_events(application_id, stage, result, rejection_reason, occurred_at, actor)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    event_rows,
                )
                record_audit(
                    con,
                    actor=actor,
                    action="import",
                    entity="applications",
                    entity_id=source_name,
                    details=f"imported={len(app_rows)}",
                )
        except sqlite3.Error as exc:
            return {
                "imported": 0,
                "skipped": len(df),
                "errors": [f"Import batch rolled back; no records imported: {exc}"],
                "warnings": warnings,
            }

    return {"imported": len(app_rows), "skipped": skipped, "errors": errors, "warnings": warnings}


def import_selection_results_df(
    con: sqlite3.Connection,
    df: pd.DataFrame,
    *,
    actor: str = "system",
    source_name: str = "upload",
) -> dict[str, Any]:
    """Validate and import stage/selection result events and update application stages."""
    required = {"application_id", "stage"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        return {"imported": 0, "skipped": len(df), "errors": [f"Missing required columns: {', '.join(sorted(missing_cols))}"], "warnings": []}

    existing_apps = {r[0] for r in con.execute("SELECT application_id FROM applications").fetchall()}
    errors: list[str] = []
    warnings: list[str] = []
    events: list[tuple] = []
    updates: list[tuple] = []
    skipped = 0

    for idx, row in enumerate(df.to_dict("records"), start=2):
        app_id = _clean_str(row.get("application_id"))
        stage = _clean_str(row.get("stage"))
        if not app_id or not stage:
            skipped += 1
            errors.append(f"Row {idx}: application_id and stage are required.")
            continue
        if app_id not in existing_apps:
            skipped += 1
            errors.append(f"Row {idx} ({app_id}): application_id does not exist.")
            continue

        result = _clean_opt_str(row.get("result"))
        rej_reason = _clean_opt_str(row.get("rejection_reason"))
        occurred_at = _clean_str(row.get("occurred_at"), pd.Timestamp.now().isoformat())
        events.append((app_id, stage, result, rej_reason, occurred_at, actor))
        updates.append((stage, rej_reason, app_id))

    if events:
        try:
            with con:
                con.executemany(
                    """
                    INSERT INTO stage_events(application_id, stage, result, rejection_reason, occurred_at, actor)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    events,
                )
                for stage, rej_reason, app_id in updates:
                    if rej_reason is not None:
                        con.execute("UPDATE applications SET stage=?, rejection_reason=? WHERE application_id=?", (stage, rej_reason, app_id))
                    else:
                        con.execute("UPDATE applications SET stage=? WHERE application_id=?", (stage, app_id))
                record_audit(
                    con,
                    actor=actor,
                    action="import",
                    entity="selection_results",
                    entity_id=source_name,
                    details=f"imported={len(events)}",
                )
        except sqlite3.Error as exc:
            return {
                "imported": 0,
                "skipped": len(df),
                "errors": [f"Import batch rolled back; no records imported: {exc}"],
                "warnings": warnings,
            }

    return {"imported": len(events), "skipped": skipped, "errors": errors, "warnings": warnings}


def import_feedback_df(
    con: sqlite3.Connection,
    df: pd.DataFrame,
    *,
    actor: str = "system",
    source_name: str = "upload",
) -> dict[str, Any]:
    """Validate and import faculty feedback rows into the feedback table."""
    required = {"student_id", "communication", "teamwork"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        return {"imported": 0, "skipped": len(df), "errors": [f"Missing required columns: {', '.join(sorted(missing_cols))}"], "warnings": []}

    existing_students = {r[0] for r in con.execute("SELECT student_id FROM students").fetchall()}
    errors: list[str] = []
    warnings: list[str] = []
    rows_to_insert: list[tuple] = []
    skipped = 0

    for idx, row in enumerate(df.to_dict("records"), start=2):
        sid = _clean_str(row.get("student_id"))
        if not sid or sid not in existing_students:
            skipped += 1
            errors.append(f"Row {idx}: unknown or missing student_id '{sid}'.")
            continue

        comm = _clean_float(row.get("communication"))
        team = _clean_float(row.get("teamwork"))
        if comm is None or not (1 <= comm <= 5) or team is None or not (1 <= team <= 5):
            skipped += 1
            errors.append(f"Row {idx} ({sid}): communication and teamwork scores must be between 1 and 5.")
            continue

        faculty_id = _clean_str(row.get("faculty_id"), actor)
        date_val = _clean_str(row.get("date"), pd.Timestamp.now().date().isoformat())
        comments = _clean_str(row.get("comments"))
        rubric_json = json.dumps({"communication": comm, "teamwork": team})
        rows_to_insert.append((sid, faculty_id, date_val, rubric_json, comments))

    if rows_to_insert:
        try:
            with con:
                con.executemany(
                    "INSERT INTO feedback(student_id, faculty_id, date, rubric_json, comments) VALUES(?, ?, ?, ?, ?)",
                    rows_to_insert,
                )
                record_audit(
                    con,
                    actor=actor,
                    action="import",
                    entity="feedback",
                    entity_id=source_name,
                    details=f"imported={len(rows_to_insert)}",
                )
        except sqlite3.Error as exc:
            return {
                "imported": 0,
                "skipped": len(df),
                "errors": [f"Import batch rolled back; no records imported: {exc}"],
                "warnings": warnings,
            }

    return {"imported": len(rows_to_insert), "skipped": skipped, "errors": errors, "warnings": warnings}


def import_jobs_df(
    con: sqlite3.Connection,
    df: pd.DataFrame,
    *,
    actor: str = "system",
    source_name: str = "upload",
) -> dict[str, Any]:
    """Validate and import job descriptions while preserving rule version history."""
    required = {"job_id", "title"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        return {"imported": 0, "skipped": len(df), "errors": [f"Missing required columns: {', '.join(sorted(missing_cols))}"], "warnings": []}

    errors: list[str] = []
    prepared: list[dict[str, Any]] = []
    skipped = 0
    for idx, row in enumerate(df.to_dict("records"), start=2):
        jid = _clean_str(row.get("job_id"))
        title = _clean_str(row.get("title"))
        if not jid or not title:
            skipped += 1
            errors.append(f"Row {idx}: job_id and title are required.")
            continue
        rules = {
            "graduation_min": _clean_float(row.get("graduation_min")),
            "pgdm_min": _clean_float(row.get("pgdm_min")),
            "experience_min_years": _clean_float(row.get("experience_min_years")),
            "specialization": _clean_str(row.get("specialization")),
            "preferred_skills": _clean_str(row.get("preferred_skills")),
        }
        prepared.append(
            {
                "job_id": jid,
                "company": _clean_str(row.get("company")),
                "title": title,
                "jd_text": _clean_str(row.get("jd_text")),
                "rules": rules,
            }
        )

    if not prepared:
        return {"imported": 0, "skipped": skipped, "errors": errors, "warnings": []}

    try:
        with con:
            for job in prepared:
                save_job_with_version(
                    con,
                    job_id=job["job_id"],
                    company=job["company"],
                    title=job["title"],
                    jd_text=job["jd_text"],
                    rules=job["rules"],
                    actor=actor,
                    commit=False,
                )
            record_audit(
                con,
                actor=actor,
                action="import",
                entity="jobs",
                entity_id=source_name,
                details=f"imported={len(prepared)}",
            )
    except sqlite3.Error as exc:
        return {
            "imported": 0,
            "skipped": len(df),
            "errors": errors + [f"Import batch rolled back; no records imported: {exc}"],
            "warnings": [],
        }

    return {"imported": len(prepared), "skipped": skipped, "errors": errors, "warnings": []}
