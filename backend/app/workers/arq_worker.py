from arq.connections import RedisSettings
from app.core.config import get_settings
from app.workers.tasks import (
    process_asr_task,
    process_resume_task,
    reevaluate_pending_candidates_task,
)


async def arq_process_resume(ctx, resume_id: str) -> None:
    await process_resume_task(resume_id)


async def arq_process_asr(ctx, record_id: str) -> None:
    await process_asr_task(record_id)


async def arq_reevaluate_pending(ctx, job_id: str) -> None:
    await reevaluate_pending_candidates_task(job_id)


class WorkerSettings:
    functions = [
        arq_process_resume,
        arq_process_asr,
        arq_reevaluate_pending,
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
