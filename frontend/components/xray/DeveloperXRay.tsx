"use client";

import dynamic from "next/dynamic";
import { Cpu, DollarSign, Radio, RotateCcw, ShieldCheck, X, Zap } from "lucide-react";
import { useKutumbStore } from "@/lib/store";
import { StageDemoBar } from "@/components/shell/StageDemoBar";
import { ActivityLog } from "@/components/shell/ActivityLog";
import { CognitiveChart } from "@/components/engineer/CognitiveChart";
import { AgentGrid } from "@/components/engineer/AgentGrid";

const KnowledgeGraph = dynamic(() => import("@/components/engineer/KnowledgeGraph"), {
  ssr: false,
  loading: () => (
    <div className="glass-card flex h-[390px] items-center justify-center rounded-2xl text-xs text-slate-400">
      Loading Living Family Knowledge Graph...
    </div>
  ),
});

export function DeveloperXRay() {
  const xrayMode = useKutumbStore((s) => s.xrayMode);
  const setXrayMode = useKutumbStore((s) => s.setXrayMode);
  const sseConnected = useKutumbStore((s) => s.sseConnected);
  const resetDemo = useKutumbStore((s) => s.resetDemo);
  const ragEval = useKutumbStore((s) => s.ragEval);
  const modelHealth = useKutumbStore((s) => s.modelHealth);
  const events = useKutumbStore((s) => s.events);

  if (!xrayMode) return null;

  const recentToolsText = events
    .slice(-12)
    .map((e) => `${e.tool_used} ${e.agent_name}`.toLowerCase())
    .join(" ");

  return (
    <div
      data-testid="developer-xray-overlay"
      className="fixed inset-0 z-50 overflow-y-auto bg-[#090D16]/98 text-slate-100 backdrop-blur-md"
    >
      {/* Top Technical Header */}
      <div className="sticky top-0 z-20 border-b border-slate-800 bg-[#090D16]/95 px-4 py-3 backdrop-blur">
        <div className="mx-auto flex max-w-[1720px] flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500 to-indigo-600 text-white">
              <Zap className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-extrabold uppercase tracking-wider text-white">
                  KutumbOS Developer X-Ray Mode
                </h2>
                <span
                  className={`flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                    sseConnected
                      ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                      : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                  }`}
                >
                  <Radio className="h-3 w-3 animate-pulse" />
                  {sseConnected ? "SSE Live" : "Reconnecting"}
                </span>
                {ragEval && (
                  <span
                    data-testid="rag-quality-pill"
                    className="rounded-full border border-violet-500/40 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-bold text-violet-200"
                  >
                    RAG {(ragEval.composite_rag_score * 100).toFixed(0)}% · Guardrail {(ragEval.guardrail_pass_rate * 100).toFixed(0)}%
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-400">
                AWS Strands + LangGraph Multi-Agent Telemetry · Vector GraphRAG · Luma Ray2 + FFmpeg Cinema · MCP &amp; A2A
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Live AWS Session Budget Guard */}
            {modelHealth && (
              <div
                data-testid="aws-cost-budget-pill"
                className="flex items-center gap-1.5 rounded-xl border border-amber-500/35 bg-amber-500/10 px-3 py-1.5 font-mono text-xs text-amber-200"
              >
                <DollarSign className="h-3.5 w-3.5 text-amber-400" />
                Session AWS: <strong>${modelHealth.session_aws_cost_usd.toFixed(3)}</strong> / ${modelHealth.budget_soft_cap_usd.toFixed(0)} soft cap
              </div>
            )}
            <button
              onClick={() => resetDemo()}
              data-testid="reset-demo-btn"
              className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Demo
            </button>
            <button
              onClick={() => setXrayMode(false)}
              data-testid="close-xray-btn"
              className="flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-1.5 text-xs font-extrabold text-slate-950 hover:bg-slate-200"
            >
              <X className="h-4 w-4" />
              Back to Family View
            </button>
          </div>
        </div>
      </div>

      {/* Main Split Inspection Workspace */}
      <div className="mx-auto max-w-[1720px] space-y-4 p-4">
        {/* Technical 4-Domino Controls */}
        <StageDemoBar />

        {/* 15+ Multimodal AWS & Hugging Face Model Matrix Pill Grid */}
        {modelHealth && (
          <section className="glass-card rounded-2xl p-4" data-testid="model-matrix-grid">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-cyan-300">
                <Cpu className="h-4 w-4" />
                Multimodal AWS &amp; Hugging Face Model Matrix ({modelHealth.models.length} Active Capabilities)
              </div>
              <span className="font-mono text-[11px] text-slate-400">
                USE_AWS={String(modelHealth.use_aws)} · HF_TOKEN={modelHealth.hf_token_configured ? "SET" : "FALLBACK"} · FFmpeg={modelHealth.ffmpeg_available ? "OK" : "OFF"}
              </span>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              {modelHealth.models.map((m) => {
                const isLive = m.status === "Connected";
                const lit = recentToolsText.includes(m.category.split(" ")[0].toLowerCase());
                return (
                  <div
                    key={m.category}
                    className={`rounded-xl border p-2.5 text-[11px] transition ${
                      lit
                        ? "border-cyan-400/70 bg-cyan-950/40 shadow-sm shadow-cyan-500/20"
                        : "border-slate-800 bg-slate-900/75"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-bold text-white truncate">{m.category}</span>
                      <span
                        className={`shrink-0 rounded-full px-1.5 py-0.5 text-[9px] font-bold ${
                          isLive
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-amber-500/20 text-amber-300"
                        }`}
                      >
                        {m.status}
                      </span>
                    </div>
                    <div className="mt-1 truncate font-mono text-[10px] text-cyan-200/90" title={m.model}>
                      {m.model}
                    </div>
                    <div className="mt-0.5 truncate text-[9.5px] text-slate-400" title={m.fallback}>
                      Fallback: {m.fallback}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* RAGAS Quality & Bedrock Guardrail Scorecard */}
        {ragEval && (
          <section
            data-testid="ragas-scorecard"
            className="glass-card grid grid-cols-2 gap-3 rounded-2xl p-4 sm:grid-cols-5"
          >
            {[
              ["Faithfulness", ragEval.faithfulness],
              ["Context Precision", ragEval.context_precision],
              ["Answer Relevancy", ragEval.answer_relevancy],
              ["Tool-Call Accuracy", ragEval.tool_call_accuracy],
              ["Guardrail Pass Rate", ragEval.guardrail_pass_rate],
            ].map(([label, val]) => (
              <div
                key={String(label)}
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2.5"
              >
                <div>
                  <div className="text-[10px] text-slate-400">{label}</div>
                  <div className="text-base font-extrabold text-emerald-300">
                    {(Number(val) * 100).toFixed(1)}%
                  </div>
                </div>
                <ShieldCheck className="h-4 w-4 text-emerald-400/70" />
              </div>
            ))}
          </section>
        )}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="space-y-4 xl:col-span-8">
            <KnowledgeGraph />
            <CognitiveChart />
            <AgentGrid />
          </div>
          <div className="xl:col-span-4">
            <ActivityLog />
          </div>
        </div>
      </div>
    </div>
  );
}
