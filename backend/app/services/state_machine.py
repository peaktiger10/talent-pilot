from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import AuditLog, Candidate

VALID_STATUSES = {
    "pending_screen",
    "to_interview",
    "evaluated",
    "next_round",
    "offer",
    "rejected",
}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending_screen": {"to_interview", "rejected"},
    "to_interview": {"evaluated", "rejected", "pending_screen"},
    "evaluated": {"next_round", "offer", "rejected"},
    "next_round": {"offer", "rejected", "evaluated"},
    "offer": {"rejected", "next_round"},
    # rejected can be restored to its pre_reject_status (or pending_screen / to_interview)
    "rejected": {"pending_screen", "to_interview", "evaluated"},
}


async def transition_candidate_status(
    db: AsyncSession,
    candidate: Candidate,
    target_status: str,
    operator_id: str,
    reject_reason: str | None = None,
) -> Candidate:
    """Human-in-the-loop 唯一状态流转入口，严禁 AI 任务自动调用此函数。"""
    if not operator_id or operator_id.startswith("ai-"):
        raise HTTPException(status_code=403, detail="状态变更必须由已登录 HR 人工操作触发")

    if target_status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"无效的目标状态: {target_status}")

    current = candidate.status
    if current == target_status:
        return candidate

    # HR 人工拥有完整状态调整权限，支持按实际招聘进展灵活流转或回退
    if target_status == "rejected":
        candidate.pre_reject_status = current
        candidate.reject_reason = reject_reason
    elif current == "rejected":
        # 人工恢复时清除淘汰原因
        candidate.reject_reason = None
        candidate.pre_reject_status = None

    candidate.status = target_status

    audit = AuditLog(
        operator_id=operator_id,
        target_type="candidate",
        target_id=candidate.id,
        action="status_change",
        diff_json={
            "from": current,
            "to": target_status,
            "reject_reason": reject_reason,
        },
    )
    db.add(audit)
    await db.flush()
    return candidate
