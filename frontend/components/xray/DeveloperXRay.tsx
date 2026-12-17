"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import {
  Activity,
  Clock,
  Cpu,
  Radio,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import { apiGet, apiPost, apiPostForm } from "@/lib/api";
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
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const ragEval = useKutumbStore((s) => s.ragEval);
  const modelHealth = useKutumbStore((s) => s.modelHealth);
  const events = useKutumbStore((s) => s.events);
  const familyOverview = useKutumbStore((s) => s.familyOverview);
  const isDemo = familyOverview?.is_demo !== false;

  const [simBusy, setSimBusy] = useState<string | null>(null);
  const [scamTelemetry, setScamTelemetry] = useState<any>(null);

  useEffect(() => {
    if (!xrayMode) return;
    apiGet<{ result: any }>("/api/kavach/latest")
      .then((r) => setScamTelemetry(r.result))
      .catch(() => {});
  }, [xrayMode, events.length]);

  if (!xrayMode) return null;

  const recentToolsText = events
    .slice(-12)
    .map((e) => `${e.tool_used} ${e.agent_name}`.toLowerCase())
    .join(" ");

  const handoffEvents = events
    .filter(
      (e) =>
        Boolean(e.target_agent) ||
        e.tool_used.includes("➔") ||
        e.tool_used.includes("->") ||
        e.detail.includes("➔")
    )
    .slice(-8)
    .reverse();
  const displayHandoffs = handoffEvents.length > 0 ? handoffEvents : events.slice(-6).reverse();

  const triggerPickupDelay = async () => {
    setSimBusy("delay");
    try {
      await apiPost("/api/careops/checkin", {
        actor: "School Van #4 (Aarav)",
        message: "Aarav school pickup van stuck in Outer Ring Road traffic",
        delay_minutes: 22,
      });
      await refreshAll();
    } finally {
      setSimBusy(null);
    }
  };

  const triggerScamSimulation = async () => {
    setSimBusy("scam");
    try {
      const fd = new FormData();
      fd.append("use_sample", "true");
      const res = await apiPostForm<any>("/api/kavach/analyze", fd);
      setScamTelemetry(res);
      await refreshAll();
    } finally {
      setSimBusy(null);
    }
  };

  const triggerSpeechDrift = async () => {
    setSimBusy("drift");
    try {
      await apiPost("/api/kathapulse/stage-cliff");
      await refreshAll();
    } finally {
      setSimBusy(null);
    }
  };

  return (
    <div
      data-testid="developer-xray-overlay"
      className="fixed inset-0 z-50 overflow-y-auto bg-[#090D16]/98 text-slate-100 backdrop-blur-md"
    >
      {/* Top Technical Header */}
      <div className="sticky top-0 z-20 border-b border-slate-800 bg-[#090D16]/95 px-4 py-3 backdrop-blur">
        <div className="mx-auto flex max-w-[1720px] flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500 to-cyan-600 text-white">
              <Zap className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-extrabold uppercase tracking-wider text-white">
                  Demo &amp; X-Ray Controls
                </h2>
                <span className="rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold text-emerald-300">
                  $0/mo Free-Frontier Stack
                </span>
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
                Gemini 4 Hydrogen · Gemini-Embedding-001 · Groq Whisper &amp; Llama 3.3 · Cloudflare FLUX · Edge-TTS · Supabase pgvector · Resend
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isDemo && (
              <button
                onClick={() => resetDemo()}
                data-testid="reset-demo-btn"
                className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Demo
              </button>
            )}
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
        {/* Stage Demo Triggers & Quick Simulators (Demo Accounts Only) */}
        {isDemo ? (
          <>
            <StageDemoBar />

            <section
              data-testid="xray-quick-simulators"
              className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-amber-300">
                  Quick Demo Triggers:
                </span>
                <button
                  type="button"
                  onClick={triggerPickupDelay}
                  disabled={simBusy !== null}
                  data-testid="xray-sim-pickup-delay"
                  className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-amber-500 disabled:opacity-50"
                >
                  <Clock className="h-3.5 w-3.5" />
                  {simBusy === "delay" ? "Simulating..." : "Simulate Pickup Delay"}
                </button>
                <button
                  type="button"
                  onClick={triggerScamSimulation}
                  disabled={simBusy !== null}
                  data-testid="xray-sim-scam-call"
                  className="flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
                >
                  <ShieldAlert className="h-3.5 w-3.5" />
                  {simBusy === "scam" ? "Scanning..." : "Simulate Scam Call"}
                </button>
                <button
                  type="button"
                  onClick={triggerSpeechDrift}
                  disabled={simBusy !== null}
                  data-testid="xray-sim-speech-drift"
                  className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-indigo-500 disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {simBusy === "drift" ? "Running..." : "Simulate 14-Day Speech Drift"}
                </button>
              </div>

              {/* Acoustic DSP Telemetry (moved cleanly out of consumer Health & Safety tab) */}
              {scamTelemetry && (
                <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/80 px-3 py-2 text-[11px]">
                  <span className="flex items-center gap-1 font-bold text-cyan-300">
                    <Activity className="h-3.5 w-3.5" />
                    Acoustic DSP:
                  </span>
                  <span>
                    Spoof: <strong className="text-rose-300">{scamTelemetry.synthetic_voice_probability}%</strong>
                  </span>
                  <span>
                    HF Vocoder Ratio:{" "}
                    <strong className="text-cyan-300">{scamTelemetry.acoustic_features?.hf_artifact_ratio ?? "—"}</strong>
                  </span>
                  <span>
                    Pitch Jitter:{" "}
                    <strong className="text-violet-300">{scamTelemetry.acoustic_features?.pitch_jitter_pct ?? "—"}%</strong>
                  </span>
                  <span>
                    Flatness:{" "}
                    <strong className="text-amber-300">{scamTelemetry.acoustic_features?.spectral_flatness ?? "—"}</strong>
                  </span>
                </div>
              )}
            </section>
          </>
        ) : (
          <section
            data-testid="xray-live-family-banner"
            className="glass-card flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3"
          >
            <div className="flex items-center gap-2.5 text-xs text-emerald-200">
              <Radio className="h-4 w-4 animate-pulse text-emerald-400" />
              <span>
                <strong>Live Family Telemetry</strong> — Tenant-isolated Multi-Agent Pipeline &amp; Internal A2A
                Handoffs active for{" "}
                <strong className="text-white">{familyOverview?.family_name || "Your Family"}</strong> (Demo
                triggers hidden).
              </span>
            </div>
            <span className="rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[10px] font-bold text-emerald-300">
              ISOLATED TENANT STREAM
            </span>
          </section>
        )}

        {/* Live Internal Agent-to-Agent Communication Timeline */}
        <section data-testid="xray-a2a-handoffs" className="glass-card rounded-2xl p-4">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
              <Zap className="h-4 w-4" />
              Live Internal Agent-to-Agent Communication ({displayHandoffs.length} Recent Handoffs)
            </div>
            <span className="text-[11px] text-slate-400">
              All 12+ agents cross-communicate over EventBus, SQLite &amp; Knowledge Graph
            </span>
          </div>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {[
              ["DischargeShield", "DoseGuard"],
              ["DoctorScribe", "DoseGuard"],
              ["DoseGuard", "ElderVoice"],
              ["LabPulse", "CareOps"],
              ["BillAudit", "KutumbVault"],
              ["KutumbVault", "BillAudit"],
              ["SarkariHaq", "KutumbVault"],
              ["CareOps", "DoseGuard"],
              ["VisionGuard", "CareOps"],
              ["KavachScam", "AmmaKiosk"],
              ["KathaPulse", "AaravCinema"],
              ["SmritiGuard", "CareOps"],
              ["StudyBuddy", "AaravTablet"],
              ["VayuDisaster", "ElderVoice"],
              ["EmergencyICE", "KutumbVault"],
            ].map(([src, dst]) => {
              const active = events.some(
                (e) =>
                  (e.agent_name.toLowerCase().includes(src.toLowerCase()) &&
                    ((e.target_agent || "").toLowerCase().includes(dst.toLowerCase()) ||
                      e.tool_used.toLowerCase().includes(dst.toLowerCase()))) ||
                  e.tool_used.toLowerCase().includes(`${src.toLowerCase()} ➔ ${dst.toLowerCase()}`)
              );
              return (
                <span
                  key={`${src}-${dst}`}
                  className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold transition ${
                    active
                      ? "border-emerald-400/70 bg-emerald-500/20 text-emerald-200 shadow-xs"
                      : "border-slate-800 bg-slate-900/70 text-slate-400"
                  }`}
                >
                  {src} ➔ {dst}
                </span>
              );
            })}
          </div>
          {displayHandoffs.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs text-slate-400">
              Upload a prescription, hospital bill, lab report, or speak to trigger live inter-agent communication.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              {displayHandoffs.map((evt) => (
                <div
                  key={evt.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/80 px-3 py-2.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="font-bold text-cyan-300">
                      {evt.agent_name}
                      {evt.target_agent ? ` ➔ ${evt.target_agent}` : ""}
                    </span>
                    <span className="rounded-full bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-amber-300">
                      {evt.tool_used}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-slate-200">{evt.detail}</p>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 font-mono text-[10px] text-slate-400">
                    {evt.model_tier && <span>tier={evt.model_tier}</span>}
                    {typeof evt.latency_ms === "number" && evt.latency_ms > 0 && (
                      <span>{evt.latency_ms.toFixed(0)}ms</span>
                    )}
                    {evt.trace_id && <span>trace={evt.trace_id.slice(0, 10)}</span>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Free-Frontier ($0/month) Model & Cloud Matrix */}
        {modelHealth && (
          <section className="glass-card rounded-2xl p-4" data-testid="model-matrix-grid">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-cyan-300">
                <Cpu className="h-4 w-4" />
                $0/Month Free-Frontier Model &amp; Cloud Matrix ({modelHealth.models.length} Capabilities)
              </div>
              <span className="font-mono text-[11px] text-slate-400">
                GEMINI={(modelHealth as any).gemini_configured ? "LIVE" : "FALLBACK"} · GROQ=
                {(modelHealth as any).groq_configured ? "LIVE" : "FALLBACK"} · SUPABASE=
                {(modelHealth as any).supabase_configured ? "LIVE" : "IN-MEM"} · FFmpeg=
                {modelHealth.ffmpeg_available ? "OK" : "OFF"}
              </span>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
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

        {/* RAGAS Quality & Guardrail Scorecard */}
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
