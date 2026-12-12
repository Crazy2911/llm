"use client";

import {
  Brain,
  Camera,
  CloudSun,
  FileCheck2,
  Landmark,
  Lock,
  ShieldAlert,
  UtensilsCrossed,
} from "lucide-react";
import { AgentModalKey, useKutumbStore } from "@/lib/store";

const AGENTS: Array<{
  key: Exclude<AgentModalKey, null>;
  name: string;
  role: string;
  tech: string;
  icon: any;
  accent: string;
}> = [
  {
    key: "maskvault",
    name: "1. MaskVault",
    role: "Zero-Leak Privacy Firewall",
    tech: "Presidio + Indian PII + Image Redactor",
    icon: Lock,
    accent: "text-emerald-400 bg-emerald-500/15 border-emerald-500/30",
  },
  {
    key: "kathapulse",
    name: "2. KathaPulse",
    role: "Voice, Storybook & Cognitive Engine",
    tech: "Z-Score + RQA + Stability AI / SVG",
    icon: Brain,
    accent: "text-violet-400 bg-violet-500/15 border-violet-500/30",
  },
  {
    key: "dischargeshield",
    name: "3. DischargeShield",
    role: "Discharge & Pill-Strip Auditor",
    tech: "Textract/OCR + openFDA Salt Dedupe",
    icon: FileCheck2,
    accent: "text-amber-400 bg-amber-500/15 border-amber-500/30",
  },
  {
    key: "kavachscam",
    name: "4. KavachScam",
    role: "Deepfake & Digital Arrest Shield",
    tech: "Acoustic Spoof + Social Eng NLP",
    icon: ShieldAlert,
    accent: "text-rose-400 bg-rose-500/15 border-rose-500/30",
  },
  {
    key: "visionguard",
    name: "5. VisionGuard & KidsFit",
    role: "In-Browser Fall & Posture AI",
    tech: "MediaPipe Pose 33-pt WASM (30 FPS)",
    icon: Camera,
    accent: "text-cyan-400 bg-cyan-500/15 border-cyan-500/30",
  },
  {
    key: "vayudisaster",
    name: "6. VayuDisaster",
    role: "Weather, AQI & UN GDACS Guard",
    tech: "Open-Meteo + GDACS + Graph Risk",
    icon: CloudSun,
    accent: "text-sky-400 bg-sky-500/15 border-sky-500/30",
  },
  {
    key: "sarkarihaq",
    name: "7. SarkariHaq & BillAudit",
    role: "Govt Schemes & Hospital Bill Check",
    tech: "PM-JAY 70+ RAG + Overcharge Audit",
    icon: Landmark,
    accent: "text-teal-400 bg-teal-500/15 border-teal-500/30",
  },
  {
    key: "careops",
    name: "8. CareOps & Kitchen",
    role: "Caregiver Audit + Dual-Gen Meals",
    tech: "Neighbor Handoff + Allergy Diet AI",
    icon: UtensilsCrossed,
    accent: "text-orange-400 bg-orange-500/15 border-orange-500/30",
  },
];

export function AgentGrid() {
  const setActiveAgentModal = useKutumbStore((s) => s.setActiveAgentModal);
  const events = useKutumbStore((s) => s.events);

  const latestByAgent = (key: string) => {
    const matchName: Record<string, string[]> = {
      maskvault: ["MaskVault"],
      kathapulse: ["KathaPulse"],
      dischargeshield: ["DischargeShield"],
      kavachscam: ["KavachScam"],
      visionguard: ["VisionGuard"],
      vayudisaster: ["VayuDisaster"],
      sarkarihaq: ["SarkariHaq"],
      careops: ["CareOps"],
    };
    const names = matchName[key] || [];
    for (let i = events.length - 1; i >= 0; i--) {
      if (names.includes(events[i].agent_name)) return events[i];
    }
    return null;
  };

  return (
    <section>
      <div className="mb-2.5 flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
          8 Autonomous Agents — Click Any Card to Open Interactive Workbench
        </h2>
        <span className="text-[11px] text-slate-400">Unified over 1 Living Knowledge Graph</span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {AGENTS.map((a) => {
          const Icon = a.icon;
          const lastEvt = latestByAgent(a.key);
          const statusColor =
            lastEvt?.severity === "RED"
              ? "bg-rose-500"
              : lastEvt?.severity === "AMBER"
              ? "bg-amber-400"
              : "bg-emerald-400";
          return (
            <button
              key={a.key}
              data-testid={`agent-card-${a.key}`}
              onClick={() => setActiveAgentModal(a.key)}
              className="glass-card glass-card-hover flex flex-col justify-between rounded-2xl p-3.5 text-left"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className={`rounded-xl border p-2 ${a.accent}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                  <span className="flex items-center gap-1.5 text-[10px] font-semibold uppercase text-slate-300">
                    <span className={`h-2 w-2 rounded-full ${statusColor}`} />
                    {lastEvt?.severity || "READY"}
                  </span>
                </div>
                <h3 className="mt-2.5 text-sm font-bold text-white">{a.name}</h3>
                <p className="text-xs text-slate-300">{a.role}</p>
                <p className="mt-1 font-mono text-[10px] text-slate-400">{a.tech}</p>
              </div>
              <div className="mt-3 border-t border-slate-800/80 pt-2 text-[11px] text-slate-300 line-clamp-2">
                {lastEvt ? lastEvt.detail : "Standing by — click to inspect or run live tool."}
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
