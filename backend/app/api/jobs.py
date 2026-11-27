from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_hr_operator
from app.db.models import AuditLog, Candidate, InterviewRecord, Job, Resume
from app.db.session import get_db
from app.schemas.domain import JobCreateRequest, JobResponse, JobUpdateRequest
from app.services.ai_gateway import ai_gateway
from app.services.storage import storage_service
from app.workers.tasks import enqueue_task

router = APIRouter(prefix="/jobs", tags=["Jobs & Scorecards"])


def _to_job_response(job: Job, candidate_count: int = 0) -> JobResponse:
    return JobResponse(
        id=job.id,
        title=job.title,
        department=job.department,
        experience_req=job.experience_req,
        education_req=job.education_req,
        salary_range=job.salary_range,
        location=job.location,
        summary_prompt=job.summary_prompt,
        bonus_info=job.bonus_info,
        jd_content=job.jd_content,
        scorecard_json=job.scorecard_json or [],
        scorecard_version=job.scorecard_version,
        status=job.status,
        created_at=job.created_at,
        updated_at=job.updated_at,
        candidate_count=candidate_count,
    )


@router.get("", response_model=list[JobResponse])
async def list_jobs(db: AsyncSession = Depends(get_db)):
    jobs = (await db.execute(select(Job).order_by(Job.created_at.desc()))).scalars().all()
    counts_rows = (
        await db.execute(select(Candidate.job_id, func.count(Candidate.id)).group_by(Candidate.job_id))
    ).all()
    counts = {row[0]: row[1] for row in counts_rows}
    return [_to_job_response(j, counts.get(j.id, 0)) for j in jobs]


@router.post("", response_model=JobResponse)
async def create_job(
    payload: JobCreateRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    jd_content = ""
    scorecard = []
    if payload.auto_generate:
        try:
            generated = await ai_gateway.generate_jd_and_scorecard(payload.model_dump())
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        jd_content = generated.get("jd_content", "")
        scorecard = generated.get("scorecard", [])

    job = Job(
        title=payload.title,
        department=payload.department,
        experience_req=payload.experience_req or "由 AI 结合主营业务建议",
        education_req=payload.education_req,
        salary_range=payload.salary_range,
        location=payload.location,
        summary_prompt=payload.summary_prompt,
        bonus_info=payload.bonus_info,
        jd_content=jd_content,
        scorecard_json=scorecard,
        scorecard_version=1,
        status="draft",
    )
    db.add(job)
    await db.flush()
    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="job",
            target_id=job.id,
            action="create_job",
            diff_json={"title": job.title},
        )
    )
    await db.commit()
    await db.refresh(job)
    return _to_job_response(job, 0)


@router.delete("/{job_id}")
async def delete_job(
    job_id: str,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    """删除招聘岗位及关联候选人、简历、面试记录与存储文件。"""
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    cand_ids = (
        await db.execute(select(Candidate.id).where(Candidate.job_id == job_id))
    ).scalars().all()

    file_keys: list[str] = []
    if cand_ids:
        resumes = (
            await db.execute(select(Resume).where(Resume.candidate_id.in_(cand_ids)))
        ).scalars().all()
        records = (
            await db.execute(select(InterviewRecord).where(InterviewRecord.candidate_id.in_(cand_ids)))
        ).scalars().all()
        file_keys = [r.file_key for r in resumes if r.file_key] + [
            rec.audio_file_key for rec in records if rec.audio_file_key
        ]

    await db.delete(job)
    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="job",
            target_id=job_id,
            action="delete_job",
            diff_json={"purged_candidates": len(cand_ids), "purged_files": len(file_keys)},
        )
    )
    await db.commit()

    for key in file_keys:
        storage_service.delete_object(key)

    return {"deleted": True, "job_id": job_id}


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")
    count = (
        await db.execute(select(func.count(Candidate.id)).where(Candidate.job_id == job_id))
    ).scalar_one()
    return _to_job_response(job, count)


@router.patch("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: str,
    payload: JobUpdateRequest,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    data = payload.model_dump(exclude_unset=True)
    reevaluate_pending = data.pop("reevaluate_pending", False)

    scorecard_changed = False
    if "scorecard_json" in data and data["scorecard_json"] is not None:
        total_weight = sum(int(d["weight"]) for d in data["scorecard_json"])
        if total_weight != 100:
            raise HTTPException(status_code=400, detail=f"评分卡各维度权重之和必须为 100%，当前为 {total_weight}%")
        scorecard_changed = True
        job.scorecard_version += 1

    for k, v in data.items():
        setattr(job, k, v)

    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="job",
            target_id=job.id,
            action="update_job",
            diff_json={"updated_fields": list(data.keys()), "scorecard_version": job.scorecard_version},
        )
    )
    await db.commit()
    await db.refresh(job)

    if scorecard_changed and reevaluate_pending:
        await enqueue_task("reevaluate_pending_candidates_task", job.id)

    count = (
        await db.execute(select(func.count(Candidate.id)).where(Candidate.job_id == job_id))
    ).scalar_one()
    return _to_job_response(job, count)


@router.post("/{job_id}/regenerate", response_model=JobResponse)
async def regenerate_job_ai(job_id: str, db: AsyncSession = Depends(get_db)):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    try:
        generated = await ai_gateway.generate_jd_and_scorecard(
            {
                "title": job.title,
                "department": job.department,
                "experience_req": job.experience_req,
                "education_req": job.education_req,
                "salary_range": job.salary_range,
                "location": job.location,
                "summary_prompt": job.summary_prompt,
                "bonus_info": job.bonus_info,
            }
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    job.jd_content = generated.get("jd_content", job.jd_content)
    job.scorecard_json = generated.get("scorecard", job.scorecard_json)
    job.scorecard_version += 1
    await db.commit()
    await db.refresh(job)
    return _to_job_response(job, 0)


@router.delete("/{job_id}")
async def delete_job(
    job_id: str,
    operator_id: str = Depends(get_current_hr_operator),
    db: AsyncSession = Depends(get_db),
):
    """删除招聘岗位及关联候选人、简历、面试记录与存储文件。"""
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="岗位不存在")

    cand_ids = (
        await db.execute(select(Candidate.id).where(Candidate.job_id == job_id))
    ).scalars().all()

    file_keys: list[str] = []
    if cand_ids:
        resumes = (
            await db.execute(select(Resume).where(Resume.candidate_id.in_(cand_ids)))
        ).scalars().all()
        records = (
            await db.execute(select(InterviewRecord).where(InterviewRecord.candidate_id.in_(cand_ids)))
        ).scalars().all()
        file_keys = [r.file_key for r in resumes if r.file_key] + [
            rec.audio_file_key for rec in records if rec.audio_file_key
        ]

    await db.delete(job)
    db.add(
        AuditLog(
            operator_id=operator_id,
            target_type="job",
            target_id=job_id,
            action="delete_job",
            diff_json={"purged_candidates": len(cand_ids), "purged_files": len(file_keys)},
        )
    )
    await db.commit()

    for key in file_keys:
        storage_service.delete_object(key)

    return {"deleted": True, "job_id": job_id}
