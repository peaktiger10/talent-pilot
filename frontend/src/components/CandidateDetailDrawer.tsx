"use client";

import React, { useEffect, useState } from "react";
import {
  CheckCircle,
  ClipboardCopy,
  Download,
  FileAudio,
  FileText,
  Plus,
  Save,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  api,
  Candidate,
  CandidateStatus,
  EvaluationReport,
  InterviewGuide,
  InterviewQuestion,
  InterviewRecord,
  STATUS_LABELS,
} from "@/lib/api";

interface Props {
  candidate: Candidate;
  onClose: () => void;
  onUpdated: () => void;
}

export default function CandidateDetailDrawer({ candidate, onClose, onUpdated }: Props) {
  const [tab, setTab] = useState<"profile" | "original" | "interview" | "report">("profile");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Profile edit state
  const [name, setName] = useState(candidate.name);
  const [phone, setPhone] = useState(candidate.phone || "");
  const [email, setEmail] = useState(candidate.email || "");

  // Interview guide & records
  const [guide, setGuide] = useState<InterviewGuide | null>(null);
  const [questions, setQuestions] = useState<InterviewQuestion[]>([]);
  const [records, setRecords] = useState<InterviewRecord[]>([]);
  const [manualNotes, setManualNotes] = useState("");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [loadingGuide, setLoadingGuide] = useState(false);
  const [uploadingRecord, setUploadingRecord] = useState(false);

  // Evaluation report
  const [report, setReport] = useState<EvaluationReport | null>(null);
  const [reportDraft, setReportDraft] = useState<any>(null);
  const [hrComment, setHrComment] = useState("");
  const [generatingReport, setGeneratingReport] = useState(false);

  useEffect(() => {
    setName(candidate.name);
    setPhone(candidate.phone || "");
    setEmail(candidate.email || "");
    loadSubData();
  }, [candidate.id]);

  const loadSubData = async () => {
    try {
      const g = await api.getInterviewGuide(candidate.id);
      setGuide(g);
      setQuestions(g.questions_json || []);
    } catch {
      setGuide(null);
      setQuestions([]);
    }
    try {
      const recs = await api.listInterviewRecords(candidate.id);
      setRecords(recs);
    } catch {
      setRecords([]);
    }
    try {
      const rep = await api.getEvaluationReport(candidate.id);
      setReport(rep);
      setReportDraft(rep.final_content_json);
      setHrComment(rep.hr_final_comment || "");
    } catch {
      setReport(null);
      setReportDraft(null);
    }
  };

  const handleSaveProfile = async () => {
    setError(null);
    setNotice(null);
    try {
      await api.updateCandidateProfile(candidate.id, { name, phone, email });
      setNotice("候选人基础信息纠偏已保存");
      onUpdated();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleGenerateGuide = async () => {
    setLoadingGuide(true);
    setError(null);
    try {
      const g = await api.generateInterviewGuide(candidate.id);
      setGuide(g);
      setQuestions(g.questions_json || []);
      setNotice("已生成千人千面面试提纲！");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoadingGuide(false);
    }
  };

  const handleSaveGuide = async () => {
    try {
      const g = await api.updateInterviewGuide(candidate.id, questions);
      setGuide(g);
      setNotice("面试提纲已保存");
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleUploadRecord = async () => {
    if (!manualNotes.trim() && !audioFile) {
      setError("请上传面试录音或输入文字纪要");
      return;
    }
    setUploadingRecord(true);
    setError(null);
    try {
      const rec = await api.createInterviewRecord(candidate.id, manualNotes, audioFile);
      setManualNotes("");
      setAudioFile(null);
      setRecords((prev) => [rec, ...prev]);
      setNotice(audioFile ? "录音已上传，ASR 异步转写中..." : "文字纪要已保存");

      if (rec.asr_status === "processing") {
        const poll = setInterval(async () => {
          const list = await api.listInterviewRecords(candidate.id);
          setRecords(list);
          const updated = list.find((r) => r.id === rec.id);
          if (!updated || updated.asr_status !== "processing") {
            clearInterval(poll);
          }
        }, 1200);
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setUploadingRecord(false);
    }
  };

  const handleSaveTranscript = async (record: InterviewRecord, idx: number, newText: string) => {
    const nextTranscript = [...record.transcript_json];
    nextTranscript[idx] = { ...nextTranscript[idx], text: newText };
    try {
      const updated = await api.updateInterviewRecord(record.id, {
        transcript_json: nextTranscript,
      });
      setRecords((prev) => prev.map((r) => (r.id === record.id ? updated : r)));
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleGenerateReport = async () => {
    setGeneratingReport(true);
    setError(null);
    try {
      const rep = await api.generateEvaluationReport(candidate.id);
      setReport(rep);
      setReportDraft(rep.final_content_json);
      setHrComment(rep.hr_final_comment || "");
      setTab("report");
      setNotice("结构化面试评估报告已生成！");
      onUpdated();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setGeneratingReport(false);
    }
  };

  const handleSaveReport = async () => {
    if (!reportDraft) return;
    setError(null);
    try {
      const updated = await api.updateEvaluationReport(candidate.id, reportDraft, hrComment);
      setReport(updated);
      setNotice("HR 人工复核与终审意见已保存！");
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleCopyMarkdown = async () => {
    try {
      const res = await api.exportMarkdown(candidate.id);
      await navigator.clipboard.writeText(res.content);
      setNotice("Markdown 评估报告已复制到剪贴板，可直接粘贴至飞书/钉钉文档！");
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleDecision = async (target: CandidateStatus) => {
    let reason: string | undefined;
    if (target === "rejected") {
      const r = window.prompt("请输入淘汰原因（可选）：", "面试综合评估暂不匹配");
      if (r === null) return;
      reason = r || undefined;
    }
    try {
      await api.changeCandidateStatus(candidate.id, target, reason);
      setNotice(`已更新候选人状态为：${STATUS_LABELS[target]}`);
      onUpdated();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const resume = candidate.latest_resume;
  const profile = resume?.parsed_profile_json || {};
  const matchDetail = resume?.ai_match_detail_json || {};

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40">
      <div className="flex h-full w-full max-w-4xl flex-col bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-bold text-slate-900">{candidate.name}</h2>
              <select
                value={candidate.status}
                onChange={(e) => handleDecision(e.target.value as CandidateStatus)}
                className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700 focus:outline-none"
              >
                {(Object.keys(STATUS_LABELS) as CandidateStatus[]).map((stKey) => (
                  <option key={stKey} value={stKey} className="bg-white text-slate-800">
                    {STATUS_LABELS[stKey]}
                  </option>
                ))}
              </select>
              {resume?.ai_match_score != null && (
                <span className="rounded bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">
                  匹配度 {resume.ai_match_score} 分 ({resume.ai_recommend_level})
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              {candidate.masked_phone || "无手机"} · {candidate.masked_email || "无邮箱"} · 简历：{resume?.file_name || "无"}
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-slate-200 bg-slate-50 px-6">
          {[
            { key: "profile", label: "1. 深度简历画像与匹配" },
            { key: "original", label: "2. 简历原件预览" },
            { key: "interview", label: "3. 面试辅助（提纲/纪要）" },
            { key: "report", label: "4. 评估报告与导出" },
          ].map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key as any)}
              className={`border-b-2 px-4 py-3 text-sm font-medium transition ${
                tab === t.key
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
              {error}
            </div>
          )}
          {notice && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-700">
              {notice}
            </div>
          )}

          {tab === "profile" && (
            <div className="space-y-5">
              {/* 1. 基础信息与纠偏 */}
              <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-800">基础信息（支持 HR 人工纠偏）</h3>
                  <button
                    onClick={handleSaveProfile}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                  >
                    <Save className="h-3.5 w-3.5" /> 保存纠偏
                  </button>
                </div>
                <div className="grid grid-cols-3 gap-3 text-sm">
                  <div>
                    <label className="text-xs text-slate-500">姓名</label>
                    <input
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-500">手机号</label>
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-500">邮箱</label>
                    <input
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs text-slate-600 pt-1">
                  <div>最高学历：{profile.education || "待核实"}</div>
                  <div>工作年限：{profile.years_of_experience || "待核实"}</div>
                  <div>最近公司：{profile.recent_company || "待核实"}</div>
                  <div>最近职位：{profile.recent_title || "待核实"}</div>
                  <div className="col-span-2">
                    核心技能：
                    {(profile.skills || []).length > 0
                      ? (profile.skills as string[]).map((s) => (
                          <span
                            key={s}
                            className="mr-1.5 mt-1 inline-block rounded bg-indigo-50 px-2 py-0.5 text-indigo-700 font-medium"
                          >
                            {s}
                          </span>
                        ))
                      : "未提取到标签"}
                  </div>
                </div>
              </div>

              {/* 2. 逐维度评分卡匹配拆解 */}
              {matchDetail.dimension_matches && matchDetail.dimension_matches.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                  <h3 className="text-sm font-semibold text-slate-800">岗位评分卡逐维度匹配拆解</h3>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {matchDetail.dimension_matches.map((dm, idx) => (
                      <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-1.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-slate-800">
                            {dm.dimension}（权重 {dm.weight}%）
                          </span>
                          <span className="font-bold text-indigo-700">{dm.score} 分</span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                          <div
                            className={`h-full rounded-full ${
                              dm.score >= 80 ? "bg-emerald-500" : dm.score >= 65 ? "bg-indigo-500" : "bg-amber-500"
                            }`}
                            style={{ width: `${Math.min(100, Math.max(0, dm.score))}%` }}
                          />
                        </div>
                        <p className="text-xs text-slate-600">{dm.reason}</p>
                        {dm.evidence && (
                          <p className="text-[11px] text-slate-400 italic">依据：{dm.evidence}</p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 3. 职业稳定性与核心亮点/风险 */}
              {profile.career_stability && (
                <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 text-xs space-y-1">
                  <h4 className="text-sm font-semibold text-slate-800">职业轨迹与稳定性分析</h4>
                  <p className="text-slate-600">
                    平均在职时长：<strong>{profile.career_stability.avg_tenure}</strong> ｜ 识别履历段数：
                    <strong>{profile.career_stability.job_changes_count} 段</strong>
                  </p>
                  <p className="text-slate-500">{profile.career_stability.stability_note}</p>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
                  <h4 className="mb-2 text-sm font-semibold text-emerald-800">核心亮点</h4>
                  <ul className="list-disc space-y-1.5 pl-4 text-xs text-emerald-900">
                    {(matchDetail.highlights || ["暂无"]).map((h, i) => (
                      <li key={i}>{h}</li>
                    ))}
                  </ul>
                </div>
                <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-4">
                  <h4 className="mb-2 text-sm font-semibold text-amber-800">风险与待核实项</h4>
                  <ul className="list-disc space-y-1.5 pl-4 text-xs text-amber-900">
                    {(matchDetail.risks || ["暂无"]).map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* 4. 工作经历 */}
              {Array.isArray(profile.work_experience) && profile.work_experience.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                  <h4 className="text-sm font-semibold text-slate-800">工作经历</h4>
                  <div className="space-y-3">
                    {profile.work_experience.map((w: any, i: number) => (
                      <div key={i} className="border-l-2 border-indigo-300 pl-3 text-xs space-y-1">
                        <div className="flex items-center justify-between font-semibold text-slate-800">
                          <span>{w.company} · {w.title}</span>
                          <span className="text-slate-500 font-normal">{w.period}</span>
                        </div>
                        <p className="text-slate-600">职责：{w.responsibilities}</p>
                        {w.achievements && <p className="text-emerald-700">成果：{w.achievements}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 5. 项目经历 */}
              {Array.isArray(profile.projects) && profile.projects.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                  <h4 className="text-sm font-semibold text-slate-800">核心项目经历</h4>
                  <div className="space-y-2.5">
                    {profile.projects.map((p: any, i: number) => (
                      <div key={i} className="rounded-lg bg-slate-50 p-3 text-xs space-y-1">
                        <div className="flex items-center justify-between font-semibold text-slate-800">
                          <span>{p.name}（{p.role}）</span>
                          <span className="text-slate-400 font-normal">{p.period}</span>
                        </div>
                        <p className="text-slate-600">{p.description}</p>
                        {p.outcome && <p className="text-indigo-700">项目产出：{p.outcome}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 6. 教育背景 */}
              {Array.isArray(profile.education_history) && profile.education_history.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-4 space-y-2">
                  <h4 className="text-sm font-semibold text-slate-800">教育背景</h4>
                  {profile.education_history.map((edu: any, i: number) => (
                    <div key={i} className="flex items-center justify-between text-xs text-slate-700">
                      <span>
                        <strong>{edu.school}</strong> · {edu.major}（{edu.degree}）
                      </span>
                      <span className="text-slate-500">{edu.period}</span>
                    </div>
                  ))}
                </div>
              )}

              {matchDetail.evidence && matchDetail.evidence.length > 0 && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <h4 className="mb-2 text-xs font-semibold text-slate-700">简历原文关键证据摘录</h4>
                  <div className="space-y-1 text-xs text-slate-600">
                    {matchDetail.evidence.map((ev, i) => (
                      <p key={i} className="border-l-2 border-indigo-300 pl-2">
                        {ev}
                      </p>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === "original" && (
            <div className="space-y-4">
              {!resume ? (
                <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500">
                  暂无关联简历文件
                </div>
              ) : (
                <>
                  <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-800">{resume.file_name}</p>
                      <p className="text-xs text-slate-500">
                        格式：{resume.file_type.toUpperCase()} ｜ 大小：{(resume.file_size / 1024).toFixed(1)} KB
                      </p>
                    </div>
                    {resume.file_type !== "manual" && (
                      <a
                        href={api.resumeFileUrl(resume.id, true)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        <Download className="h-3.5 w-3.5" /> 下载原件
                      </a>
                    )}
                  </div>

                  {resume.file_type === "pdf" && (
                    <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
                      <iframe
                        src={api.resumeFileUrl(resume.id, false)}
                        className="h-[640px] w-full"
                        title="简历原件 PDF 预览"
                      />
                    </div>
                  )}

                  {["png", "jpg", "jpeg"].includes(resume.file_type) && (
                    <div className="flex justify-center rounded-xl border border-slate-200 bg-slate-50 p-4">
                      <img
                        src={api.resumeFileUrl(resume.id, false)}
                        alt={resume.file_name}
                        className="max-h-[640px] rounded object-contain"
                      />
                    </div>
                  )}

                  {resume.raw_text && (
                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                      <h4 className="mb-2 text-xs font-semibold text-slate-700">
                        {resume.file_type === "pdf" ? "提取文本对照（便于复制）" : "简历原文内容"}
                      </h4>
                      <pre className="max-h-[520px] overflow-y-auto whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-700">
                        {resume.raw_text}
                      </pre>
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {tab === "interview" && (
            <div className="space-y-6">
              {/* Pre-interview Guide */}
              <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-800">会前：千人千面面试提纲</h3>
                    <p className="text-xs text-slate-500">结合岗位评分卡与简历风险点生成，支持增删改</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={handleGenerateGuide}
                      disabled={loadingGuide}
                      className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      {loadingGuide ? "生成中..." : guide ? "重新生成提纲" : "一键生成提纲"}
                    </button>
                    {questions.length > 0 && (
                      <button
                        onClick={handleSaveGuide}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Save className="h-3.5 w-3.5" /> 保存提纲
                      </button>
                    )}
                  </div>
                </div>

                {questions.length > 0 && (
                  <div className="space-y-2.5">
                    {questions.map((q, idx) => (
                      <div key={q.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="rounded bg-indigo-100 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                            {q.dimension || q.category}
                          </span>
                          <button
                            onClick={() => setQuestions(questions.filter((_, i) => i !== idx))}
                            className="text-slate-400 hover:text-rose-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <input
                          value={q.question}
                          onChange={(e) => {
                            const next = [...questions];
                            next[idx] = { ...q, question: e.target.value };
                            setQuestions(next);
                          }}
                          className="w-full rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
                        />
                        <p className="text-[11px] text-slate-500">考察意图：{q.intent}</p>
                        <p className="text-[11px] text-slate-500">追问方向：{q.follow_up}</p>
                      </div>
                    ))}
                    <button
                      onClick={() =>
                        setQuestions([
                          ...questions,
                          {
                            id: Math.random().toString(36).slice(2, 8),
                            category: "custom",
                            dimension: "HR 自定义问题",
                            question: "请输入自定义面试问题",
                            intent: "补充考察",
                            follow_up: "根据候选人回答进一步追问",
                          },
                        ])
                      }
                      className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline"
                    >
                      <Plus className="h-3.5 w-3.5" /> 添加自定义问题
                    </button>
                  </div>
                )}
              </div>

              {/* Post-interview Recording & Notes */}
              <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                <h3 className="text-sm font-semibold text-slate-800">会后：面试录音上传与文字纪要</h3>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-600">
                      上传面试录音（MP3 / WAV / M4A，异步说话人分离转写）
                    </label>
                    <input
                      type="file"
                      accept=".mp3,.wav,.m4a,.ogg,.webm"
                      onChange={(e) => setAudioFile(e.target.files?.[0] || null)}
                      className="w-full rounded-lg border border-slate-200 bg-slate-50 p-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-600">
                      文字面试纪要（可单独填写或作为录音补充）
                    </label>
                    <textarea
                      rows={3}
                      value={manualNotes}
                      onChange={(e) => setManualNotes(e.target.value)}
                      placeholder="输入或粘贴面试过程中的关键观察与笔记..."
                      className="w-full rounded-lg border border-slate-200 p-2 text-xs"
                    />
                  </div>
                </div>
                <div className="flex items-center justify-between">
                  <button
                    onClick={handleUploadRecord}
                    disabled={uploadingRecord}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    <FileAudio className="h-3.5 w-3.5" />
                    {uploadingRecord ? "提交中..." : "提交面试记录 / 开始转写"}
                  </button>
                  <button
                    onClick={handleGenerateReport}
                    disabled={generatingReport}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    {generatingReport ? "正在生成评估报告..." : "生成结构化面试评估报告"}
                  </button>
                </div>

                {records.length > 0 && (
                  <div className="space-y-3 pt-2">
                    {records.map((rec) => (
                      <div key={rec.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium text-slate-700">
                            {rec.audio_file_name ? `录音：${rec.audio_file_name}` : "文字面试纪要"}
                          </span>
                          <span className="rounded bg-white px-2 py-0.5 text-slate-600 border border-slate-200">
                            ASR 状态：{rec.asr_status}
                          </span>
                        </div>
                        {rec.asr_error && <p className="text-xs text-rose-600">{rec.asr_error}</p>}
                        {rec.manual_notes && (
                          <p className="text-xs text-slate-700">纪要：{rec.manual_notes}</p>
                        )}
                        {rec.transcript_json && rec.transcript_json.length > 0 && (
                          <div className="space-y-1.5 border-t border-slate-200 pt-2">
                            <p className="text-[11px] font-medium text-slate-500">
                              语音转写文本（支持直接点击编辑纠错）：
                            </p>
                            {rec.transcript_json.map((seg, sIdx) => (
                              <div key={sIdx} className="flex items-start gap-2 text-xs">
                                <span className="shrink-0 rounded bg-slate-200 px-1.5 py-0.5 text-[10px] text-slate-700">
                                  {seg.timestamp} {seg.speaker}
                                </span>
                                <input
                                  defaultValue={seg.text}
                                  onBlur={(e) => {
                                    if (e.target.value !== seg.text) {
                                      handleSaveTranscript(rec, sIdx, e.target.value);
                                    }
                                  }}
                                  className="flex-1 rounded border border-transparent bg-white px-2 py-0.5 text-slate-800 focus:border-indigo-300 focus:outline-none"
                                />
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "report" && (
            <div className="space-y-5">
              {!reportDraft ? (
                <div className="rounded-xl border border-dashed border-slate-300 p-10 text-center">
                  <p className="text-sm text-slate-500">尚未生成面试评估报告</p>
                  <button
                    onClick={handleGenerateReport}
                    disabled={generatingReport}
                    className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
                  >
                    <Sparkles className="h-4 w-4" />
                    立即生成评估报告
                  </button>
                </div>
              ) : (
                <>
                  {/* Export & Review Bar */}
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <div className="flex items-center gap-2 text-xs">
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium ${
                          report?.is_human_reviewed
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {report?.is_human_reviewed ? "✓ 已人工复核" : "AI 初稿（待 HR 复核）"}
                      </span>
                      <span className="text-slate-500">评分卡 v{report?.scorecard_version}</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={handleCopyMarkdown}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <ClipboardCopy className="h-3.5 w-3.5" /> 复制 Markdown
                      </button>
                      <a
                        href={api.exportDownloadUrl(candidate.id, "docx")}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5" /> 导出 Word
                      </a>
                      <a
                        href={api.exportDownloadUrl(candidate.id, "pdf")}
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        <Download className="h-3.5 w-3.5" /> 导出 PDF
                      </a>
                    </div>
                  </div>

                  {/* Summary & Score */}
                  <div className="rounded-xl border border-slate-200 p-4 space-y-3">
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="text-xs text-slate-500">综合得分（0-100）</label>
                        <input
                          type="number"
                          value={reportDraft.overall_score ?? 0}
                          onChange={(e) =>
                            setReportDraft({ ...reportDraft, overall_score: Number(e.target.value) })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-bold text-indigo-700"
                        />
                      </div>
                      <div>
                        <label className="text-xs text-slate-500">建议结论</label>
                        <select
                          value={reportDraft.recommendation || "待定观察"}
                          onChange={(e) =>
                            setReportDraft({ ...reportDraft, recommendation: e.target.value })
                          }
                          className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                        >
                          <option value="建议推进">建议推进</option>
                          <option value="待定观察">待定观察</option>
                          <option value="不建议推进">不建议推进</option>
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="text-xs text-slate-500">综合评价摘要</label>
                      <textarea
                        rows={2}
                        value={reportDraft.summary || ""}
                        onChange={(e) => setReportDraft({ ...reportDraft, summary: e.target.value })}
                        className="mt-1 w-full rounded-lg border border-slate-200 p-2.5 text-sm"
                      />
                    </div>
                  </div>

                  {/* Dimension Evaluations */}
                  <div className="space-y-3">
                    <h4 className="text-sm font-semibold text-slate-800">分维度能力评估（含关键证据引用）</h4>
                    {(reportDraft.dimension_evaluations || []).map((dim: any, idx: number) => (
                      <div key={idx} className="rounded-xl border border-slate-200 p-4 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-semibold text-slate-800">
                            {dim.dimension}（权重 {dim.weight}%）
                          </span>
                          <div className="flex items-center gap-2 text-xs">
                            <span>得分 (1-5)：</span>
                            <input
                              type="number"
                              min={1}
                              max={5}
                              value={dim.score ?? ""}
                              placeholder="未考察"
                              onChange={(e) => {
                                const next = [...reportDraft.dimension_evaluations];
                                next[idx] = {
                                  ...dim,
                                  score: e.target.value ? Number(e.target.value) : null,
                                };
                                setReportDraft({ ...reportDraft, dimension_evaluations: next });
                              }}
                              className="w-16 rounded border border-slate-200 px-2 py-1 text-center font-semibold"
                            />
                          </div>
                        </div>
                        <textarea
                          rows={2}
                          value={dim.comment || ""}
                          onChange={(e) => {
                            const next = [...reportDraft.dimension_evaluations];
                            next[idx] = { ...dim, comment: e.target.value };
                            setReportDraft({ ...reportDraft, dimension_evaluations: next });
                          }}
                          className="w-full rounded-lg border border-slate-200 p-2 text-xs text-slate-700"
                        />
                        {dim.evidence_quotes && dim.evidence_quotes.length > 0 && (
                          <div className="rounded bg-slate-50 p-2 text-xs text-slate-600">
                            <span className="font-medium text-slate-700">证据引用：</span>
                            {dim.evidence_quotes.map((q: string, qi: number) => (
                              <p key={qi} className="mt-0.5 italic">
                                “{q}”
                              </p>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>

                  {/* HR Final Comment & Decision */}
                  <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-3">
                    <label className="block text-sm font-semibold text-indigo-950">
                      HR 人工终审意见
                    </label>
                    <textarea
                      rows={3}
                      value={hrComment}
                      onChange={(e) => setHrComment(e.target.value)}
                      placeholder="填写 HR 人工终审意见（例如：薪资预期匹配，建议安排业务主管二面）..."
                      className="w-full rounded-lg border border-indigo-200 bg-white p-2.5 text-sm"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <button
                        onClick={handleSaveReport}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700"
                      >
                        <Save className="h-3.5 w-3.5" /> 保存复核结果
                      </button>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleDecision("next_round")}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                        >
                          <CheckCircle className="h-3.5 w-3.5" /> 推进复试
                        </button>
                        <button
                          onClick={() => handleDecision("offer")}
                          className="rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-700"
                        >
                          拟录用
                        </button>
                        <button
                          onClick={() => handleDecision("rejected")}
                          className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
                        >
                          淘汰
                        </button>
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
