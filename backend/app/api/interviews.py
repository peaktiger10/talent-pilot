import uuid
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.security import get_current_hr_operator
from app.db.models import (
    AuditLog,
    Candidate,
    EvaluationReport,
    InterviewGuide,
    InterviewRecord,
    Job,
    Resume,
)
from app.db.session import get_db
from app.schemas.domain import (
    EvaluationReportResponse,
    EvaluationReportUpdateRequest,
    InterviewGuideResponse,
    InterviewGuideUpdateRequest,
    InterviewRecordResponse,
    InterviewRecordUpdateRequest,
)
from app.services.ai_gateway import ai_gateway
from app.services.exporter import (
    render_report_docx,
    render_report_markdown,
    render_report_pdf,
)
from app.services.storage import storage_service
from app.workers.tasks import enqueue_task

router = APIRouter(tags=["Interviews & Evaluation Reports"])

SUPPORTED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".webm"}


@router.get("/candidates/{candidate_id}/interview-guide", response_model=InterviewGuideResponse)
async def get_interview_guide(candidate_id: str, db: AsyncSession = Depends(get_db)):
    guide = (
        await db.execute(select(InterviewGuide).where(InterviewGuide.candidate_id == candidate_id))
    ).scalars().first()
    if not guide:
        raise HTTPException(status_code=404, detail="尚未生成面试提纲")
    return guide


@router.post("/candidates/{candidate_id}/interview-guide/generate", response_model=InterviewGuideResponse)
async def generate_interview_guide(
    candidate_id: str,
    db: AsyncSession = Depends(get_db),
):
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")
    job = await db.get(Job, cand.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="关联岗位不存在")

    latest_resume = (
        await db.execute(
            select(Resume).where(Resume.candidate_id == candidate_id).order_by(Resume.created_at.desc())
        )
    ).scalars().first()

    questions = await ai_gateway.generate_interview_guide(
        job_title=job.title,
        scorecard=job.scorecard_json or [],
        profile=latest_resume.parsed_profile_json if latest_resume else {},
        match_detail=latest_resume.ai_match_detail_json if latest_resume else {},
    )

    guide = (
        await db.execute(select(InterviewGuide).where(InterviewGuide.candidate_id == candidate_id))
    ).scalars().first()
    if guide:
        guide.questions_json = questions
        guide.is_edited = False
    else:
        guide = InterviewGuide(candidate_id=candidate_id, questions_json=questions, is_edited=False)
        db.add(guide)

    await db.commit()
    await db.refresh(guide)
    return guide


@router.put("/candidates/{candidate_id}/interview-guide", response_model=InterviewGuideResponse)
async def update_interview_guide(
    candidate_id: str,
    payload: InterviewGuideUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    guide = (
        await db.execute(select(InterviewGuide).where(InterviewGuide.candidate_id == candidate_id))
    ).scalars().first()
    if not guide:
        guide = InterviewGuide(
            candidate_id=candidate_id,
            questions_json=[q.model_dump() for q in payload.questions_json],
            is_edited=True,
        )
        db.add(guide)
    else:
        guide.questions_json = [q.model_dump() for q in payload.questions_json]
        guide.is_edited = True
    await db.commit()
    await db.refresh(guide)
    return guide


@router.get("/candidates/{candidate_id}/interview-records", response_model=list[InterviewRecordResponse])
async def list_interview_records(candidate_id: str, db: AsyncSession = Depends(get_db)):
    records = (
        await db.execute(
            select(InterviewRecord)
            .where(InterviewRecord.candidate_id == candidate_id)
            .order_by(InterviewRecord.created_at.desc())
        )
    ).scalars().all()
    return records


@router.post("/candidates/{candidate_id}/interview-records", response_model=InterviewRecordResponse)
async def create_interview_record(
    candidate_id: str,
    manual_notes: str = Form(default=""),
    audio_file: UploadFile | None = File(default=None),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")

    audio_file_key = None
    audio_file_name = None
    asr_status = "none"

    if audio_file and audio_file.filename:
        ext = Path(audio_file.filename).suffix.lower()
        if ext not in SUPPORTED_AUDIO_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"不支持的音频格式: {ext}")
        data = await audio_file.read()
        if len(data) > settings.MAX_AUDIO_SIZE_MB * 1024 * 1024:
            raise HTTPException(status_code=400, detail=f"音频文件不能超过 {settings.MAX_AUDIO_SIZE_MB}MB")
        audio_file_name = audio_file.filename
        audio_file_key = f"audio/{candidate_id}/{uuid.uuid4()}_{audio_file_name}"
        storage_service.save_bytes(audio_file_key, data)
        asr_status = "processing"

    record = InterviewRecord(
        candidate_id=candidate_id,
        audio_file_key=audio_file_key,
        audio_file_name=audio_file_name,
        asr_status=asr_status,
        manual_notes=manual_notes,
        transcript_json=[],
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    if audio_file_key:
        await enqueue_task("process_asr_task", record.id)

    return record


@router.put("/interview-records/{record_id}", response_model=InterviewRecordResponse)
async def update_interview_record(
    record_id: str,
    payload: InterviewRecordUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    record = await db.get(InterviewRecord, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="面试记录不存在")
    if payload.transcript_json is not None:
        record.transcript_json = [seg.model_dump() for seg in payload.transcript_json]
    if payload.manual_notes is not None:
        record.manual_notes = payload.manual_notes
    await db.commit()
    await db.refresh(record)
    return record


@router.get("/candidates/{candidate_id}/evaluation-report", response_model=EvaluationReportResponse)
async def get_evaluation_report(candidate_id: str, db: AsyncSession = Depends(get_db)):
    report = (
        await db.execute(select(EvaluationReport).where(EvaluationReport.candidate_id == candidate_id))
    ).scalars().first()
    if not report:
        raise HTTPException(status_code=404, detail="尚未生成面试评估报告")
    return report


@router.post("/candidates/{candidate_id}/evaluation-reports", response_model=EvaluationReportResponse)
async def generate_evaluation_report(
    candidate_id: str,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")
    job = await db.get(Job, cand.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    latest_resume = (
        await db.execute(
            select(Resume).where(Resume.candidate_id == candidate_id).order_by(Resume.created_at.desc())
        )
    ).scalars().first()
    records = (
        await db.execute(
            select(InterviewRecord)
            .where(InterviewRecord.candidate_id == candidate_id)
            .order_by(InterviewRecord.created_at.desc())
        )
    ).scalars().all()

    merged_transcript = []
    merged_notes = []
    for rec in records:
        if rec.transcript_json:
            merged_transcript.extend(rec.transcript_json)
        if rec.manual_notes:
            merged_notes.append(rec.manual_notes)

    ai_draft = await ai_gateway.generate_evaluation_report(
        candidate_name=cand.name,
        job_title=job.title,
        scorecard=job.scorecard_json or [],
        resume_profile=latest_resume.parsed_profile_json if latest_resume else {},
        transcript=merged_transcript,
        manual_notes="\n".join(merged_notes),
    )

    report = (
        await db.execute(select(EvaluationReport).where(EvaluationReport.candidate_id == candidate_id))
    ).scalars().first()
    if report:
        report.scorecard_version = job.scorecard_version
        report.ai_draft_json = ai_draft
        report.final_content_json = ai_draft
        report.is_human_reviewed = False
    else:
        report = EvaluationReport(
            candidate_id=candidate_id,
            scorecard_version=job.scorecard_version,
            ai_draft_json=ai_draft,
            final_content_json=ai_draft,
            is_human_reviewed=False,
        )
        db.add(report)

    # 若当前为待面试状态，生成报告完成后更新为已生成评估报告
    if cand.status in {"pending_screen", "to_interview"}:
        cand.status = "evaluated"

    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="evaluation_report",
            target_id=candidate_id,
            action="generate_report",
            diff_json={"overall_score": ai_draft.get("overall_score")},
        )
    )
    await db.commit()
    await db.refresh(report)
    return report


@router.put("/candidates/{candidate_id}/evaluation-report", response_model=EvaluationReportResponse)
async def update_evaluation_report(
    candidate_id: str,
    payload: EvaluationReportUpdateRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    report = (
        await db.execute(select(EvaluationReport).where(EvaluationReport.candidate_id == candidate_id))
    ).scalars().first()
    if not report:
        raise HTTPException(status_code=404, detail="评估报告不存在")

    report.final_content_json = payload.final_content_json
    report.hr_final_comment = payload.hr_final_comment
    report.is_human_reviewed = True

    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="evaluation_report",
            target_id=report.id,
            action="human_review_report",
            diff_json={"is_human_reviewed": True},
        )
    )
    await db.commit()
    await db.refresh(report)
    return report


@router.get("/candidates/{candidate_id}/evaluation-report/export")
async def export_evaluation_report(
    candidate_id: str,
    format: str = "pdf",
    db: AsyncSession = Depends(get_db),
):
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")
    job = await db.get(Job, cand.job_id)
    report = (
        await db.execute(select(EvaluationReport).where(EvaluationReport.candidate_id == candidate_id))
    ).scalars().first()
    if not report:
        raise HTTPException(status_code=404, detail="尚未生成评估报告")

    job_title = job.title if job else "未知岗位"
    content = report.final_content_json or report.ai_draft_json

    fmt = format.lower()
    if fmt == "md" or fmt == "markdown":
        md_text = render_report_markdown(
            cand.name, job_title, content, report.hr_final_comment, report.is_human_reviewed
        )
        return {"format": "markdown", "content": md_text}

    encoded_name = quote(f"面试评估报告-{cand.name}")
    if fmt == "docx":
        docx_bytes = render_report_docx(
            cand.name, job_title, content, report.hr_final_comment, report.is_human_reviewed
        )
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}.docx"},
        )

    if fmt == "pdf":
        pdf_bytes = render_report_pdf(
            cand.name, job_title, content, report.hr_final_comment, report.is_human_reviewed
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}.pdf"},
        )

    raise HTTPException(status_code=400, detail="不支持的导出格式，仅支持 pdf / docx / md")
