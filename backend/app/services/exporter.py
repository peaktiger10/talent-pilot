import io
import os
from typing import Any
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def render_report_markdown(
    candidate_name: str,
    job_title: str,
    content: dict[str, Any],
    hr_final_comment: str | None,
    is_human_reviewed: bool,
) -> str:
    lines = [
        f"# 面试评估报告：{candidate_name}",
        "",
        f"- **应聘岗位**：{job_title}",
        f"- **综合得分**：{content.get('overall_score', '-')} 分",
        f"- **AI 建议结论**：{content.get('recommendation', '-')}",
        f"- **复核状态**：{'已人工复核' if is_human_reviewed else 'AI 初稿（待 HR 复核）'}",
        "",
        "## 一、综合评价摘要",
        content.get("summary", ""),
        "",
        "## 二、分维度能力评估",
    ]
    for dim in content.get("dimension_evaluations", []):
        score_str = f"{dim.get('score')} / 5 分" if dim.get("score") is not None else "本次未考察/信息不足"
        lines.append(f"### {dim.get('dimension')}（权重 {dim.get('weight', '-')}%）— {score_str}")
        lines.append(f"{dim.get('comment', '')}")
        quotes = dim.get("evidence_quotes") or []
        if quotes:
            lines.append("**关键证据引用：**")
            for q in quotes:
                lines.append(f"> {q}")
        lines.append("")

    risks = content.get("risks_and_next_steps") or []
    if risks:
        lines.append("## 三、潜在风险与后续考察建议")
        for r in risks:
            lines.append(f"- {r}")
        lines.append("")

    if hr_final_comment:
        lines.append("## 四、HR 人工终审意见")
        lines.append(hr_final_comment)
        lines.append("")

    return "\n".join(lines)


def render_report_docx(
    candidate_name: str,
    job_title: str,
    content: dict[str, Any],
    hr_final_comment: str | None,
    is_human_reviewed: bool,
) -> bytes:
    doc = Document()
    doc.add_heading(f"面试评估报告：{candidate_name}", level=1)
    doc.add_paragraph(f"应聘岗位：{job_title}")
    doc.add_paragraph(f"综合得分：{content.get('overall_score', '-')} 分")
    doc.add_paragraph(f"建议结论：{content.get('recommendation', '-')}")
    doc.add_paragraph(f"复核状态：{'已人工复核' if is_human_reviewed else 'AI 初稿（待 HR 复核）'}")

    doc.add_heading("一、综合评价摘要", level=2)
    doc.add_paragraph(content.get("summary", ""))

    doc.add_heading("二、分维度能力评估", level=2)
    for dim in content.get("dimension_evaluations", []):
        score_str = f"{dim.get('score')} / 5 分" if dim.get("score") is not None else "本次未考察/信息不足"
        doc.add_heading(f"{dim.get('dimension')}（权重 {dim.get('weight', '-')}%）— {score_str}", level=3)
        doc.add_paragraph(dim.get("comment", ""))
        for q in dim.get("evidence_quotes") or []:
            doc.add_paragraph(f"证据引用：{q}", style="List Bullet")

    risks = content.get("risks_and_next_steps") or []
    if risks:
        doc.add_heading("三、潜在风险与后续考察建议", level=2)
        for r in risks:
            doc.add_paragraph(r, style="List Bullet")

    if hr_final_comment:
        doc.add_heading("四、HR 人工终审意见", level=2)
        doc.add_paragraph(hr_final_comment)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _register_cjk_font() -> str:
    # Prefer Windows/Linux TTF font if present, otherwise register ReportLab built-in STSong-Light
    candidate_paths = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    ]
    for path in candidate_paths:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont("HR_CJK", path))
                return "HR_CJK"
            except Exception:
                pass
    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        return "STSong-Light"
    except Exception:
        return "Helvetica"


def render_report_pdf(
    candidate_name: str,
    job_title: str,
    content: dict[str, Any],
    hr_final_comment: str | None,
    is_human_reviewed: bool,
) -> bytes:
    font_name = _register_cjk_font()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"面试评估报告-{candidate_name}")
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CJKTitle", parent=styles["Heading1"], fontName=font_name, fontSize=16, leading=22
    )
    h2_style = ParagraphStyle(
        "CJKH2", parent=styles["Heading2"], fontName=font_name, fontSize=13, leading=18
    )
    body_style = ParagraphStyle(
        "CJKBody", parent=styles["Normal"], fontName=font_name, fontSize=10.5, leading=16
    )

    def esc(val: Any) -> str:
        return str(val or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    story = [
        Paragraph(esc(f"面试评估报告：{candidate_name}"), title_style),
        Spacer(1, 8),
        Paragraph(esc(f"应聘岗位：{job_title} ｜ 综合得分：{content.get('overall_score', '-')} 分 ｜ 建议结论：{content.get('recommendation', '-')}"), body_style),
        Paragraph(esc(f"复核状态：{'已人工复核' if is_human_reviewed else 'AI 初稿（待 HR 复核）'}"), body_style),
        Spacer(1, 10),
        Paragraph("一、综合评价摘要", h2_style),
        Paragraph(esc(content.get("summary", "")), body_style),
        Spacer(1, 10),
        Paragraph("二、分维度能力评估", h2_style),
    ]

    for dim in content.get("dimension_evaluations", []):
        score_str = f"{dim.get('score')} / 5 分" if dim.get("score") is not None else "本次未考察/信息不足"
        story.append(Paragraph(esc(f"• {dim.get('dimension')}（权重 {dim.get('weight', '-')}%）：{score_str}"), body_style))
        story.append(Paragraph(esc(dim.get("comment", "")), body_style))
        for q in dim.get("evidence_quotes") or []:
            story.append(Paragraph(esc(f"  [证据] {q}"), body_style))
        story.append(Spacer(1, 6))

    risks = content.get("risks_and_next_steps") or []
    if risks:
        story.append(Paragraph("三、潜在风险与后续考察建议", h2_style))
        for r in risks:
            story.append(Paragraph(esc(f"• {r}"), body_style))
        story.append(Spacer(1, 8))

    if hr_final_comment:
        story.append(Paragraph("四、HR 人工终审意见", h2_style))
        story.append(Paragraph(esc(hr_final_comment), body_style))

    doc.build(story)
    return buf.getvalue()
