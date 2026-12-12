"use client";

import dynamic from "next/dynamic";
import { X } from "lucide-react";
import { AgentModalKey, useKutumbStore } from "@/lib/store";
import { MaskVaultPanel } from "@/components/agents/MaskVaultPanel";
import { KathaPulsePanel } from "@/components/agents/KathaPulsePanel";
import { DischargePanel } from "@/components/agents/DischargePanel";
import { KavachPanel } from "@/components/agents/KavachPanel";
import { SarkariPanel } from "@/components/agents/SarkariPanel";
import { CareOpsKitchenPanel } from "@/components/agents/CareOpsKitchenPanel";

const VisionGuardPanel = dynamic(() => import("@/components/agents/VisionGuardPanel"), {
  ssr: false,
  loading: () => <div className="p-6 text-xs text-slate-400">Loading MediaPipe Pose Engine...</div>,
});

const VayuMapPanel = dynamic(() => import("@/components/agents/VayuMapPanel"), {
  ssr: false,
  loading: () => <div className="p-6 text-xs text-slate-400">Loading Live Leaflet Hazard Map...</div>,
});

const TITLES: Record<Exclude<AgentModalKey, null>, string> = {
  maskvault: "Agent 1 — MaskVault (Zero-Leak Privacy Firewall)",
  kathapulse: "Agent 2 — KathaPulse (Voice, Storybook & Cognitive Biomarkers)",
  dischargeshield: "Agent 3 — DischargeShield (Hospital Discharge & Pill-Strip Auditor)",
  kavachscam: "Agent 4 — KavachScam (Deepfake Voice & Digital Arrest Shield)",
  visionguard: "Agent 5 — VisionGuard & KidsFit (In-Browser MediaPipe Pose AI)",
  vayudisaster: "Agent 6 — VayuDisaster (Open-Meteo + UN GDACS Graph Hazard Map)",
  sarkarihaq: "Agent 7 — SarkariHaq & BillAudit (Govt Schemes & Hospital Bill Auditor)",
  careops: "Agent 8 — CareOps & Kitchen (Caregiver Audit + Dual-Gen Meal Planner)",
};

export function AgentDrawer() {
  const active = useKutumbStore((s) => s.activeAgentModal);
  const setActive = useKutumbStore((s) => s.setActiveAgentModal);

  if (!active) return null;

  return (
    <div
      className="fixed inset-0 z-[55] flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm text-slate-100"
      data-testid="agent-drawer"
    >
      <div className="glass-card flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-cyan-500/30">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <h3 className="text-sm font-bold text-white">{TITLES[active]}</h3>
          <button
            onClick={() => setActive(null)}
            data-testid="close-drawer-btn"
            className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">
          {active === "maskvault" && <MaskVaultPanel />}
          {active === "kathapulse" && <KathaPulsePanel />}
          {active === "dischargeshield" && <DischargePanel />}
          {active === "kavachscam" && <KavachPanel />}
          {active === "visionguard" && <VisionGuardPanel />}
          {active === "vayudisaster" && <VayuMapPanel />}
          {active === "sarkarihaq" && <SarkariPanel />}
          {active === "careops" && <CareOpsKitchenPanel />}
        </div>
      </div>
    </div>
  );
}
