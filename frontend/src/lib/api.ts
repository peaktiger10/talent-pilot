const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

export type CandidateStatus =
  | "pending_screen"
  | "to_interview"
  | "evaluated"
  | "next_round"
  | "offer"
  | "rejected";

export const STATUS_LABELS: Record<CandidateStatus, string> = {
  pending_screen: "待筛选",
  to_interview: "初筛通过（待面试）",
  evaluated: "已生成评估报告",
  next_round: "推进复试",
  offer: "拟录用",
  rejected: "已淘汰",
};

export interface ScorecardDimension {
  name: string;
  weight: number;
  description: string;
  high_anchor: string;
  medium_anchor: string;
  low_anchor: string;
}

export interface Job {
  id: string;
  title: string;
  department?: string | null;
  experience_req: string;
  education_req?: string | null;
  salary_range?: string | null;
  location?: string | null;
  summary_prompt: string;
  bonus_info?: string | null;
  jd_content: string;
  scorecard_json: ScorecardDimension[];
  scorecard_version: number;
  status: "draft" | "active" | "archived";
  candidate_count: number;
  created_at: string;
  updated_at: string;
}

export interface ResumeInfo {
  id: string;
  candidate_id: string;
  batch_id?: string | null;
  file_name: string;
  file_type: string;
  file_size: number;
  parse_status: "queued" | "processing" | "success" | "failed";
  parse_error?: string | null;
  raw_text?: string | null;
  parsed_profile_json: Record<string, any>;
  ai_match_score?: number | null;
  ai_recommend_level?: string | null;
  ai_match_detail_json: {
    dimension_matches?: {
      dimension: string;
      weight: number;
      score: number;
      reason: string;
      evidence: string;
    }[];
    highlights?: string[];
    risks?: string[];
    evidence?: string[];
  };
  scorecard_version: number;
}

export interface Candidate {
  id: string;
  job_id: string;
  name: string;
  phone?: string | null;
  email?: string | null;
  masked_phone?: string | null;
  masked_email?: string | null;
  status: CandidateStatus;
  pre_reject_status?: CandidateStatus | null;
  reject_reason?: string | null;
  is_duplicate: boolean;
  duplicate_of_id?: string | null;
  created_at: string;
  updated_at: string;
  latest_resume?: ResumeInfo | null;
}

export interface InterviewQuestion {
  id: string;
  category: "icebreaker" | "resume_doubt" | "core_competency" | "custom";
  dimension?: string | null;
  question: string;
  intent: string;
  follow_up: string;
}

export interface InterviewGuide {
  id: string;
  candidate_id: string;
  questions_json: InterviewQuestion[];
  is_edited: boolean;
  updated_at: string;
}

export interface TranscriptSegment {
  speaker: string;
  timestamp: string;
  text: string;
}

export interface InterviewRecord {
  id: string;
  candidate_id: string;
  audio_file_name?: string | null;
  asr_status: "none" | "processing" | "success" | "failed";
  asr_error?: string | null;
  transcript_json: TranscriptSegment[];
  manual_notes: string;
  created_at: string;
}

export interface DimensionEvaluation {
  dimension: string;
  weight: number;
  score: number | null;
  comment: string;
  evidence_quotes: string[];
}

export interface EvaluationReport {
  id: string;
  candidate_id: string;
  scorecard_version: number;
  ai_draft_json: {
    overall_score: number;
    recommendation: string;
    summary: string;
    dimension_evaluations: DimensionEvaluation[];
    risks_and_next_steps: string[];
  };
  final_content_json: {
    overall_score: number;
    recommendation: string;
    summary: string;
    dimension_evaluations: DimensionEvaluation[];
    risks_and_next_steps: string[];
  };
  is_human_reviewed: boolean;
  hr_final_comment?: string | null;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "X-HR-Operator": "hr-admin",
      ...(options?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`;
    try {
      const err = await res.json();
      if (err.detail) msg = err.detail;
    } catch {}
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  listJobs: () => request<Job[]>("/jobs"),
  createJob: (payload: any) =>
    request<Job>("/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateJob: (jobId: string, payload: any) =>
    request<Job>(`/jobs/${jobId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  regenerateJob: (jobId: string) =>
    request<Job>(`/jobs/${jobId}/regenerate`, { method: "POST" }),
  deleteJob: (jobId: string) =>
    request<{ deleted: boolean; job_id: string }>(`/jobs/${jobId}`, { method: "DELETE" }),

  listCandidates: (jobId: string, status?: string) =>
    request<Candidate[]>(
      `/jobs/${jobId}/candidates${status ? `?status=${encodeURIComponent(status)}` : ""}`
    ),
  uploadResumesBatch: async (jobId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ batch_id: string; total_count: number; items: any[] }>(
      `/jobs/${jobId}/resumes/batch`,
      { method: "POST", body: form }
    );
  },
  getBatchStatus: (batchId: string) => request<any>(`/batches/${batchId}/status`),
  createManualCandidate: (jobId: string, payload: any) =>
    request<Candidate>(`/jobs/${jobId}/candidates/manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateCandidateProfile: (candidateId: string, payload: any) =>
    request<Candidate>(`/candidates/${candidateId}/profile`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  changeCandidateStatus: (
    candidateId: string,
    target_status: CandidateStatus,
    reject_reason?: string
  ) =>
    request<Candidate>(`/candidates/${candidateId}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_status, reject_reason }),
    }),
  batchChangeStatus: (
    candidate_ids: string[],
    target_status: CandidateStatus,
    reject_reason?: string
  ) =>
    request<{ updated_ids: string[] }>("/candidates/batch-status", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ candidate_ids, target_status, reject_reason }),
    }),
  deleteCandidate: (candidateId: string) =>
    request<{ deleted: boolean }>(`/candidates/${candidateId}`, { method: "DELETE" }),

  getInterviewGuide: (candidateId: string) =>
    request<InterviewGuide>(`/candidates/${candidateId}/interview-guide`),
  generateInterviewGuide: (candidateId: string) =>
    request<InterviewGuide>(`/candidates/${candidateId}/interview-guide/generate`, {
      method: "POST",
    }),
  updateInterviewGuide: (candidateId: string, questions_json: InterviewQuestion[]) =>
    request<InterviewGuide>(`/candidates/${candidateId}/interview-guide`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ questions_json }),
    }),

  listInterviewRecords: (candidateId: string) =>
    request<InterviewRecord[]>(`/candidates/${candidateId}/interview-records`),
  createInterviewRecord: async (
    candidateId: string,
    manualNotes: string,
    audioFile?: File | null
  ) => {
    const form = new FormData();
    form.append("manual_notes", manualNotes);
    if (audioFile) {
      form.append("audio_file", audioFile);
    }
    return request<InterviewRecord>(`/candidates/${candidateId}/interview-records`, {
      method: "POST",
      body: form,
    });
  },
  updateInterviewRecord: (recordId: string, payload: any) =>
    request<InterviewRecord>(`/interview-records/${recordId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getEvaluationReport: (candidateId: string) =>
    request<EvaluationReport>(`/candidates/${candidateId}/evaluation-report`),
  generateEvaluationReport: (candidateId: string) =>
    request<EvaluationReport>(`/candidates/${candidateId}/evaluation-reports`, {
      method: "POST",
    }),
  updateEvaluationReport: (
    candidateId: string,
    final_content_json: any,
    hr_final_comment?: string
  ) =>
    request<EvaluationReport>(`/candidates/${candidateId}/evaluation-report`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ final_content_json, hr_final_comment }),
    }),
  exportMarkdown: (candidateId: string) =>
    request<{ format: string; content: string }>(
      `/candidates/${candidateId}/evaluation-report/export?format=md`
    ),
  exportDownloadUrl: (candidateId: string, format: "pdf" | "docx") =>
    `${API_BASE}/candidates/${candidateId}/evaluation-report/export?format=${format}`,
  resumeFileUrl: (resumeId: string, download = false) =>
    `${API_BASE}/resumes/${resumeId}/file${download ? "?download=true" : ""}`,

  getAISettings: () =>
    request<{
      ai_provider: "mock" | "deepseek" | "openai";
      deepseek_model: string;
      deepseek_base_url: string;
      has_deepseek_key: boolean;
      masked_deepseek_key: string;
      openai_model: string;
      openai_base_url: string;
      has_openai_key: boolean;
    }>("/settings/ai"),
  updateAISettings: (payload: {
    ai_provider: "mock" | "deepseek" | "openai";
    deepseek_api_key?: string;
    deepseek_base_url?: string;
    deepseek_model?: string;
    openai_api_key?: string;
    openai_base_url?: string;
    openai_model?: string;
  }) =>
    request<any>("/settings/ai", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  testAIConnection: () =>
    request<{ ok: boolean; provider: string; model?: string; reply?: string; message?: string }>(
      "/settings/ai/test",
      { method: "POST" }
    ),
};
