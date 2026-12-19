"""Shared database access, data loaders, and export utilities for PlacementQ."""
from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
import sqlite3
from typing import Any
import unicodedata

import pandas as pd
import streamlit as st

from core.demo_data import populate_synthetic_db
from core.storage import connect

ROOT = Path(__file__).resolve().parents[1]
LIVE_DATA_MODE = "Live DB (placement.db)"
SYNTHETIC_DATA_MODE = "Synthetic Demo DB (isolated)"


class DatabaseConfigurationError(ValueError):
    """Raised when the selected workspace conflicts with configured database paths."""


@dataclass(frozen=True)
class DatabaseConfig:
    path: str
    dataset_kind: str
    report_label: str
    is_synthetic: bool = False


def resolve_database_config(
    workspace_mode: str,
    configured_path: str | None,
    *,
    root: str | Path = ROOT,
) -> DatabaseConfig:
    """Resolve the database path and its provenance label from one authoritative input."""
    project_root = Path(root).resolve()
    live_path = (project_root / "placement.db").resolve()
    demo_path = (project_root / "demo_placement.db").resolve()
    if workspace_mode not in {LIVE_DATA_MODE, SYNTHETIC_DATA_MODE}:
        raise DatabaseConfigurationError(f"Unknown workspace data mode: {workspace_mode!r}.")

    if configured_path is not None:
        if not str(configured_path).strip():
            raise DatabaseConfigurationError("PLACEMENTQ_DB_PATH is set but empty.")
        configured_value = str(configured_path).strip()
        if configured_value == ":memory:":
            if workspace_mode == SYNTHETIC_DATA_MODE:
                raise DatabaseConfigurationError(
                    "PLACEMENTQ_DB_PATH cannot be combined with Synthetic Demo DB mode."
                )
            return DatabaseConfig(
                ":memory:",
                "configured",
                "In-memory workspace (provenance unverified)",
            )
        if "\x00" in configured_value:
            raise DatabaseConfigurationError("PLACEMENTQ_DB_PATH contains an invalid null character.")
        try:
            override_path = Path(configured_value).expanduser().resolve()
        except (OSError, RuntimeError, ValueError) as exc:
            raise DatabaseConfigurationError(f"PLACEMENTQ_DB_PATH is invalid: {exc}") from exc
        if override_path.exists() and not override_path.is_file():
            raise DatabaseConfigurationError("PLACEMENTQ_DB_PATH must identify a database file, not a directory.")
        if workspace_mode == SYNTHETIC_DATA_MODE:
            raise DatabaseConfigurationError(
                "PLACEMENTQ_DB_PATH cannot be combined with Synthetic Demo DB mode. "
                "Unset the override or switch to Live DB mode."
            )
        if override_path == demo_path:
            raise DatabaseConfigurationError(
                "PLACEMENTQ_DB_PATH points to demo_placement.db while Live DB mode is selected."
            )
        if override_path == live_path:
            return DatabaseConfig(str(live_path), "institutional", "Institutional workspace data")
        return DatabaseConfig(
            str(override_path),
            "configured",
            "Configured workspace database (provenance unverified)",
        )

    if workspace_mode == SYNTHETIC_DATA_MODE:
        return DatabaseConfig(
            str(demo_path),
            "synthetic",
            "Synthetic demo dataset (not institutional records)",
            is_synthetic=True,
        )
    return DatabaseConfig(str(live_path), "institutional", "Institutional workspace data")


def get_database_config() -> DatabaseConfig:
    """Resolve the active workspace once using the UI selection and environment override."""
    return resolve_database_config(
        str(st.session_state.get("workspace_data_mode", LIVE_DATA_MODE)),
        os.environ.get("PLACEMENTQ_DB_PATH") if "PLACEMENTQ_DB_PATH" in os.environ else None,
    )


@st.cache_resource
def _cached_connection(db_path: str) -> sqlite3.Connection:
    return connect(db_path)


def get_active_db_path() -> str:
    """Return the resolved SQLite path without creating or changing any database."""
    return get_database_config().path


def get_db(config: DatabaseConfig | None = None) -> sqlite3.Connection:
    """Return the active SQLite connection."""
    config = config or get_database_config()
    if config.is_synthetic and not Path(config.path).exists():
        populate_synthetic_db(config.path)
    return _cached_connection(config.path)


def current_actor() -> str:
    return str(st.session_state.get("user") or "Placement Team")


def load_students_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM students ORDER BY student_id", con)


def load_companies_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM companies ORDER BY name, company_id", con)


def load_jobs_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM jobs ORDER BY job_id", con)


def load_applications_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM applications ORDER BY applied_at DESC", con)


def load_events_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM stage_events ORDER BY occurred_at, event_id", con)


def load_offers_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM offers ORDER BY offer_date DESC, offer_id DESC", con)


def load_recruitment_events_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM recruitment_events ORDER BY event_date ASC, event_time ASC, event_id DESC", con)


def load_feedback_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM feedback ORDER BY date DESC, feedback_id DESC", con)


def load_resumes_df(con: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT resume_id, student_id, filename, extracted_text, parsed_json, used_ocr, uploaded_at FROM resumes ORDER BY uploaded_at DESC, resume_id DESC",
        con,
    )


def load_audit_df(con: sqlite3.Connection, limit: int = 500) -> pd.DataFrame:
    return pd.read_sql_query(
        f"SELECT * FROM audit_log ORDER BY occurred_at DESC, audit_id DESC LIMIT {int(limit)}",
        con,
    )


def to_xlsx_bytes(df: pd.DataFrame, sheet_name: str = "Report") -> bytes:
    """Serialize a sanitized DataFrame to XLSX bytes using openpyxl."""
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        sanitize_spreadsheet_df(df).to_excel(writer, index=False, sheet_name=sheet_name[:31])
    return buf.getvalue()


def _neutralize_spreadsheet_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value

    value = "".join(
        char
        for char in value
        if unicodedata.category(char) != "Cc" or char in "\t\n\r"
    )
    first_content_index = next(
        (
            index
            for index, char in enumerate(value)
            if not char.isspace() and unicodedata.category(char) not in {"Cc", "Cf", "Zl", "Zp"}
        ),
        len(value),
    )
    first_content = value[first_content_index] if first_content_index < len(value) else ""
    if first_content in {"=", "+", "-", "@"}:
        leading = "".join(
            char
            for char in value[:first_content_index]
            if unicodedata.category(char) not in {"Cc", "Cf", "Zl", "Zp"}
        )
        return "'" + leading + value[first_content_index:]
    return value


def sanitize_spreadsheet_df(df: pd.DataFrame) -> pd.DataFrame:
    """Return an export-only copy with formula-like text cells forced to literal text."""
    sanitized = df.copy()
    for column in sanitized.columns:
        sanitized[column] = sanitized[column].map(_neutralize_spreadsheet_value)
    return sanitized


def to_csv_text(df: pd.DataFrame) -> str:
    """Serialize a sanitized CSV without altering the source DataFrame or stored records."""
    return sanitize_spreadsheet_df(df).to_csv(index=False)


def render_import_result(res: dict[str, Any], entity_label: str) -> None:
    """Render standardized import validation & commit feedback."""
    imported = res.get("imported", 0)
    skipped = res.get("skipped", 0)
    errors = res.get("errors", [])
    warnings = res.get("warnings", [])

    if imported:
        st.success(f"Imported {imported} {entity_label} record(s). Skipped: {skipped}.", icon=":material/check_circle:")
    elif errors:
        st.error(f"No {entity_label} records imported. Skipped: {skipped}.", icon=":material/error:")
    else:
        st.info(f"0 new {entity_label} records imported (skipped: {skipped}).", icon=":material/info:")

    if warnings:
        for w in warnings[:5]:
            st.warning(w, icon=":material/warning:")
    if errors:
        with st.expander(f"Validation issues ({len(errors)})", icon=":material/report:"):
            for err in errors[:50]:
                st.caption(f"• {err}")
