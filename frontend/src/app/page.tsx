"use client";

import React, { useEffect, useState } from "react";
import { Briefcase, FileCheck2, Plus, Settings, Sparkles, Trash2, Users } from "lucide-react";
import { api, Candidate, Job } from "@/lib/api";
import JobScorecardPanel from "@/components/JobScorecardPanel";
import ResumeScreeningBoard from "@/components/ResumeScreeningBoard";
import CandidateDetailDrawer from "@/components/CandidateDetailDrawer";
import AISettingsModal from "@/components/AISettingsModal";

export default function HomePage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [activeView, setActiveView] = useState<"job" | "candidates">("job");
  const [selectedCandidate, setSelectedCandidate] = useState<Candidate | null>(null);

  const [showCreateJob, setShowCreateJob] = useState(false);
  const [showAISettings, setShowAISettings] = useState(false);
  const [aiProviderLabel, setAiProviderLabel] = useState("内置演示引擎");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [jobForm, setJobForm] = useState({
    title: "",
    department: "",
    experience_req: "",
    education_req: "",
    salary_range: "",
    location: "",
    summary_prompt: "",
    bonus_info: "",
  });

  const loadJobs = async () => {
    const list = await api.listJobs();
    setJobs(list);
    if (!selectedJobId && list.length > 0) {
      setSelectedJobId(list[0].id);
    }
  };

  const loadCandidates = async (jobId: string) => {
    const list = await api.listCandidates(jobId);
    setCandidates(list);
    if (selectedCandidate) {
      const updated = list.find((c) => c.id === selectedCandidate.id);
      if (updated) setSelectedCandidate(updated);
    }
  };

  const loadAISettingsLabel = () => {
    api
      .getAISettings()
      .then((s) => {
        if (s.ai_provider === "deepseek") {
          setAiProviderLabel(`DeepSeek (${s.deepseek_model})`);
        } else if (s.ai_provider === "openai") {
          setAiProviderLabel(`OpenAI (${s.openai_model})`);
        } else {
          setAiProviderLabel("内置演示引擎");
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadJobs().catch(() => {});
    loadAISettingsLabel();
  }, []);

  useEffect(() => {
    if (selectedJobId) {
      loadCandidates(selectedJobId).catch(() => {});
    } else {
      setCandidates([]);
    }
  }, [selectedJobId]);

  const selectedJob = jobs.find((j) => j.id === selectedJobId) || null;

  const handleCreateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      const created = await api.createJob({ ...jobForm, auto_generate: true });
      await loadJobs();
      setSelectedJobId(created.id);
      setActiveView("job");
      setShowCreateJob(false);
      setJobForm({
        title: "",
        department: "",
        experience_req: "",
        education_req: "",
        salary_range: "",
        location: "",
        summary_prompt: "",
        bonus_info: "",
      });
    } catch (err: any) {
      setCreateError(err.message || "创建岗位失败");
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteJob = async (e: React.MouseEvent, job: Job) => {
    e.stopPropagation();
    if (
      !window.confirm(
        `确定删除招聘岗位「${job.title}」吗？该岗位下所有候选人（${job.candidate_count} 人）、简历与评估记录也将一并删除。`
      )
    ) {
      return;
    }
    await api.deleteJob(job.id);
    const remaining = jobs.filter((j) => j.id !== job.id);
    setJobs(remaining);
    if (selectedJobId === job.id) {
      setSelectedJobId(remaining.length > 0 ? remaining[0].id : null);
      setSelectedCandidate(null);
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Left Sidebar: Job List */}
      <aside className="flex w-72 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-200 p-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-slate-900">才舵 · AI 招聘工作台</h1>
              <p className="text-[11px] text-slate-500">Human-in-the-loop HR 副驾驶</p>
            </div>
          </div>
          <button
            onClick={() => setShowCreateJob(true)}
            className="mt-4 flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" />
            新建招聘岗位
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-3 space-y-1.5">
          <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            招聘岗位 ({jobs.length})
          </p>
          {jobs.map((job) => (
            <div
              key={job.id}
              onClick={() => setSelectedJobId(job.id)}
              className={`group cursor-pointer w-full rounded-lg p-3 text-left transition ${
                job.id === selectedJobId
                  ? "bg-indigo-50 border border-indigo-200"
                  : "hover:bg-slate-50 border border-transparent"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-semibold text-slate-800">{job.title}</span>
                <div className="flex items-center gap-1 shrink-0">
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      job.status === "active"
                        ? "bg-emerald-100 text-emerald-700"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {job.status === "active" ? "启用中" : "草稿"}
                  </span>
                  <button
                    type="button"
                    onClick={(e) => handleDeleteJob(e, job)}
                    className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    title="删除岗位"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                <span>{job.department || "通用部门"}</span>
                <span>{job.candidate_count} 位候选人</span>
              </div>
            </div>
          ))}
        </div>

        <div className="border-t border-slate-200 p-3">
          <button
            onClick={() => setShowAISettings(true)}
            className="flex w-full items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 hover:bg-slate-100"
          >
            <span className="inline-flex items-center gap-1.5 font-medium">
              <Settings className="h-3.5 w-3.5 text-indigo-600" />
              AI 模型设置
            </span>
            <span className="truncate max-w-[110px] text-[11px] text-indigo-700 font-semibold">
              {aiProviderLabel}
            </span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6">
        {!selectedJob ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <Briefcase className="mb-3 h-12 w-12 text-slate-300" />
            <h2 className="text-lg font-semibold text-slate-700">欢迎使用才舵（TalentPilot）</h2>
            <p className="mt-1 max-w-md text-sm text-slate-500">
              点击左侧「新建招聘岗位」，输入岗位简述即可自动生成专业 JD 与评估评分卡，随后批量上传简历开始智能初筛。
            </p>
            <button
              onClick={() => setShowCreateJob(true)}
              className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              <Plus className="h-4 w-4" /> 创建第一个岗位
            </button>
          </div>
        ) : (
          <div className="mx-auto max-w-6xl space-y-5">
            {/* Top View Switcher */}
            <div className="flex items-center gap-2 border-b border-slate-200 pb-3">
              <button
                onClick={() => setActiveView("job")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  activeView === "job"
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
                }`}
              >
                <FileCheck2 className="h-4 w-4" />
                岗位 JD 与评分卡
              </button>
              <button
                onClick={() => setActiveView("candidates")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium transition ${
                  activeView === "candidates"
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
                }`}
              >
                <Users className="h-4 w-4" />
                简历初筛与面试看板 ({candidates.length})
              </button>
            </div>

            {activeView === "job" ? (
              <JobScorecardPanel
                job={selectedJob}
                onUpdated={(updated) => {
                  setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
                }}
              />
            ) : (
              <ResumeScreeningBoard
                jobId={selectedJob.id}
                candidates={candidates}
                onRefresh={() => loadCandidates(selectedJob.id)}
                onSelectCandidate={(cand) => setSelectedCandidate(cand)}
              />
            )}
          </div>
        )}
      </main>

      {/* Candidate Detail Slide-over */}
      {selectedCandidate && (
        <CandidateDetailDrawer
          candidate={selectedCandidate}
          onClose={() => setSelectedCandidate(null)}
          onUpdated={() => {
            if (selectedJobId) loadCandidates(selectedJobId);
          }}
        />
      )}

      {showAISettings && (
        <AISettingsModal
          onClose={() => setShowAISettings(false)}
          onSaved={loadAISettingsLabel}
        />
      )}

      {/* Create Job Modal */}
      {showCreateJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateJob}
            className="w-full max-w-lg space-y-3 rounded-xl bg-white p-6 shadow-xl"
          >
            <h3 className="text-base font-bold text-slate-900">新建招聘岗位（仅需主营业务，AI 自动生成 JD & 评分卡）</h3>
            {createError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {createError}
              </div>
            )}
            <div>
              <label className="text-xs font-medium text-slate-600">岗位名称 *</label>
              <input
                required
                placeholder="如：AI 产品经理 / 高级后端工程师 / 商业化运营"
                value={jobForm.title}
                onChange={(e) => setJobForm({ ...jobForm, title: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">公司主营业务 / 业务场景描述 *</label>
              <textarea
                required
                rows={4}
                placeholder="只需描述贵司主营业务与核心产品方向（例如：我们是一家专注于企业级 SaaS 与 AI 智能客服的科技公司，目前正在拓展大模型工作流与多渠道自动化产品线...），AI 将自动生成完整 JD 与评分卡"
                value={jobForm.summary_prompt}
                onChange={(e) => setJobForm({ ...jobForm, summary_prompt: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-200 p-2.5 text-sm"
              />
            </div>
            <details className="rounded-lg border border-slate-200 bg-slate-50/60 p-3">
              <summary className="cursor-pointer text-xs font-medium text-slate-600">
                可选补充条件（不填将由 AI 结合主营业务自动补全）
              </summary>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs text-slate-500">所属部门</label>
                  <input
                    placeholder="如：技术研发部"
                    value={jobForm.department}
                    onChange={(e) => setJobForm({ ...jobForm, department: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs text-slate-500">工作经验要求</label>
                  <input
                    placeholder="如：3年以上（选填）"
                    value={jobForm.experience_req}
                    onChange={(e) => setJobForm({ ...jobForm, experience_req: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs text-slate-500">学历要求</label>
                  <input
                    placeholder="如：本科及以上"
                    value={jobForm.education_req}
                    onChange={(e) => setJobForm({ ...jobForm, education_req: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs text-slate-500">薪资范围</label>
                  <input
                    placeholder="如：20k-35k"
                    value={jobForm.salary_range}
                    onChange={(e) => setJobForm({ ...jobForm, salary_range: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs text-slate-500">工作地点</label>
                  <input
                    placeholder="如：上海 / 远程"
                    value={jobForm.location}
                    onChange={(e) => setJobForm({ ...jobForm, location: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs text-slate-500">加分项</label>
                  <input
                    placeholder="选填"
                    value={jobForm.bonus_info}
                    onChange={(e) => setJobForm({ ...jobForm, bonus_info: e.target.value })}
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
                  />
                </div>
              </div>
            </details>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowCreateJob(false)}
                className="rounded-lg border border-slate-200 px-4 py-2 text-sm text-slate-600"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={creating}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {creating ? "AI 生成中..." : "创建并生成 JD & 评分卡"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
