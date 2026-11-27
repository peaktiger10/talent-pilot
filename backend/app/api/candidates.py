import mimetypes
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import get_settings
from app.core.security import get_current_hr_operator, mask_email, mask_phone
from app.db.models import AuditLog, Candidate, InterviewRecord, Job, Resume, ResumeBatch
from app.db.session import get_db
from app.schemas.domain import (
    BatchStatusChangeRequest,
    CandidateManualCreateRequest,
    CandidateProfileUpdateRequest,
    CandidateResponse,
    CandidateStatusChangeRequest,
    ResumeResponse,
)
from app.services.parser import SUPPORTED_RESUME_EXTENSIONS
from app.services.state_machine import transition_candidate_status
from app.services.storage import storage_service
from app.workers.tasks import enqueue_task

router = APIRouter(tags=["Candidates & Resumes"])


def _to_candidate_response(cand: Candidate, latest_resume: Optional[Resume] = None) -> CandidateResponse:
    return CandidateResponse(
        id=cand.id,
        job_id=cand.job_id,
        name=cand.name,
        phone=cand.phone,
        email=cand.email,
        masked_phone=mask_phone(cand.phone),
        masked_email=mask_email(cand.email),
        status=cand.status,
        pre_reject_status=cand.pre_reject_status,
        reject_reason=cand.reject_reason,
        is_duplicate=cand.is_duplicate,
        duplicate_of_id=cand.duplicate_of_id,
        created_at=cand.created_at,
        updated_at=cand.updated_at,
        latest_resume=ResumeResponse.model_validate(latest_resume) if latest_resume else None,
    )


@router.get("/jobs/{job_id}/candidates", response_model=list[CandidateResponse])
async def list_job_candidates(
    job_id: str,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Candidate).where(Candidate.job_id == job_id)
    if status:
        stmt = stmt.where(Candidate.status == status)
    candidates = (await db.execute(stmt)).scalars().all()

    results: list[CandidateResponse] = []
    for cand in candidates:
        res_stmt = (
            select(Resume)
            .where(Resume.candidate_id == cand.id)
            .order_by(Resume.created_at.desc())
        )
        latest_resume = (await db.execute(res_stmt)).scalars().first()
        results.append(_to_candidate_response(cand, latest_resume))

    # 默认按 AI 匹配度从高到低排序
    results.sort(
        key=lambda c: (c.latest_resume.ai_match_score if c.latest_resume and c.latest_resume.ai_match_score is not None else -1),
        reverse=True,
    )
    return results


@router.post("/jobs/{job_id}/resumes/batch")
async def batch_upload_resumes(
    job_id: str,
    files: list[UploadFile] = File(...),
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    if len(files) > settings.MAX_BATCH_RESUMES:
        raise HTTPException(
            status_code=400,
            detail=f"单次批量上传最多支持 {settings.MAX_BATCH_RESUMES} 份简历",
        )

    batch = ResumeBatch(job_id=job_id, total_count=len(files), status="processing")
    db.add(batch)
    await db.flush()

    created_tasks = []
    max_bytes = settings.MAX_RESUME_SIZE_MB * 1024 * 1024

    for upload in files:
        file_name = upload.filename or "resume.pdf"
        ext = Path(file_name).suffix.lower()
        data = await upload.read()

        cand = Candidate(
            job_id=job_id,
            name=file_name.rsplit(".", 1)[0][:30] or "待解析候选人",
            status="pending_screen",
        )
        db.add(cand)
        await db.flush()

        file_key = f"resumes/{job_id}/{cand.id}/{uuid.uuid4()}_{file_name}"
        if ext not in SUPPORTED_RESUME_EXTENSIONS:
            resume = Resume(
                candidate_id=cand.id,
                batch_id=batch.id,
                file_name=file_name,
                file_key=file_key,
                file_type=ext.lstrip(".") or "unknown",
                file_size=len(data),
                parse_status="failed",
                parse_error=f"不支持的文件格式: {ext}",
                scorecard_version=job.scorecard_version,
            )
            db.add(resume)
            await db.flush()
            created_tasks.append({"resume_id": resume.id, "candidate_id": cand.id, "file_name": file_name, "parse_status": "failed"})
            continue

        if len(data) > max_bytes:
            resume = Resume(
                candidate_id=cand.id,
                batch_id=batch.id,
                file_name=file_name,
                file_key=file_key,
                file_type=ext.lstrip("."),
                file_size=len(data),
                parse_status="failed",
                parse_error=f"文件超过单文件上限 {settings.MAX_RESUME_SIZE_MB}MB",
                scorecard_version=job.scorecard_version,
            )
            db.add(resume)
            await db.flush()
            created_tasks.append({"resume_id": resume.id, "candidate_id": cand.id, "file_name": file_name, "parse_status": "failed"})
            continue

        storage_service.save_bytes(file_key, data)
        resume = Resume(
            candidate_id=cand.id,
            batch_id=batch.id,
            file_name=file_name,
            file_key=file_key,
            file_type=ext.lstrip("."),
            file_size=len(data),
            parse_status="queued",
            scorecard_version=job.scorecard_version,
        )
        db.add(resume)
        await db.flush()
        created_tasks.append({"resume_id": resume.id, "candidate_id": cand.id, "file_name": file_name, "parse_status": "queued"})

    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="resume_batch",
            target_id=batch.id,
            action="batch_upload",
            diff_json={"count": len(files), "job_id": job_id},
        )
    )
    await db.commit()

    for task in created_tasks:
        if task["parse_status"] == "queued":
            await enqueue_task("process_resume_task", task["resume_id"])

    return {"batch_id": batch.id, "total_count": len(files), "items": created_tasks}


@router.get("/batches/{batch_id}/status")
async def get_batch_status(batch_id: str, db: AsyncSession = Depends(get_db)):
    batch = await db.get(ResumeBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="上传批次不存在")
    resumes = (
        await db.execute(select(Resume).where(Resume.batch_id == batch_id))
    ).scalars().all()
    items = [
        {
            "resume_id": r.id,
            "candidate_id": r.candidate_id,
            "file_name": r.file_name,
            "parse_status": r.parse_status,
            "parse_error": r.parse_error,
            "ai_match_score": r.ai_match_score,
        }
        for r in resumes
    ]
    return {
        "batch_id": batch.id,
        "status": batch.status,
        "total_count": batch.total_count,
        "success_count": sum(1 for r in resumes if r.parse_status == "success"),
        "failed_count": sum(1 for r in resumes if r.parse_status == "failed"),
        "items": items,
    }


@router.post("/jobs/{job_id}/candidates/manual", response_model=CandidateResponse)
async def create_manual_candidate(
    job_id: str,
    payload: CandidateManualCreateRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    cand = Candidate(
        job_id=job_id,
        name=payload.name,
        phone=payload.phone,
        email=payload.email,
        status="pending_screen",
    )
    db.add(cand)
    await db.flush()

    profile = payload.model_dump()
    resume = Resume(
        candidate_id=cand.id,
        file_name="手动录入信息",
        file_key="",
        file_type="manual",
        file_size=0,
        parse_status="success",
        parsed_profile_json=profile,
        ai_match_score=75,
        ai_recommend_level="建议沟通",
        ai_match_detail_json={
            "highlights": ["由 HR 手动录入基础信息，跳过 OCR 解析"],
            "risks": ["待面试中核实详细项目经历"],
            "evidence": [payload.summary or "HR 手动录入"],
        },
        scorecard_version=job.scorecard_version,
    )
    db.add(resume)
    await db.commit()
    await db.refresh(cand)
    await db.refresh(resume)
    return _to_candidate_response(cand, resume)


@router.get("/candidates/{candidate_id}", response_model=CandidateResponse)
async def get_candidate(candidate_id: str, db: AsyncSession = Depends(get_db)):
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")
    res_stmt = (
        select(Resume)
        .where(Resume.candidate_id == cand.id)
        .order_by(Resume.created_at.desc())
    )
    latest_resume = (await db.execute(res_stmt)).scalars().first()
    return _to_candidate_response(cand, latest_resume)


@router.patch("/candidates/{candidate_id}/profile", response_model=CandidateResponse)
async def update_candidate_profile(
    candidate_id: str,
    payload: CandidateProfileUpdateRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")

    if payload.name is not None:
        cand.name = payload.name
    if payload.phone is not None:
        cand.phone = payload.phone
    if payload.email is not None:
        cand.email = payload.email

    res_stmt = (
        select(Resume)
        .where(Resume.candidate_id == cand.id)
        .order_by(Resume.created_at.desc())
    )
    latest_resume = (await db.execute(res_stmt)).scalars().first()
    if latest_resume and payload.parsed_profile_json is not None:
        latest_resume.parsed_profile_json = payload.parsed_profile_json

    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="candidate",
            target_id=cand.id,
            action="manual_profile_correction",
            diff_json={"name": cand.name},
        )
    )
    await db.commit()
    await db.refresh(cand)
    return _to_candidate_response(cand, latest_resume)


@router.patch("/candidates/{candidate_id}/status", response_model=CandidateResponse)
async def change_candidate_status(
    candidate_id: str,
    payload: CandidateStatusChangeRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")

    await transition_candidate_status(
        db=db,
        candidate=cand,
        target_status=payload.target_status,
        operator_id=operator_id,
        reject_reason=payload.reject_reason,
    )
    await db.commit()
    await db.refresh(cand)
    return await get_candidate(candidate_id, db)


@router.post("/candidates/batch-status")
async def batch_change_candidate_status(
    payload: BatchStatusChangeRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    updated = []
    for cid in payload.candidate_ids:
        cand = await db.get(Candidate, cid)
        if not cand:
            continue
        await transition_candidate_status(
            db=db,
            candidate=cand,
            target_status=payload.target_status,
            operator_id=operator_id,
            reject_reason=payload.reject_reason,
        )
        updated.append(cid)
    await db.commit()
    return {"updated_ids": updated, "target_status": payload.target_status}


@router.delete("/candidates/{candidate_id}")
async def delete_candidate(
    candidate_id: str,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    """隐私合规：彻底删除候选人及其关联简历、录音、报告，并保留匿名化审计记录。"""
    cand = await db.get(Candidate, candidate_id)
    if not cand:
        raise HTTPException(status_code=404, detail="候选人不存在")

    resumes = (await db.execute(select(Resume).where(Resume.candidate_id == candidate_id))).scalars().all()
    records = (await db.execute(select(InterviewRecord).where(InterviewRecord.candidate_id == candidate_id))).scalars().all()

    file_keys = [r.file_key for r in resumes if r.file_key] + [
        rec.audio_file_key for rec in records if rec.audio_file_key
    ]

    await db.delete(cand)
    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="candidate",
            target_id=candidate_id,
            action="purge_candidate_data",
            diff_json={"purged_files_count": len(file_keys)},
        )
    )
    await db.commit()

    for key in file_keys:
        storage_service.delete_object(key)

    return {"deleted": True, "candidate_id": candidate_id}


@router.get("/resumes/{resume_id}/file")
async def get_resume_file(
    resume_id: str,
    download: bool = False,
    db: AsyncSession = Depends(get_db),
):
    """获取或预览上传的候选人简历原件。"""
    resume = await db.get(Resume, resume_id)
    if not resume or not resume.file_key:
        raise HTTPException(status_code=404, detail="简历原件不存在")
    try:
        data = storage_service.read_bytes(resume.file_key)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="简历原件文件已丢失")

    ext = Path(resume.file_name).suffix.lower()
    mime_map = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".txt": "text/plain; charset=utf-8",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword",
    }
    media_type = mime_map.get(ext) or mimetypes.guess_type(resume.file_name)[0] or "application/octet-stream"
    disposition = "attachment" if download else "inline"
    encoded = quote(resume.file_name)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f"{disposition}; filename*=UTF-8''{encoded}"},
    )
