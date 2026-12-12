"use client";

import { Activity, AlertOctagon, Flame, Loader2, ShieldAlert, Zap } from "lucide-react";
import { useKutumbStore } from "@/lib/store";

const DOMINOES = [
  {
    num: 1 as const,
    title: "Domino 1: Life-Safety Chain",
    sub: "MaskVault → Duplicate Furosemide → 41.2°C Heat → Amma Call",
    icon: Flame,
    accent: "from-amber-500/20 to-rose-500/20 border-amber-500/40 hover:border-amber-400 text-amber-200",
  },
  {
    num: 2 as const,
    title: "Domino 2: Cognitive Cliff",
    sub: "Month 1→6 Z-Score >2.2σ + Red Graph Edge + Storybook & Brief",
    icon: Activity,
    accent: "from-violet-500/20 to-fuchsia-500/20 border-violet-500/40 hover:border-violet-400 text-violet-200",
  },
  {
    num: 3 as const,
    title: "Domino 3: Deepfake Scam",
    sub: "KavachScam Spoof + 'Digital Arrest ₹50k' → Block + Red Alert",
    icon: ShieldAlert,
    accent: "from-rose-500/20 to-red-600/20 border-rose-500/40 hover:border-rose-400 text-rose-200",
  },
  {
    num: 4 as const,
    title: "Domino 4: Fall + Schemes",
    sub: "VisionGuard Fall → Doctor Brief + PM-JAY 70+ & Bill Overcharge",
    icon: AlertOctagon,
    accent: "from-cyan-500/20 to-emerald-500/20 border-cyan-500/40 hover:border-cyan-400 text-cyan-200",
  },
];

export function StageDemoBar() {
  const triggerDomino = useKutumbStore((s) => s.triggerDomino);
  const runningDomino = useKutumbStore((s) => s.runningDomino);

  return (
    <section className="glass-card rounded-2xl p-3">
      <div className="mb-2 flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
          <Zap className="h-3.5 w-3.5" />
          Stage Demo Trigger Bar — 1-Click Cross-Agent Domino Pipelines
        </div>
        <span className="text-[11px] text-slate-400">
          Every button executes real LangGraph multi-agent workflows + streams live tools →
        </span>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {DOMINOES.map((d) => {
          const Icon = d.icon;
          const busy = runningDomino === d.num;
          return (
            <button
              key={d.num}
              data-testid={`domino-btn-${d.num}`}
              disabled={runningDomino !== null}
              onClick={() => triggerDomino(d.num)}
              className={`group flex items-start gap-2.5 rounded-xl border bg-gradient-to-br p-2.5 text-left transition disabled:opacity-60 ${d.accent}`}
            >
              <div className="mt-0.5 rounded-lg bg-slate-950/60 p-1.5">
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin text-white" />
                ) : (
                  <Icon className="h-4 w-4" />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-bold text-white">{d.title}</div>
                <div className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-slate-300/90">
                  {busy ? "Executing multi-agent LangGraph..." : d.sub}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
