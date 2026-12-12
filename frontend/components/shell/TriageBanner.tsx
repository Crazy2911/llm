"use client";

import { AlertTriangle, BellOff, BellRing, CheckCircle2, FileText, ShieldAlert } from "lucide-react";
import { mediaUrl } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";

export function TriageBanner() {
  const triage = useKutumbStore((s) => s.triage);
  const alerts = useKutumbStore((s) => s.alerts);
  const toggleFocusMode = useKutumbStore((s) => s.toggleFocusMode);

  const palette =
    triage.level === "RED"
      ? {
          wrap: "border-rose-500/60 bg-gradient-to-r from-rose-950/80 via-red-950/60 to-slate-900/90",
          pill: "bg-rose-500 text-white",
          icon: ShieldAlert,
          text: "text-rose-200",
        }
      : triage.level === "AMBER"
      ? {
          wrap: "border-amber-500/50 bg-gradient-to-r from-amber-950/70 via-slate-900/80 to-slate-900/90",
          pill: "bg-amber-500 text-slate-950",
          icon: AlertTriangle,
          text: "text-amber-200",
        }
      : {
          wrap: "border-emerald-500/40 bg-gradient-to-r from-emerald-950/60 via-slate-900/80 to-slate-900/90",
          pill: "bg-emerald-500 text-slate-950",
          icon: CheckCircle2,
          text: "text-emerald-200",
        };

  const Icon = palette.icon;
  const latestBriefAlert = alerts.find((a) => a.action_url);

  return (
    <div className={`rounded-2xl border p-4 shadow-lg transition-all ${palette.wrap}`} data-testid="triage-banner">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${palette.pill}`}>
            <Icon className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-md px-2 py-0.5 text-xs font-extrabold uppercase tracking-wider ${palette.pill}`}>
                TIER: {triage.level}
              </span>
              <span className="font-mono text-xs text-slate-300">
                Compound Risk: {(triage.compound_risk_score * 100).toFixed(0)}%
              </span>
              <span className="text-xs text-slate-400">•</span>
              <span className="text-xs text-slate-300">
                Active Red: <strong className="text-rose-300">{triage.active_red_count}</strong> | Suppressed Amber:{" "}
                <strong className="text-amber-300">{triage.suppressed_amber_count}</strong>
              </span>
            </div>
            <p className={`mt-1 text-sm font-semibold ${palette.text}`}>{triage.headline}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {latestBriefAlert?.action_url && (
            <a
              href={mediaUrl(latestBriefAlert.action_url)}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 rounded-lg border border-cyan-400/50 bg-cyan-500/20 px-3 py-1.5 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/30"
            >
              <FileText className="h-3.5 w-3.5" />
              Open Clinical Brief PDF
            </a>
          )}
          <button
            onClick={() => toggleFocusMode()}
            className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
              triage.focus_mode
                ? "border-indigo-400/40 bg-indigo-500/20 text-indigo-200 hover:bg-indigo-500/30"
                : "border-slate-700 bg-slate-800/80 text-slate-300 hover:bg-slate-700"
            }`}
          >
            {triage.focus_mode ? <BellOff className="h-3.5 w-3.5" /> : <BellRing className="h-3.5 w-3.5" />}
            {triage.focus_mode ? "Focus Mode ON (Zero-Noise)" : "Focus Mode OFF"}
          </button>
        </div>
      </div>
    </div>
  );
}
