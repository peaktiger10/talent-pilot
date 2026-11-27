from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


CandidateStatus = Literal[
    "pending_screen",
    "to_interview",
    "evaluated",
    "next_round",
    "offer",
    "rejected",
]

JobStatus = Literal["draft", "active", "archived"]


class ScorecardDimension(BaseModel):
    name: str
    weight: int = Field(ge=1, le=100)
    description: str
    high_anchor: str
    medium_anchor: str
    low_anchor: str


class JobCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    department: Optional[str] = None
    experience_req: Optional[str] = "不限（由 AI 结合主营业务建议）"
    education_req: Optional[str] = None
    salary_range: Optional[str] = None
    location: Optional[str] = None
    summary_prompt: str = Field(min_length=2)  # 主营业务 / 岗位需求简述
    bonus_info: Optional[str] = None
    auto_generate: bool = True


class JobUpdateRequest(BaseModel):
    title: Optional[str] = None
    department: Optional[str] = None
    experience_req: Optional[str] = None
    education_req: Optional[str] = None
    salary_range: Optional[str] = None
    location: Optional[str] = None
    summary_prompt: Optional[str] = None
    bonus_info: Optional[str] = None
    jd_content: Optional[str] = None
    scorecard_json: Optional[list[ScorecardDimension]] = None
    status: Optional[JobStatus] = None
    reevaluate_pending: bool = False


class JobResponse(BaseModel):
    id: str
    title: str
    department: Optional[str]
    experience_req: str
    education_req: Optional[str]
    salary_range: Optional[str]
    location: Optional[str]
    summary_prompt: str
    bonus_info: Optional[str]
    jd_content: str
    scorecard_json: list[dict[str, Any]]
    scorecard_version: int
    status: str
    created_at: datetime
    updated_at: datetime
    candidate_count: int = 0

    model_config = {"from_attributes": True}


class CandidateManualCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: Optional[str] = None
    email: Optional[str] = None
    education: Optional[str] = None
    years_of_experience: Optional[str] = None
    recent_company: Optional[str] = None
    recent_title: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    summary: Optional[str] = None


class CandidateProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    parsed_profile_json: Optional[dict[str, Any]] = None


class CandidateStatusChangeRequest(BaseModel):
    target_status: CandidateStatus
    reject_reason: Optional[str] = None


class BatchStatusChangeRequest(BaseModel):
    candidate_ids: list[str] = Field(min_length=1)
    target_status: CandidateStatus
    reject_reason: Optional[str] = None


class ResumeResponse(BaseModel):
    id: str
    candidate_id: str
    batch_id: Optional[str]
    file_name: str
    file_type: str
    file_size: int
    parse_status: str
    parse_error: Optional[str]
    raw_text: Optional[str] = None
    parsed_profile_json: dict[str, Any]
    ai_match_score: Optional[int]
    ai_recommend_level: Optional[str]
    ai_match_detail_json: dict[str, Any]
    scorecard_version: int
    created_at: datetime

    model_config = {"from_attributes": True}


class CandidateResponse(BaseModel):
    id: str
    job_id: str
    name: str
    phone: Optional[str]
    email: Optional[str]
    masked_phone: Optional[str] = None
    masked_email: Optional[str] = None
    status: str
    pre_reject_status: Optional[str]
    reject_reason: Optional[str]
    is_duplicate: bool
    duplicate_of_id: Optional[str]
    created_at: datetime
    updated_at: datetime
    latest_resume: Optional[ResumeResponse] = None

    model_config = {"from_attributes": True}


class InterviewQuestionItem(BaseModel):
    id: str
    category: Literal["icebreaker", "resume_doubt", "core_competency", "custom"]
    dimension: Optional[str] = None
    question: str
    intent: str
    follow_up: str


class InterviewGuideUpdateRequest(BaseModel):
    questions_json: list[InterviewQuestionItem]


class InterviewGuideResponse(BaseModel):
    id: str
    candidate_id: str
    questions_json: list[dict[str, Any]]
    is_edited: bool
    updated_at: datetime

    model_config = {"from_attributes": True}


class TranscriptSegment(BaseModel):
    speaker: str
    timestamp: str
    text: str


class InterviewRecordUpdateRequest(BaseModel):
    transcript_json: Optional[list[TranscriptSegment]] = None
    manual_notes: Optional[str] = None


class InterviewRecordResponse(BaseModel):
    id: str
    candidate_id: str
    audio_file_name: Optional[str]
    asr_status: str
    asr_error: Optional[str]
    transcript_json: list[dict[str, Any]]
    manual_notes: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EvaluationReportUpdateRequest(BaseModel):
    final_content_json: dict[str, Any]
    hr_final_comment: Optional[str] = None


class EvaluationReportResponse(BaseModel):
    id: str
    candidate_id: str
    scorecard_version: int
    ai_draft_json: dict[str, Any]
    final_content_json: dict[str, Any]
    is_human_reviewed: bool
    hr_final_comment: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
