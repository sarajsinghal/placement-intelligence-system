"""PlacementQ Design System — Acadex academic admin + RecruitTrack ATS light SaaS aesthetic."""
from __future__ import annotations

import html
from typing import Any

import streamlit as st

KPI_ICONS = {
    "users": "&#128101;",
    "target": "&#9678;",
    "trending": "&#8599;",
    "briefcase": "&#128188;",
    "check": "&#10003;",
    "award": "&#9733;",
}


def inject_design_tokens() -> None:
    """Inject cohesive Acadex + RecruitTrack light SaaS component styles."""
    text_primary = "#202A3B"
    text_secondary = "#7A8495"
    surface_bg = "#FFFFFF"
    surface_subtle = "#F5F7FC"
    surface_blue = "#EDF3FF"
    border_col = "#E7EBF2"
    card_shadow = "0 1px 2px rgba(32,42,59,0.04), 0 1px 4px rgba(32,42,59,0.03)"

    tones = {
        "blue": ("#EDF3FF", "#2463C5"),
        "green": ("#E8F7F3", "#279B83"),
        "orange": ("#FFF4E5", "#D97706"),
        "purple": ("#F3EEFF", "#7C3AED"),
        "red": ("#FEE2E2", "#DC2626"),
    }

    tone_css = "\n".join(
        f"""
        .pq-kpi-{name} .pq-kpi-icon {{
            background: {bg};
            color: {fg};
        }}
        """
        for name, (bg, fg) in tones.items()
    )

    st.html(
        f"""
        <style>
        .pq-brand-row {{
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 2px 0 8px 0;
            border-bottom: 1px solid {border_col};
            margin-bottom: 8px;
        }}
        .pq-logo-mark {{
            width: 30px;
            height: 30px;
            border-radius: 8px;
            background: linear-gradient(135deg, #2463C5 0%, #4B83DF 100%);
            color: #FFFFFF;
            font-weight: 700;
            font-size: 0.82rem;
            display: flex;
            align-items: center;
            justify-content: center;
            letter-spacing: -0.02em;
            flex-shrink: 0;
        }}
        .pq-brand-name {{
            font-size: 1.05rem;
            font-weight: 700;
            color: {text_primary};
            letter-spacing: -0.02em;
            line-height: 1.15;
        }}
        .pq-brand-sub {{
            font-size: 0.7rem;
            color: {text_secondary};
            font-weight: 500;
        }}
        .pq-breadcrumb-bar {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
            padding-bottom: 4px;
            border-bottom: 1px solid {border_col};
            margin-bottom: 4px;
        }}
        .pq-breadcrumb {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 0.76rem;
            color: {text_secondary};
        }}
        .pq-breadcrumb strong {{
            color: #2463C5;
            font-weight: 600;
        }}
        .pq-shell-right {{
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }}
        .pq-profile-chip {{
            display: inline-flex;
            align-items: center;
            gap: 7px;
            background: {surface_bg};
            border: 1px solid {border_col};
            border-radius: 999px;
            padding: 3px 10px 3px 4px;
            font-size: 0.76rem;
            font-weight: 600;
            color: {text_primary};
        }}
        .pq-avatar {{
            width: 22px;
            height: 22px;
            border-radius: 999px;
            background: #2463C5;
            color: #FFFFFF;
            font-size: 0.68rem;
            font-weight: 700;
            display: inline-flex;
            align-items: center;
            justify-content: center;
        }}
        .pq-kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
            gap: 12px;
            margin: 4px 0 12px 0;
        }}
        @media (max-width: 900px) {{
            .pq-kpi-grid {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}
        }}
        @media (max-width: 520px) {{
            .pq-kpi-grid {{
                grid-template-columns: 1fr;
            }}
        }}
        .pq-kpi-card {{
            background: {surface_bg};
            border: 1px solid {border_col};
            border-radius: 10px;
            padding: 12px 15px;
            box-shadow: {card_shadow};
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
        }}
        .pq-kpi-label {{
            font-size: 0.7rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {text_secondary};
            margin-bottom: 3px;
        }}
        .pq-kpi-val-row {{
            display: flex;
            align-items: baseline;
            gap: 7px;
            flex-wrap: wrap;
        }}
        .pq-kpi-value {{
            font-size: 1.45rem;
            font-weight: 700;
            color: {text_primary};
            line-height: 1.15;
        }}
        .pq-kpi-sub {{
            font-size: 0.73rem;
            color: {text_secondary};
            margin-top: 3px;
        }}
        .pq-kpi-icon {{
            width: 36px;
            height: 36px;
            border-radius: 9px;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            font-size: 0.95rem;
            font-weight: 700;
        }}
        .pq-pill {{
            display: inline-flex;
            align-items: center;
            padding: 2px 8px;
            border-radius: 999px;
            font-size: 0.7rem;
            font-weight: 600;
            line-height: 1.35;
            white-space: nowrap;
        }}
        .pq-pill-blue {{ background: #EDF3FF; color: #2463C5; }}
        .pq-pill-green {{ background: #E8F7F3; color: #279B83; }}
        .pq-pill-orange {{ background: #FFF4E5; color: #D97706; }}
        .pq-pill-purple {{ background: #F3EEFF; color: #7C3AED; }}
        .pq-pill-red {{ background: #FEE2E2; color: #DC2626; }}
        .pq-pill-gray {{ background: #F1F5F9; color: {text_secondary}; }}
        .pq-info-row {{
            background: {surface_subtle};
            border: 1px solid {border_col};
            border-radius: 8px;
            padding: 8px 12px;
            margin-bottom: 7px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
        }}
        .pq-schedule-row {{
            background: {surface_blue};
            border: 1px solid #DCE7FB;
            border-left: 3px solid #2463C5;
            border-radius: 8px;
            padding: 8px 12px;
            margin-bottom: 7px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
        }}
        .pq-info-title {{
            font-weight: 600;
            font-size: 0.85rem;
            color: {text_primary};
        }}
        .pq-info-sub {{
            font-size: 0.74rem;
            color: {text_secondary};
            margin-top: 1px;
        }}
        .pq-job-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
            gap: 10px;
            margin-top: 4px;
        }}
        .pq-job-card {{
            background: {surface_subtle};
            border: 1px solid {border_col};
            border-radius: 9px;
            padding: 10px 12px;
        }}
        .pq-job-head {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 8px;
        }}
        .pq-job-meta {{
            font-size: 0.74rem;
            color: {text_secondary};
            margin-top: 4px;
        }}
        .pq-funnel-strip {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(105px, 1fr));
            gap: 8px;
            margin: 4px 0 8px 0;
        }}
        .pq-funnel-step {{
            background: {surface_subtle};
            border: 1px solid {border_col};
            border-radius: 8px;
            padding: 8px 10px;
        }}
        .pq-funnel-name {{
            font-size: 0.68rem;
            font-weight: 600;
            color: {text_secondary};
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }}
        .pq-funnel-count {{
            font-size: 1.15rem;
            font-weight: 700;
            color: {text_primary};
            margin-top: 1px;
        }}
        .pq-funnel-pct {{
            font-size: 0.71rem;
            color: #2463C5;
            font-weight: 600;
        }}
        {tone_css}
        </style>
        """
    )


def render_sidebar_brand() -> None:
    """Render the PlacementQ brand mark in the sidebar."""
    st.html(
        """
        <div class="pq-brand-row">
            <div class="pq-logo-mark">PQ</div>
            <div>
                <div class="pq-brand-name">PlacementQ</div>
                <div class="pq-brand-sub">Acadex &middot; RecruitTrack Suite</div>
            </div>
        </div>
        """
    )


def render_page_header(title: str, subtitle: str, role: str) -> None:
    """Render compact Acadex + RecruitTrack header with breadcrumb, mode pill, and profile."""
    safe_role = html.escape(role or "Admin")
    safe_title = html.escape(title)
    initials = "".join(part[0].upper() for part in (role or "AD").split()[:2])[:2] or "PQ"
    is_synth = st.session_state.get("workspace_data_mode") == "Synthetic Demo DB (isolated)"
    mode_badge = render_status_pill("Synthetic Demo DB" if is_synth else "Live DB", "orange" if is_synth else "green")

    st.html(
        f"""
        <div class="pq-breadcrumb-bar">
            <div class="pq-breadcrumb">
                <span>PlacementQ</span> <span>/</span> <span>{safe_role}</span> <span>/</span> <strong>{safe_title}</strong>
            </div>
            <div class="pq-shell-right">
                {mode_badge}
                <div class="pq-profile-chip">
                    <span class="pq-avatar">{html.escape(initials)}</span>
                    <span>{safe_role}</span>
                </div>
            </div>
        </div>
        """
    )
    st.title(title)
    st.caption(subtitle)


def render_kpi_row(cards: list[dict[str, Any]]) -> None:
    """Render compact white Acadex-style KPI cards."""
    html_cards: list[str] = []
    for card in cards:
        tone = card.get("tone", "blue")
        icon_svg = KPI_ICONS.get(card.get("icon", "users"), KPI_ICONS["users"])
        label = html.escape(str(card.get("label", "")))
        value = html.escape(str(card.get("value", "0")))
        delta = card.get("delta")
        sub = card.get("subtitle", "")
        delta_html = ""
        if delta:
            delta_tone = card.get("delta_tone", tone)
            delta_html = f'<span class="pq-pill pq-pill-{delta_tone}">{html.escape(str(delta))}</span>'
        sub_html = f'<div class="pq-kpi-sub">{html.escape(str(sub))}</div>' if sub else ""
        html_cards.append(
            f"""
            <div class="pq-kpi-card pq-kpi-{tone}">
                <div>
                    <div class="pq-kpi-label">{label}</div>
                    <div class="pq-kpi-val-row">
                        <span class="pq-kpi-value">{value}</span>
                        {delta_html}
                    </div>
                    {sub_html}
                </div>
                <div class="pq-kpi-icon">{icon_svg}</div>
            </div>
            """
        )
    st.html(f'<div class="pq-kpi-grid">{"".join(html_cards)}</div>')


def render_funnel_strip(steps: list[dict[str, Any]]) -> None:
    """Render RecruitTrack 5-stage horizontal recruitment funnel strip."""
    cards = [
        f"""
        <div class="pq-funnel-step">
            <div class="pq-funnel-name">{html.escape(str(step['label']))}</div>
            <div class="pq-funnel-count">{html.escape(str(step['count']))}</div>
            <div class="pq-funnel-pct">{html.escape(str(step['pct']))}</div>
        </div>
        """
        for step in steps
    ]
    st.html(f'<div class="pq-funnel-strip">{"".join(cards)}</div>')


def render_job_cards(jobs: list[dict[str, Any]]) -> None:
    """Render RecruitTrack-style compact active job posting cards."""
    cards = []
    for j in jobs:
        cards.append(
            f"""
            <div class="pq-job-card">
                <div class="pq-job-head">
                    <div class="pq-info-title">{html.escape(str(j['title']))}</div>
                    <span class="pq-pill pq-pill-green">{html.escape(str(j['status']))}</span>
                </div>
                <div class="pq-job-meta">{html.escape(str(j['company']))} &middot; {html.escape(str(j['ctc']))}</div>
                <div class="pq-job-meta">Due {html.escape(str(j['deadline']))} &middot; <strong>{j['applicants']}</strong> applied</div>
            </div>
            """
        )
    st.html(f'<div class="pq-job-grid">{"".join(cards)}</div>')


def render_status_pill(text: str, tone: str = "blue") -> str:
    """Return an HTML status pill string."""
    return f'<span class="pq-pill pq-pill-{tone}">{html.escape(text)}</span>'


def render_info_row(title: str, subtitle: str, right_badge: str = "", tone: str = "blue", schedule_style: bool = False) -> None:
    """Render a compact info or schedule list item inside a dashboard card."""
    badge_html = render_status_pill(right_badge, tone) if right_badge else ""
    cls = "pq-schedule-row" if schedule_style else "pq-info-row"
    st.html(
        f"""
        <div class="{cls}">
            <div>
                <div class="pq-info-title">{html.escape(title)}</div>
                <div class="pq-info-sub">{html.escape(subtitle)}</div>
            </div>
            <div>{badge_html}</div>
        </div>
        """
    )


def render_empty_state(title: str, body: str, icon: str = ":material/inbox:") -> None:
    """Render a clean bordered empty-state card."""
    with st.container(border=True):
        st.markdown(f"#### {icon} {title}")
        st.caption(body)
