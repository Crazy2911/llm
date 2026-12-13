"use client";

import { useState } from "react";
import { Brain, FileDown, Mic, Send, Sparkles } from "lucide-react";
import { apiPost, mediaUrl } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";

export function KathaPulsePanel() {
  const kathaHistory = useKutumbStore((s) => s.kathaHistory);
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const setPersona = useKutumbStore((s) => s.setPersona);
  const setActiveAgentModal = useKutumbStore((s) => s.setActiveAgentModal);

  const [title, setTitle] = useState("Evening Monsoon Memory");
  const [transcript, setTranscript] = useState(
    "Um... wait, we walked down to that Krishna river boat, yes that wooden boat with the yellow lamp. Tell little Ravi, um I mean Aarav, about that bright evening near the bridge."
  );
  const [language, setLanguage] = useState("en-IN");
  const [busy, setBusy] = useState(false);
  const [lastResult, setLastResult] = useState<any>(null);

  const submitStory = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/kathapulse/session", {
        title,
        transcript,
        language,
        month: 6,
      });
      setLastResult(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const triggerStageCliff = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/kathapulse/stage-cliff");
      setLastResult(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-3 text-xs text-amber-200">
        <strong>Clinical Safety Guardrail:</strong> {kathaHistory.disclaimer} Pure deterministic Python/NumPy biomarkers (Pause Ratio, Pre-Noun Latency, MATTR, Pronoun/Noun, Symbolic RQA) — never LLM-guessed.
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Story title"
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-violet-500 md:col-span-2"
        />
        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none"
        >
          <option value="en-IN">English (India)</option>
          <option value="hi-IN">Hindi (हिन्दी)</option>
          <option value="te-IN">Telugu (తెలుగు)</option>
        </select>
      </div>

      <textarea
        value={transcript}
        onChange={(e) => setTranscript(e.target.value)}
        rows={4}
        className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-slate-200 outline-none focus:border-violet-500"
      />

      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={submitStory}
          disabled={busy}
          className="flex items-center gap-1.5 rounded-lg bg-violet-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-violet-500 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          {busy ? "Analyzing..." : "Analyze Story & Generate Storybook"}
        </button>
        <button
          onClick={triggerStageCliff}
          disabled={busy}
          data-testid="simulate-14day-drift-btn"
          className="flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/20 px-3.5 py-2 text-xs font-bold text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Simulate 14-Day Speech Drift
        </button>
        <a
          href={mediaUrl("/api/kathapulse/brief.pdf")}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
        >
          <FileDown className="h-3.5 w-3.5" />
          Download Neurologist Brief PDF
        </a>
        <button
          onClick={() => {
            setActiveAgentModal(null);
            setPersona("amma");
          }}
          className="flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25"
        >
          <Mic className="h-3.5 w-3.5" />
          Open Amma&apos;s Live Phone
        </button>
      </div>

      {lastResult?.assessment && (
        <div className="rounded-xl border border-violet-500/40 bg-slate-900/80 p-3.5 space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 font-bold text-white">
              <Brain className="h-4 w-4 text-violet-400" />
              Latest Assessment: {lastResult.assessment.title}
            </span>
            <span
              className={`rounded-md px-2 py-0.5 font-bold ${
                lastResult.assessment.triage === "RED"
                  ? "bg-rose-500 text-white"
                  : lastResult.assessment.triage === "AMBER"
                  ? "bg-amber-500 text-slate-950"
                  : "bg-emerald-500 text-slate-950"
              }`}
            >
              Z = {Number(lastResult.assessment.z_composite).toFixed(2)}σ ({lastResult.assessment.triage})
            </span>
          </div>
          {lastResult.assessment.clinical_status_label && (
            <div
              className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold ${
                lastResult.assessment.triage === "RED"
                  ? "border-rose-500/40 bg-rose-950/35 text-rose-200"
                  : lastResult.assessment.triage === "AMBER"
                  ? "border-amber-500/40 bg-amber-950/35 text-amber-200"
                  : "border-emerald-500/40 bg-emerald-950/35 text-emerald-200"
              }`}
            >
              {lastResult.assessment.clinical_status_label}
              {lastResult.assessment.metrics?.words_per_minute
                ? ` · ${lastResult.assessment.metrics.words_per_minute} WPM`
                : ""}
            </div>
          )}
          {lastResult.assessment.contradictions?.map((c: any, idx: number) => (
            <div key={idx} className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-2 text-rose-200">
              <strong>Graph Contradiction:</strong> {c.detail}
            </div>
          ))}
          {lastResult.assessment.verbatim_repeats?.map((r: any, idx: number) => (
            <div key={idx} className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-2 text-amber-200">
              <strong>48h Verbatim Repetition:</strong> {r.detail}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
