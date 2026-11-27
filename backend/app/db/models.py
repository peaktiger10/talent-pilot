import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    experience_req: Mapped[str] = mapped_column(String(120), nullable=False)
    education_req: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    salary_range: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    summary_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    bonus_info: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    jd_content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scorecard_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    scorecard_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")  # draft|active|archived

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    candidates: Mapped[list["Candidate"]] = relationship(
        "Candidate", back_populates="job", cascade="all, delete-orphan"
    )


class ResumeBatch(Base):
    __tablename__ = "resume_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processing")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="待解析候选人")
    phone: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)

    # 状态机: pending_screen | to_interview | evaluated | next_round | offer | rejected
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_screen", index=True)
    pre_reject_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    reject_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duplicate_of_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    job: Mapped["Job"] = relationship("Job", back_populates="candidates")
    resumes: Mapped[list["Resume"]] = relationship(
        "Resume", back_populates="candidate", cascade="all, delete-orphan"
    )
    interview_guide: Mapped[Optional["InterviewGuide"]] = relationship(
        "InterviewGuide", back_populates="candidate", uselist=False, cascade="all, delete-orphan"
    )
    interview_records: Mapped[list["InterviewRecord"]] = relationship(
        "InterviewRecord", back_populates="candidate", cascade="all, delete-orphan"
    )
    evaluation_report: Mapped[Optional["EvaluationReport"]] = relationship(
        "EvaluationReport", back_populates="candidate", uselist=False, cascade="all, delete-orphan"
    )


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    parse_status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")  # queued|processing|success|failed
    parse_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    parsed_profile_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ai_match_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ai_recommend_level: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    ai_match_detail_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    scorecard_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="resumes")


class InterviewGuide(Base):
    __tablename__ = "interview_guides"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), unique=True, nullable=False)
    questions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    is_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="interview_guide")


class InterviewRecord(Base):
    __tablename__ = "interview_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    audio_file_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    audio_file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    asr_status: Mapped[str] = mapped_column(String(32), nullable=False, default="none")  # none|processing|success|failed
    asr_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcript_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    manual_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="interview_records")


class EvaluationReport(Base):
    __tablename__ = "evaluation_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), unique=True, nullable=False)
    scorecard_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    ai_draft_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    final_content_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_human_reviewed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hr_final_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="evaluation_report")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    operator_id: Mapped[str] = mapped_column(String(120), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    diff_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
