"use client";

import React, { useState, useRef } from "react";
import {
  AlertTriangle,
  CheckSquare,
  FileUp,
  RotateCcw,
  ShieldAlert,
  Trash2,
  UserPlus,
  Users,
  XCircle,
} from "lucide-react";
import { api, Candidate, CandidateStatus, STATUS_LABELS } from "@/lib/api";

interface Props {
  jobId: string;
  candidates: Candidate[];
  onRefresh: () => void;
  onSelectCandidate: (candidate: Candidate) => void;
}

const STATUS_TABS: { key: string; label: string }[] = [
  { key: "all", label: "全部" },
  { key: "pending_screen", label: "待筛选" },
  { key: "to_interview", label: "待面试" },
  { key: "evaluated", label: "已出报告" },
  { key: "next_round", label: "推进复试" },
  { key: "offer", label: "拟录用" },
  { key: "rejected", label: "已淘汰" },
];

export default function ResumeScreeningBoard({
  jobId,
  candidates,
  onRefresh,
  onSelectCandidate,
}: Props) {
  const [activeTab, setActiveTab] = useState("all");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [batchProgress, setBatchProgress] = useState<{
    total: number;
    success: number;
    failed: number;
    status: string;
  } | null>(null);
  const [showManualModal, setShowManualModal] = useState(false);
  const [manualForm, setManualForm] = useState({
    name: "",
    phone: "",
    email: "",
    education: "本科",
    years_of_experience: "3年",
    summary: "",
  });
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const filtered =
    activeTab === "all" ? candidates : candidates.filter((c) => c.status === activeTab);

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setError(null);
    setUploading(true);
    try {
      const fileArr = Array.from(files);
      const res = await api.uploadResumesBatch(jobId, fileArr);
      setBatchProgress({
        total: res.total_count,
        success: 0,
        failed: 0,
        status: "processing",
      });

      const poll = setInterval(async () => {
        try {
          const st = await api.getBatchStatus(res.batch_id);
          setBatchProgress({
            total: st.total_count,
            success: st.success_count,
            failed: st.failed_count,
            status: st.status,
          });
          onRefresh();
          if (st.status === "completed") {
            clearInterval(poll);
            setUploading(false);
          }
        } catch {
          clearInterval(poll);
          setUploading(false);
        }
      }, 1000);
    } catch (e: any) {
      setError(e.message);
      setUploading(false);
    }
  };

  const handleBatchApprove = async () => {
    if (selectedIds.length === 0) return;
    try {
      await api.batchChangeStatus(selectedIds, "to_interview");
      setSelectedIds([]);
      onRefresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleSingleStatus = async (cand: Candidate, target: CandidateStatus) => {
    let reason: string | undefined;
    if (target === "rejected") {
      const input = window.prompt(`确认将「${cand.name}」标记为已淘汰？（可选填写原因）`, "综合匹配度暂不符合要求");
      if (input === null) return;
      reason = input || undefined;
    }
    try {
      await api.changeCandidateStatus(cand.id, target, reason);
      onRefresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleRestore = async (cand: Candidate) => {
    const restoreTo = cand.pre_reject_status || "pending_screen";
    try {
      await api.changeCandidateStatus(cand.id, restoreTo);
      onRefresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleDelete = async (cand: Candidate) => {
    if (!window.confirm(`确定彻底删除候选人「${cand.name}」及其所有简历、录音和评估报告吗？此操作不可撤销。`)) {
      return;
    }
    try {
      await api.deleteCandidate(cand.id);
      onRefresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const handleCreateManual = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createManualCandidate(jobId, manualForm);
      setShowManualModal(false);
      setManualForm({ name: "", phone: "", email: "", education: "本科", years_of_experience: "3年", summary: "" });
      onRefresh();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-4">
      {/* Human-in-the-loop Disclaimer */}
      <div className="flex items-center justify-between rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-xs text-amber-900">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-amber-600" />
          <span>
            <strong>Human-in-the-loop 原则：</strong>AI 评分与推荐等级仅供参考，系统绝不自动淘汰任何候选人，所有状态推进与淘汰均需 HR 人工确认。
          </span>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
          {error}
        </div>
      )}

      {/* Upload Dropzone & Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-dashed border-indigo-300 bg-white p-4 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
            <FileUp className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-medium text-slate-800">
              批量上传本地简历（支持 PDF / DOCX / TXT / 图片，单次最多 50 份）
            </p>
            <p className="text-xs text-slate-500">
              系统将异步解析简历、检测重复投递，并严格对照岗位评分卡计算匹配度
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.doc,.png,.jpg,.jpeg,.txt"
            className="hidden"
            onChange={(e) => handleFilesSelected(e.target.files)}
          />
          <button
            onClick={() => setShowManualModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <UserPlus className="h-4 w-4" />
            手动录入（降级兜底）
          </button>
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <FileUp className="h-4 w-4" />
            {uploading ? "解析队列处理中..." : "选择/批量上传简历"}
          </button>
        </div>
      </div>

      {batchProgress && (
        <div className="rounded-lg border border-indigo-100 bg-indigo-50/60 px-4 py-2.5 text-xs text-indigo-800">
          解析批次进度：共 {batchProgress.total} 份 ｜ 成功 {batchProgress.success} 份 ｜ 失败 {batchProgress.failed} 份（
          {batchProgress.status === "completed" ? "全部处理完成" : "异步解析中..."}）
        </div>
      )}

      {/* Status Filter Tabs & Batch Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {STATUS_TABS.map((tab) => {
            const count =
              tab.key === "all"
                ? candidates.length
                : candidates.filter((c) => c.status === tab.key).length;
            return (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  activeTab === tab.key
                    ? "bg-slate-900 text-white"
                    : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
                }`}
              >
                {tab.label} ({count})
              </button>
            );
          })}
        </div>

        {selectedIds.length > 0 && (
          <button
            onClick={handleBatchApprove}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
          >
            <CheckSquare className="h-3.5 w-3.5" />
            批量通过初筛 ({selectedIds.length})
          </button>
        )}
      </div>

      {/* Candidates Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-slate-400">
            <Users className="mb-2 h-10 w-10 opacity-40" />
            <p className="text-sm">当前筛选条件下暂无候选人，请上传简历开始智能初筛</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <tr>
                  <th className="w-10 px-3 py-3"></th>
                  <th className="px-4 py-3">候选人</th>
                  <th className="px-4 py-3">AI 匹配度</th>
                  <th className="px-4 py-3">核心亮点 & 风险提示</th>
                  <th className="px-4 py-3">当前状态</th>
                  <th className="px-4 py-3 text-right">HR 人工操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((cand) => {
                  const res = cand.latest_resume;
                  const score = res?.ai_match_score;
                  const highlights = res?.ai_match_detail_json?.highlights || [];
                  const risks = res?.ai_match_detail_json?.risks || [];

                  return (
                    <tr key={cand.id} className="hover:bg-slate-50/80">
                      <td className="px-3 py-3">
                        {cand.status === "pending_screen" && (
                          <input
                            type="checkbox"
                            checked={selectedIds.includes(cand.id)}
                            onChange={() => toggleSelect(cand.id)}
                            className="rounded border-slate-300"
                          />
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <button
                          onClick={() => onSelectCandidate(cand)}
                          className="text-left font-semibold text-indigo-700 hover:underline"
                        >
                          {cand.name}
                        </button>
                        <div className="mt-0.5 text-xs text-slate-500">
                          {cand.masked_phone || "无手机号"} · {res?.parsed_profile_json?.education || "学历待核实"} ·{" "}
                          {res?.parsed_profile_json?.years_of_experience || "经验待核实"}
                        </div>
                        {cand.is_duplicate && (
                          <span className="mt-1 inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                            <AlertTriangle className="h-3 w-3" /> 疑似重复投递
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {res?.parse_status === "failed" ? (
                          <span className="text-xs text-rose-600" title={res.parse_error || ""}>
                            解析失败：{res.parse_error?.slice(0, 24)}...
                          </span>
                        ) : res?.parse_status !== "success" ? (
                          <span className="text-xs text-slate-400">解析中...</span>
                        ) : (
                          <div>
                            <span
                              className={`text-lg font-bold ${
                                (score || 0) >= 85
                                  ? "text-emerald-600"
                                  : (score || 0) >= 72
                                  ? "text-indigo-600"
                                  : "text-amber-600"
                              }`}
                            >
                              {score ?? "-"}
                            </span>
                            <span className="text-xs text-slate-400"> / 100</span>
                            <div className="mt-0.5 text-xs font-medium text-slate-600">
                              {res.ai_recommend_level}
                            </div>
                          </div>
                        )}
                      </td>
                      <td className="max-w-md px-4 py-3 text-xs">
                        {highlights[0] && (
                          <p className="truncate text-emerald-700">✓ {highlights[0]}</p>
                        )}
                        {risks[0] && (
                          <p className="mt-0.5 truncate text-amber-700">! {risks[0]}</p>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <select
                          value={cand.status}
                          onChange={(e) =>
                            handleSingleStatus(cand, e.target.value as CandidateStatus)
                          }
                          className={`rounded-full border px-2.5 py-1 text-xs font-medium focus:outline-none ${
                            cand.status === "rejected"
                              ? "border-slate-200 bg-slate-100 text-slate-600"
                              : cand.status === "offer"
                              ? "border-emerald-200 bg-emerald-100 text-emerald-800"
                              : cand.status === "to_interview" || cand.status === "evaluated"
                              ? "border-indigo-200 bg-indigo-100 text-indigo-800"
                              : "border-amber-200 bg-amber-100 text-amber-800"
                          }`}
                        >
                          {(Object.keys(STATUS_LABELS) as CandidateStatus[]).map((stKey) => (
                            <option key={stKey} value={stKey} className="bg-white text-slate-800">
                              {STATUS_LABELS[stKey]}
                            </option>
                          ))}
                        </select>
                        {cand.status === "rejected" && cand.reject_reason && (
                          <p className="mt-1 max-w-[140px] truncate text-[11px] text-slate-400" title={cand.reject_reason}>
                            原因：{cand.reject_reason}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() => onSelectCandidate(cand)}
                            className="rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            详情 / 面试
                          </button>
                          {cand.status === "pending_screen" && (
                            <>
                              <button
                                onClick={() => handleSingleStatus(cand, "to_interview")}
                                className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                              >
                                通过初筛
                              </button>
                              <button
                                onClick={() => handleSingleStatus(cand, "rejected")}
                                className="rounded border border-rose-200 px-2 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50"
                              >
                                <XCircle className="h-3.5 w-3.5" />
                              </button>
                            </>
                          )}
                          {cand.status === "rejected" && (
                            <button
                              onClick={() => handleRestore(cand)}
                              className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-100"
                              title="恢复状态"
                            >
                              <RotateCcw className="h-3.5 w-3.5" />
                              恢复
                            </button>
                          )}
                          <button
                            onClick={() => handleDelete(cand)}
                            className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                            title="彻底删除候选人数据"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Manual Candidate Modal */}
      {showManualModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateManual}
            className="w-full max-w-md space-y-3 rounded-xl bg-white p-5 shadow-xl"
          >
            <h3 className="text-base font-semibold text-slate-900">手动录入候选人（OCR 失败兜底）</h3>
            <input
              required
              placeholder="候选人姓名 *"
              value={manualForm.name}
              onChange={(e) => setManualForm({ ...manualForm, name: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                placeholder="手机号"
                value={manualForm.phone}
                onChange={(e) => setManualForm({ ...manualForm, phone: e.target.value })}
                className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              <input
                placeholder="邮箱"
                value={manualForm.email}
                onChange={(e) => setManualForm({ ...manualForm, email: e.target.value })}
                className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input
                placeholder="学历"
                value={manualForm.education}
                onChange={(e) => setManualForm({ ...manualForm, education: e.target.value })}
                className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              <input
                placeholder="工作年限"
                value={manualForm.years_of_experience}
                onChange={(e) => setManualForm({ ...manualForm, years_of_experience: e.target.value })}
                className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <textarea
              rows={3}
              placeholder="核心背景摘要"
              value={manualForm.summary}
              onChange={(e) => setManualForm({ ...manualForm, summary: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowManualModal(false)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-600"
              >
                取消
              </button>
              <button
                type="submit"
                className="rounded-lg bg-indigo-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
              >
                保存录入
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
