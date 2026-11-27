import asyncio
import logging
from sqlalchemy import select
from app.core.config import get_settings
from app.core.security import sanitize_log_text
from app.db.models import Candidate, InterviewRecord, Job, Resume, ResumeBatch
from app.db.session import AsyncSessionLocal
from app.services.ai_gateway import ai_gateway
from app.services.parser import ResumeParseError, extract_resume_text
from app.services.storage import storage_service

logger = logging.getLogger(__name__)


async def process_resume_task(resume_id: str) -> None:
    async with AsyncSessionLocal() as db:
        resume = await db.get(Resume, resume_id)
        if not resume:
            return
        candidate = await db.get(Candidate, resume.candidate_id)
        if not candidate:
            return
        job = await db.get(Job, candidate.job_id)
        if not job:
            return

        resume.parse_status = "processing"
        await db.commit()

        try:
            file_bytes = storage_service.read_bytes(resume.file_key)
            raw_text = extract_resume_text(resume.file_name, file_bytes)
            resume.raw_text = raw_text

            result = await ai_gateway.parse_and_match_resume(
                raw_text=raw_text,
                file_name=resume.file_name,
                job_title=job.title,
                scorecard=job.scorecard_json or [],
            )
            profile = result.get("profile", {})
            if profile.get("name"):
                candidate.name = profile["name"]
            if profile.get("phone"):
                candidate.phone = profile["phone"]
            if profile.get("email"):
                candidate.email = profile["email"]

            # 查重检测：同岗位下姓名 + 手机或邮箱匹配
            if candidate.phone or candidate.email:
                stmt = select(Candidate).where(
                    Candidate.job_id == candidate.job_id,
                    Candidate.id != candidate.id,
                    Candidate.name == candidate.name,
                )
                others = (await db.execute(stmt)).scalars().all()
                for other in others:
                    if (candidate.phone and other.phone == candidate.phone) or (
                        candidate.email and other.email == candidate.email
                    ):
                        candidate.is_duplicate = True
                        candidate.duplicate_of_id = other.id
                        break

            resume.parsed_profile_json = profile
            resume.ai_match_score = result.get("match_score")
            resume.ai_recommend_level = result.get("recommend_level")
            resume.ai_match_detail_json = {
                "dimension_matches": result.get("dimension_matches", []),
                "highlights": result.get("highlights", []),
                "risks": result.get("risks", []),
                "evidence": result.get("evidence", []),
            }
            resume.scorecard_version = job.scorecard_version
            resume.parse_status = "success"
            resume.parse_error = None
        except ResumeParseError as exc:
            resume.parse_status = "failed"
            resume.parse_error = str(exc)
            logger.warning("Resume parse failed (%s): %s", resume_id, sanitize_log_text(str(exc)))
        except Exception as exc:
            resume.parse_status = "failed"
            resume.parse_error = f"解析异常: {exc}"
            logger.exception("Unexpected resume error (%s): %s", resume_id, sanitize_log_text(str(exc)))

        await db.commit()

        if resume.batch_id:
            await _update_batch_status(db, resume.batch_id)


async def _update_batch_status(db, batch_id: str) -> None:
    batch = await db.get(ResumeBatch, batch_id)
    if not batch:
        return
    resumes = (
        await db.execute(select(Resume).where(Resume.batch_id == batch_id))
    ).scalars().all()
    if resumes and all(r.parse_status in {"success", "failed"} for r in resumes):
        batch.status = "completed"
        await db.commit()


async def process_asr_task(record_id: str) -> None:
    async with AsyncSessionLocal() as db:
        record = await db.get(InterviewRecord, record_id)
        if not record or not record.audio_file_key:
            return
        record.asr_status = "processing"
        await db.commit()

        try:
            audio_bytes = storage_service.read_bytes(record.audio_file_key)
            segments = await ai_gateway.transcribe_audio(
                record.audio_file_name or "interview.mp3", audio_bytes
            )
            record.transcript_json = segments
            record.asr_status = "success"
            record.asr_error = None
        except Exception as exc:
            record.asr_status = "failed"
            record.asr_error = f"语音转写失败，请补充文字面试纪要后继续生成报告: {exc}"
            logger.warning("ASR failed (%s): %s", record_id, sanitize_log_text(str(exc)))
        await db.commit()


async def reevaluate_pending_candidates_task(job_id: str) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, job_id)
        if not job:
            return
        stmt = select(Candidate).where(
            Candidate.job_id == job_id,
            Candidate.status == "pending_screen",
        )
        candidates = (await db.execute(stmt)).scalars().all()
        for cand in candidates:
            res_stmt = (
                select(Resume)
                .where(Resume.candidate_id == cand.id, Resume.parse_status == "success")
                .order_by(Resume.created_at.desc())
            )
            resume = (await db.execute(res_stmt)).scalars().first()
            if not resume or not resume.raw_text:
                continue
            result = await ai_gateway.parse_and_match_resume(
                raw_text=resume.raw_text,
                file_name=resume.file_name,
                job_title=job.title,
                scorecard=job.scorecard_json or [],
            )
            resume.ai_match_score = result.get("match_score")
            resume.ai_recommend_level = result.get("recommend_level")
            resume.ai_match_detail_json = {
                "dimension_matches": result.get("dimension_matches", []),
                "highlights": result.get("highlights", []),
                "risks": result.get("risks", []),
                "evidence": result.get("evidence", []),
            }
            resume.scorecard_version = job.scorecard_version
        await db.commit()


async def enqueue_task(func_name: str, *args: str) -> None:
    settings = get_settings()
    if settings.QUEUE_MODE == "redis":
        try:
            from arq import create_pool
            from arq.connections import RedisSettings

            pool = await create_pool(RedisSettings.from_dsn(settings.REDIS_URL))
            await pool.enqueue_job(func_name, *args)
            await pool.close()
            return
        except Exception as exc:
            logger.warning("Redis enqueue fallback to local: %s", exc)

    mapping = {
        "process_resume_task": process_resume_task,
        "process_asr_task": process_asr_task,
        "reevaluate_pending_candidates_task": reevaluate_pending_candidates_task,
    }
    fn = mapping[func_name]
    asyncio.create_task(fn(*args))
