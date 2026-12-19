"""PDF executive report generator for PlacementQ using ReportLab."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape as escape_xml

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_placement_pdf_report(
    *,
    metrics: dict[str, Any],
    spec_rows: list[dict[str, Any]],
    company_rows: list[dict[str, Any]],
    skill_gaps: list[dict[str, Any]],
    insights: list[str],
    is_synthetic: bool = False,
    dataset_label: str | None = None,
    filter_summary: str = "All records",
) -> bytes:
    """Generate a structured PlacementQ Intelligence PDF report matching dashboard KPIs."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="PlacementQ Intelligence Report")
    styles = getSampleStyleSheet()
    story: list[Any] = []

    data_label = dataset_label or (
        "SYNTHETIC DEMO DATASET (NOT REAL INSTITUTIONAL RECORDS)"
        if is_synthetic
        else "INSTITUTIONAL WORKSPACE DATA"
    )
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    story.append(Paragraph("PlacementQ — Placement Intelligence Report", styles["Title"]))
    story.append(Paragraph(f"<b>Data Source:</b> {escape_xml(str(data_label))}", styles["Normal"]))
    story.append(
        Paragraph(
            f"<b>Reporting Scope:</b> {escape_xml(str(filter_summary))} "
            f"&nbsp;|&nbsp; <b>Generated:</b> {stamp}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    # KPI Summary Table
    story.append(Paragraph("Executive KPI Summary", styles["Heading2"]))
    kpi_data = [
        ["Metric", "Value", "Metric", "Value"],
        ["Total Students", str(metrics.get("total_students", 0)), "Offers Received", str(metrics.get("offers_received", 0))],
        ["Unique Students Placed", str(metrics.get("unique_students_placed", 0)), "Accepted Offers", str(metrics.get("accepted_offers", 0))],
        ["Placement Rate (Accepted)", f"{metrics.get('placement_rate_pct', 0.0)}%", "Pending Offers", str(metrics.get("pending_offers", 0))],
        ["Offer Reach Rate", f"{metrics.get('offer_reach_rate_pct', 0.0)}%", "Multi-Offer Students", str(metrics.get("multiple_offer_students", 0))],
        ["Active Jobs", str(metrics.get("active_jobs", 0)), "Average CTC (LPA)", str(metrics.get("avg_ctc_lpa") or "—")],
    ]
    kpi_table = Table(kpi_data, colWidths=[140, 95, 140, 95])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(kpi_table)
    story.append(Spacer(1, 14))

    # Specialization Performance
    if spec_rows:
        story.append(Paragraph("Specialization-wise Placement Analysis", styles["Heading2"]))
        s_data = [["Specialization", "Total", "Placed (Accepted)", "With Offers", "Placement %"]]
        for r in spec_rows[:10]:
            s_data.append(
                [
                    str(r["specialization"]),
                    str(r["total_students"]),
                    str(r["placed_students"]),
                    str(r["students_with_offers"]),
                    f"{r['placement_rate_pct']}%",
                ]
            )
        s_table = Table(s_data, colWidths=[150, 70, 100, 80, 70])
        s_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(s_table)
        story.append(Spacer(1, 14))

    # Top Companies
    if company_rows:
        story.append(Paragraph("Company Recruitment Performance (Top 10)", styles["Heading2"]))
        c_data = [["Company", "Roles", "Apps", "Offers", "Accepted", "Conv %", "Avg CTC"]]
        for r in company_rows[:10]:
            c_data.append(
                [
                    str(r["company"])[:26],
                    str(r["roles"]),
                    str(r["applications"]),
                    str(r["offers"]),
                    str(r["accepted"]),
                    f"{r['conversion_pct']}%",
                    f"{r['avg_ctc_lpa']}L" if r.get("avg_ctc_lpa") is not None else "—",
                ]
            )
        c_table = Table(c_data, colWidths=[140, 45, 50, 55, 60, 60, 60])
        c_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(c_table)
        story.append(Spacer(1, 14))

    # Skill Gaps & Insights
    if skill_gaps:
        story.append(Paragraph("Top Cohort Skill Gaps (Active JDs)", styles["Heading2"]))
        g_data = [["Skill", "Jobs Requiring", "Students Covering", "Coverage %", "Gap %"]]
        for g in skill_gaps[:8]:
            g_data.append(
                [
                    str(g["skill"]),
                    str(g["active_jobs_requiring"]),
                    str(g["students_with_skill"]),
                    f"{g['cohort_coverage_pct']}%",
                    f"{g['gap_pct']}%",
                ]
            )
        g_table = Table(g_data, colWidths=[150, 90, 95, 70, 65])
        g_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(g_table)
        story.append(Spacer(1, 12))

    if insights:
        story.append(Paragraph("Explainable Recruitment Insights", styles["Heading2"]))
        for item in insights:
            story.append(Paragraph(escape_xml(f"• {item}"), styles["Normal"]))

    doc.build(story)
    return buf.getvalue()
