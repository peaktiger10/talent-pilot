"use client";

import React, { useState, useEffect } from "react";
import { CheckCircle2, Copy, Plus, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { api, Job, ScorecardDimension } from "@/lib/api";

interface Props {
  job: Job;
  onUpdated: (job: Job) => void;
}

export default function JobScorecardPanel({ job, onUpdated }: Props) {
  const [jdContent, setJdContent] = useState(job.jd_content);
  const [scorecard, setScorecard] = useState<ScorecardDimension[]>(job.scorecard_json || []);
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setJdContent(job.jd_content);
    setScorecard(job.scorecard_json || []);
    setMessage(null);
    setError(null);
  }, [job.id, job.jd_content, job.scorecard_json]);

  const totalWeight = scorecard.reduce((acc, d) => acc + Number(d.weight || 0), 0);

  const handleCopyJd = async () => {
    await navigator.clipboard.writeText(jdContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDimensionChange = (idx: number, field: keyof ScorecardDimension, value: string | number) => {
    const next = [...scorecard];
    next[idx] = { ...next[idx], [field]: value };
    setScorecard(next);
  };

  const handleAddDimension = () => {
    setScorecard([
      ...scorecard,
      {
        name: "新考察维度",
        weight: 10,
        description: "请填写该维度的考察重点",
        high_anchor: "高分表现特征",
        medium_anchor: "中分表现特征",
        low_anchor: "低分风险特征",
      },
    ]);
  };

  const handleRemoveDimension = (idx: number) => {
    setScorecard(scorecard.filter((_, i) => i !== idx));
  };

  const handleRebalanceWeights = () => {
    if (scorecard.length === 0) return;
    const base = Math.floor(100 / scorecard.length);
    const remainder = 100 - base * scorecard.length;
    setScorecard(
      scorecard.map((d, i) => ({
        ...d,
        weight: base + (i === 0 ? remainder : 0),
      }))
    );
  };

  const handleSave = async (activate = false) => {
    setError(null);
    setMessage(null);
    if (scorecard.length === 0) {
      setError("请至少保留 1 个评估指标维度");
      return;
    }
    if (totalWeight !== 100) {
      setError(`评分卡权重总和必须等于 100%，当前为 ${totalWeight}%`);
      return;
    }

    let reevaluatePending = false;
    if (job.status === "active" && job.candidate_count > 0) {
      reevaluatePending = window.confirm(
        "该岗位已启用且存在候选人，是否对「待筛选」状态的候选人按新评分卡重新评估？"
      );
    }

    setSaving(true);
    try {
      const updated = await api.updateJob(job.id, {
        jd_content: jdContent,
        scorecard_json: scorecard,
        status: activate ? "active" : job.status,
        reevaluate_pending: reevaluatePending,
      });
      onUpdated(updated);
      setMessage(activate ? "岗位已确认并启用，评分卡正式生效！" : "JD 与评分卡保存成功！");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerate = async () => {
    setRegenerating(true);
    setError(null);
    try {
      const updated = await api.regenerateJob(job.id);
      onUpdated(updated);
      setMessage("已重新生成 JD 与评分卡草稿（版本号 +1）");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setRegenerating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold text-slate-900">{job.title}</h2>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                job.status === "active"
                  ? "bg-emerald-50 text-emerald-700"
                  : "bg-amber-50 text-amber-700"
              }`}
            >
              {job.status === "active" ? "已启用" : "草稿"}
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
              评分卡 v{job.scorecard_version}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {job.department || "通用部门"} · {job.experience_req} · {job.education_req || "学历不限"} ·{" "}
            {job.location || "地点不限"} · {job.salary_range || "薪资面议"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleRegenerate}
            disabled={regenerating}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${regenerating ? "animate-spin" : ""}`} />
            AI 重新生成
          </button>
          <button
            onClick={() => handleSave(false)}
            disabled={saving}
            className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-sm font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
          >
            保存修改
          </button>
          {job.status !== "active" && (
            <button
              onClick={() => handleSave(true)}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              确认并启用岗位
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-700">
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* JD Editor */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600" />
              <h3 className="font-semibold text-slate-800">结构化职位描述 (JD)</h3>
            </div>
            <button
              onClick={handleCopyJd}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              <Copy className="h-3.5 w-3.5" />
              {copied ? "已复制" : "一键复制 JD"}
            </button>
          </div>
          <textarea
            value={jdContent}
            onChange={(e) => setJdContent(e.target.value)}
            rows={18}
            className="w-full rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm leading-relaxed text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
          />
        </div>

        {/* Scorecard Editor */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h3 className="font-semibold text-slate-800">岗位评估评分卡 (Scorecard)</h3>
              <p className="text-xs text-slate-500">
                当前总权重：
                <span className={totalWeight === 100 ? "font-semibold text-emerald-600" : "font-semibold text-rose-600"}>
                  {totalWeight}%
                </span>
                （需等于 100%）
              </p>
            </div>
            <div className="flex items-center gap-2">
              {totalWeight !== 100 && scorecard.length > 0 && (
                <button
                  type="button"
                  onClick={handleRebalanceWeights}
                  className="rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700 hover:bg-amber-100"
                >
                  均分权重至 100%
                </button>
              )}
              <button
                type="button"
                onClick={handleAddDimension}
                className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
              >
                <Plus className="h-3.5 w-3.5" />
                新增指标
              </button>
            </div>
          </div>

          <div className="max-h-[460px] space-y-3 overflow-y-auto pr-1">
            {scorecard.map((dim, idx) => (
              <div key={idx} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-2">
                <div className="flex items-center gap-2">
                  <input
                    value={dim.name}
                    onChange={(e) => handleDimensionChange(idx, "name", e.target.value)}
                    className="flex-1 rounded border border-slate-200 bg-white px-2.5 py-1 text-sm font-medium text-slate-800"
                    placeholder="维度名称"
                  />
                  <div className="flex items-center gap-1">
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={dim.weight}
                      onChange={(e) => handleDimensionChange(idx, "weight", Number(e.target.value))}
                      className="w-16 rounded border border-slate-200 bg-white px-2 py-1 text-right text-sm font-semibold text-indigo-700"
                    />
                    <span className="text-xs text-slate-500">%</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRemoveDimension(idx)}
                    className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50/70 px-2 py-1 text-xs font-medium text-rose-600 hover:bg-rose-100"
                    title="删除该指标"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    删除
                  </button>
                </div>
                <input
                  value={dim.description}
                  onChange={(e) => handleDimensionChange(idx, "description", e.target.value)}
                  className="w-full rounded border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-600"
                  placeholder="考察说明"
                />
                <div className="grid grid-cols-1 gap-1.5 text-xs">
                  <input
                    value={dim.high_anchor}
                    onChange={(e) => handleDimensionChange(idx, "high_anchor", e.target.value)}
                    className="rounded border border-emerald-200 bg-emerald-50/40 px-2 py-1 text-slate-700"
                    placeholder="高分锚点"
                  />
                  <input
                    value={dim.medium_anchor}
                    onChange={(e) => handleDimensionChange(idx, "medium_anchor", e.target.value)}
                    className="rounded border border-amber-200 bg-amber-50/40 px-2 py-1 text-slate-700"
                    placeholder="中分锚点"
                  />
                  <input
                    value={dim.low_anchor}
                    onChange={(e) => handleDimensionChange(idx, "low_anchor", e.target.value)}
                    className="rounded border border-rose-200 bg-rose-50/40 px-2 py-1 text-slate-700"
                    placeholder="低分锚点"
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
