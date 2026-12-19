"""PlacementQ shared SaaS design system — Hirecentive-inspired components with light & dark theme support."""
from __future__ import annotations

import html
from typing import Any

import streamlit as st

PLACEMENTQ_LOGO_SVG = """
<svg width="28" height="28" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <rect width="32" height="32" rx="8" fill="#2563EB"/>
  <path d="M16 7L24 11.5V20.5L16 25L8 20.5V11.5L16 7Z" stroke="white" stroke-width="2" stroke-linejoin="round"/>
  <path d="M16 15.5L24 11.5M16 15.5V25M16 15.5L8 11.5" stroke="white" stroke-width="1.8" stroke-linejoin="round"/>
  <circle cx="22.5" cy="22.5" r="3" fill="#10B981" stroke="#2563EB" stroke-width="1.5"/>
</svg>
""".strip()

KPI_ICONS = {
    "users": "&#128101;",
    "target": "&#9678;",
    "trending": "&#8599;",
    "briefcase": "&#128188;",
    "check": "&#10003;",
    "award": "&#9733;",
}


def _is_dark_theme() -> bool:
    try:
        return getattr(st.context.theme, "type", "light") == "dark"
    except Exception:
        return False


def inject_design_tokens() -> None:
    """Inject cohesive PlacementQ SaaS component styles for light and dark themes."""
    dark = _is_dark_theme()
    card_shadow = "0 1px 3px rgba(0,0,0,0.35)" if dark else "0 1px 3px rgba(15,23,42,0.06), 0 1px 2px rgba(15,23,42,0.04)"
    text_primary = "#F8FAFC" if dark else "#0F172A"
    text_muted = "#94A3B8" if dark else "#64748B"
    surface_border = "#1E293B" if dark else "#E2E8F0"
    surface_bg = "#111827" if dark else "#FFFFFF"

    tones = {
        "blue": ("rgba(37,99,235,0.16)" if dark else "linear-gradient(135deg, #EFF6FF 0%, #F8FAFC 100%)", "#2563EB", "rgba(37,99,235,0.35)" if dark else "#DBEAFE"),
        "green": ("rgba(16,185,129,0.16)" if dark else "linear-gradient(135deg, #ECFDF5 0%, #F8FAFC 100%)", "#10B981", "rgba(16,185,129,0.35)" if dark else "#D1FAE5"),
        "orange": ("rgba(245,158,11,0.16)" if dark else "linear-gradient(135deg, #FFF7ED 0%, #F8FAFC 100%)", "#F97316", "rgba(245,158,11,0.35)" if dark else "#FFEDD5"),
        "purple": ("rgba(124,58,237,0.16)" if dark else "linear-gradient(135deg, #F5F3FF 0%, #F8FAFC 100%)", "#7C3AED", "rgba(124,58,237,0.35)" if dark else "#EDE9FE"),
        "red": ("rgba(239,68,68,0.16)" if dark else "linear-gradient(135deg, #FEF2F2 0%, #F8FAFC 100%)", "#EF4444", "rgba(239,68,68,0.35)" if dark else "#FEE2E2"),
    }

    tone_css = "\n".join(
        f"""
        .pq-kpi-{name} {{
            background: {bg};
            border: 1px solid {bdr};
        }}
        .pq-kpi-{name} .pq-kpi-icon {{
            background: {accent};
            color: #FFFFFF;
        }}
        """
        for name, (bg, accent, bdr) in tones.items()
    )

    st.html(
        f"""
        <style>
        .pq-brand-row {{
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 4px 0 8px 0;
        }}
        .pq-brand-name {{
            font-size: 1.15rem;
            font-weight: 700;
            color: {text_primary};
            letter-spacing: -0.02em;
            line-height: 1.1;
        }}
        .pq-brand-sub {{
            font-size: 0.72rem;
            color: {text_muted};
            font-weight: 500;
        }}
        .pq-breadcrumb {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 0.82rem;
            color: {text_muted};
            margin-bottom: 2px;
        }}
        .pq-breadcrumb strong {{
            color: {text_primary};
            font-weight: 600;
        }}
        .pq-kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(205px, 1fr));
            gap: 14px;
            margin: 8px 0 14px 0;
        }}
        .pq-kpi-card {{
            border-radius: 14px;
            padding: 16px 18px;
            box-shadow: {card_shadow};
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
        }}
        .pq-kpi-label {{
            font-size: 0.73rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: {text_muted};
            margin-bottom: 6px;
        }}
        .pq-kpi-val-row {{
            display: flex;
            align-items: baseline;
            gap: 8px;
            flex-wrap: wrap;
        }}
        .pq-kpi-value {{
            font-size: 1.65rem;
            font-weight: 700;
            color: {text_primary};
            line-height: 1.15;
        }}
        .pq-kpi-sub {{
            font-size: 0.78rem;
            color: {text_muted};
            margin-top: 4px;
        }}
        .pq-kpi-icon {{
            width: 42px;
            height: 42px;
            border-radius: 999px;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            font-size: 1.05rem;
            font-weight: 700;
            color: #FFFFFF;
        }}
        .pq-logo-mark {{
            width: 30px;
            height: 30px;
            border-radius: 8px;
            background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%);
            color: #FFFFFF;
            font-weight: 800;
            font-size: 0.85rem;
            display: flex;
            align-items: center;
            justify-content: center;
            letter-spacing: -0.03em;
            flex-shrink: 0;
        }}
        .pq-pill {{
            display: inline-flex;
            align-items: center;
            padding: 2px 8px;
            border-radius: 999px;
            font-size: 0.73rem;
            font-weight: 600;
            line-height: 1.4;
        }}
        .pq-pill-blue {{ background: rgba(37,99,235,0.14); color: #2563EB; }}
        .pq-pill-green {{ background: rgba(16,185,129,0.15); color: #059669; }}
        .pq-pill-orange {{ background: rgba(245,158,11,0.16); color: #D97706; }}
        .pq-pill-purple {{ background: rgba(124,58,237,0.15); color: #7C3AED; }}
        .pq-pill-red {{ background: rgba(239,68,68,0.15); color: #DC2626; }}
        .pq-pill-gray {{ background: rgba(100,116,139,0.15); color: {text_muted}; }}
        .pq-info-row {{
            background: {surface_bg};
            border: 1px solid {surface_border};
            border-radius: 10px;
            padding: 10px 14px;
            margin-bottom: 8px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
        }}
        .pq-info-title {{
            font-weight: 600;
            font-size: 0.9rem;
            color: {text_primary};
        }}
        .pq-info-sub {{
            font-size: 0.78rem;
            color: {text_muted};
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
                <div class="pq-brand-sub">Placement Intelligence SaaS</div>
            </div>
        </div>
        """
    )


def render_page_header(title: str, subtitle: str, role: str) -> None:
    """Render consistent Hirecentive-style breadcrumb + page header."""
    safe_role = html.escape(role or "Placement Team")
    safe_title = html.escape(title)
    st.html(
        f"""
        <div class="pq-breadcrumb">
            <span>Home</span> <span>&rsaquo;</span> <span>{safe_role}</span> <span>&rsaquo;</span> <strong>{safe_title}</strong>
        </div>
        """
    )
    st.title(title)
    st.caption(subtitle)


def render_kpi_row(cards: list[dict[str, Any]]) -> None:
    """Render soft pastel KPI cards in a responsive grid.

    Each card dict supports: label, value, tone (blue|green|orange|purple|red),
    icon (users|target|trending|briefcase|check|award), delta (optional), subtitle (optional).
    """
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


def render_status_pill(text: str, tone: str = "blue") -> str:
    """Return an HTML status pill string."""
    return f'<span class="pq-pill pq-pill-{tone}">{html.escape(text)}</span>'


def render_info_row(title: str, subtitle: str, right_badge: str = "", tone: str = "blue") -> None:
    """Render a compact info list item inside a dashboard card."""
    badge_html = render_status_pill(right_badge, tone) if right_badge else ""
    st.html(
        f"""
        <div class="pq-info-row">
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
