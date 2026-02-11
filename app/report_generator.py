import os
from datetime import datetime
from typing import List, Dict, Any

from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.units import inch

BASE_REPORT_DIR = "generated_reports"
os.makedirs(BASE_REPORT_DIR, exist_ok=True)


def compute_risk_score(analysis: List[Dict[str, Any]]) -> int:
    score = 0
    for item in analysis:
        sev = item.get("severity", "").lower()
        if sev == "critical":
            score += 25
        elif sev == "high":
            score += 15
        elif sev == "medium":
            score += 8
        elif sev == "low":
            score += 3
    return min(score, 100)


def clean_text(text: str) -> str:
    return text.replace("**", "").replace("*", "")


def generate_report(repo: str, analysis: List[Dict[str, Any]], stats: Dict[str, Any]) -> Dict[str, Any]:
    risk_score = compute_risk_score(analysis)

    cleaned_issues = []
    for item in analysis:
        cleaned_issues.append({
            "title": clean_text(item.get("title", "")),
            "severity": item.get("severity", "low"),
            "description": clean_text(item.get("description", "")),
            "recommendation": clean_text(item.get("recommendation", "")),
        })

    report = {
        "repo": repo,
        "generated_at": datetime.utcnow().isoformat(),
        "risk_score": risk_score,
        "total_files_scanned": stats.get("total_files_scanned", 0),
        "issues": cleaned_issues
    }

    return report


def generate_pdf(report: Dict[str, Any]) -> str:
    filename = f"{BASE_REPORT_DIR}/{report['repo'].replace('/', '_')}.pdf"
    doc = SimpleDocTemplate(filename)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"Security Report: {report['repo']}", styles["Heading1"]))
    elements.append(Spacer(1, 0.3 * inch))
    elements.append(Paragraph(f"Risk Score: {report['risk_score']}/100", styles["Heading2"]))
    elements.append(Spacer(1, 0.3 * inch))
    elements.append(Paragraph(f"Total Files Scanned: {report['total_files_scanned']}", styles["Normal"]))
    elements.append(Spacer(1, 0.5 * inch))

    for issue in report["issues"]:
        elements.append(Paragraph(f"Title: {issue['title']}", styles["Heading3"]))
        elements.append(Paragraph(f"Severity: {issue['severity']}", styles["Normal"]))
        elements.append(Paragraph(f"Description: {issue['description']}", styles["Normal"]))
        elements.append(Paragraph(f"Recommendation: {issue['recommendation']}", styles["Normal"]))
        elements.append(Spacer(1, 0.4 * inch))

    doc.build(elements)
    return filename
