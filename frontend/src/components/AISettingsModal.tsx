"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Cpu, PlugZap, Save, X } from "lucide-react";
import { api } from "@/lib/api";

interface Props {
  onClose: () => void;
  onSaved: () => void;
}

export default function AISettingsModal({ onClose, onSaved }: Props) {
  const [provider, setProvider] = useState<"mock" | "deepseek" | "openai">("deepseek");
  const [deepseekKey, setDeepseekKey] = useState("");
  const [maskedKey, setMaskedKey] = useState("");
  const [deepseekModel, setDeepseekModel] = useState("deepseek-chat");
  const [deepseekBaseUrl, setDeepseekBaseUrl] = useState("https://api.deepseek.com/v1");
  const [openaiKey, setOpenaiKey] = useState("");
  const [openaiModel, setOpenaiModel] = useState("gpt-4o-mini");
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState("https://api.openai.com/v1");

  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api
      .getAISettings()
      .then((s) => {
        setProvider(s.ai_provider);
        setDeepseekModel(s.deepseek_model || "deepseek-chat");
        setDeepseekBaseUrl(s.deepseek_base_url || "https://api.deepseek.com/v1");
        setMaskedKey(s.masked_deepseek_key || "");
        setOpenaiModel(s.openai_model || "gpt-4o-mini");
        setOpenaiBaseUrl(s.openai_base_url || "https://api.openai.com/v1");
      })
      .catch(() => {});
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    setErr(null);
    try {
      const res = await api.updateAISettings({
        ai_provider: provider,
        deepseek_api_key: deepseekKey || undefined,
        deepseek_base_url: deepseekBaseUrl,
        deepseek_model: deepseekModel,
        openai_api_key: openaiKey || undefined,
        openai_base_url: openaiBaseUrl,
        openai_model: openaiModel,
      });
      setMaskedKey(res.masked_deepseek_key || "");
      setDeepseekKey("");
      setMsg("模型配置已保存并生效！");
      onSaved();
    } catch (error: any) {
      setErr(error.message);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setMsg(null);
    setErr(null);
    try {
      // Save current selection first if key was typed
      if (deepseekKey || openaiKey) {
        await api.updateAISettings({
          ai_provider: provider,
          deepseek_api_key: deepseekKey || undefined,
          deepseek_base_url: deepseekBaseUrl,
          deepseek_model: deepseekModel,
          openai_api_key: openaiKey || undefined,
          openai_base_url: openaiBaseUrl,
          openai_model: openaiModel,
        });
      }
      const res = await api.testAIConnection();
      setMsg(res.message || `连接成功！模型 ${res.model} 回复：${res.reply}`);
    } catch (error: any) {
      setErr(error.message);
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
      <form
        onSubmit={handleSave}
        className="w-full max-w-lg space-y-4 rounded-xl bg-white p-6 shadow-xl"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-indigo-600" />
            <h3 className="text-base font-bold text-slate-900">AI 大模型接入配置</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {err && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {err}
          </div>
        )}
        {msg && (
          <div className="flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{msg}</span>
          </div>
        )}

        <div>
          <label className="text-xs font-medium text-slate-600">当前启用引擎</label>
          <div className="mt-1.5 grid grid-cols-3 gap-2">
            {[
              { id: "deepseek", label: "DeepSeek" },
              { id: "openai", label: "OpenAI 兼容" },
              { id: "mock", label: "内置演示引擎" },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setProvider(item.id as any)}
                className={`rounded-lg border px-3 py-2 text-xs font-medium transition ${
                  provider === item.id
                    ? "border-indigo-600 bg-indigo-50 text-indigo-700"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        {provider === "deepseek" && (
          <div className="space-y-3 rounded-lg border border-indigo-100 bg-indigo-50/30 p-3.5">
            <div>
              <label className="text-xs font-medium text-slate-700">
                DeepSeek API Key {maskedKey && <span className="text-emerald-600">（已配置：{maskedKey}）</span>}
              </label>
              <input
                type="password"
                value={deepseekKey}
                onChange={(e) => setDeepseekKey(e.target.value)}
                placeholder={maskedKey ? "留空则保留当前已保存的 Key" : "sk-..."}
                className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-xs font-medium text-slate-700">模型选择</label>
                <select
                  value={deepseekModel}
                  onChange={(e) => setDeepseekModel(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs"
                >
                  <option value="deepseek-chat">deepseek-chat (V3)</option>
                  <option value="deepseek-reasoner">deepseek-reasoner (R1)</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">API Base URL</label>
                <input
                  value={deepseekBaseUrl}
                  onChange={(e) => setDeepseekBaseUrl(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs"
                />
              </div>
            </div>
          </div>
        )}

        {provider === "openai" && (
          <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-3.5">
            <div>
              <label className="text-xs font-medium text-slate-700">API Key</label>
              <input
                type="password"
                value={openaiKey}
                onChange={(e) => setOpenaiKey(e.target.value)}
                placeholder="sk-..."
                className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-xs font-medium text-slate-700">模型名称</label>
                <input
                  value={openaiModel}
                  onChange={(e) => setOpenaiModel(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-700">Base URL</label>
                <input
                  value={openaiBaseUrl}
                  onChange={(e) => setOpenaiBaseUrl(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs"
                />
              </div>
            </div>
          </div>
        )}

        {provider === "mock" && (
          <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
            内置演示引擎无需任何外部 API Key，适合快速体验全链路功能；切换为 DeepSeek 并填入 Key 后即可获得真实大模型分析能力。
          </p>
        )}

        <div className="flex items-center justify-between pt-2">
          <button
            type="button"
            onClick={handleTest}
            disabled={testing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <PlugZap className="h-3.5 w-3.5" />
            {testing ? "测试中..." : "测试连通性"}
          </button>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-200 px-4 py-2 text-xs text-slate-600"
            >
              关闭
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? "保存中..." : "保存配置"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
