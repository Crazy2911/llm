"use client";

import { useEffect } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert, X } from "lucide-react";
import { useEventStream } from "@/lib/useEventStream";
import { useKutumbStore } from "@/lib/store";
import { attachGlobalVoiceNavGuards } from "@/lib/tts";
import { ParentHeader } from "@/components/shell/ParentHeader";
import { FamilyHome } from "@/components/consumer/FamilyHome";
import { AgentDrawer } from "@/components/engineer/AgentDrawer";
import { DeveloperXRay } from "@/components/xray/DeveloperXRay";

export default function ParentPage() {
  useEventStream();

  useEffect(() => {
    return attachGlobalVoiceNavGuards();
  }, []);

  const toast = useKutumbStore((s) => s.toast);
  const clearToast = useKutumbStore((s) => s.clearToast);

  return (
    <div className="min-h-screen bg-[#F8F9FA] text-slate-900">
      <ParentHeader />

      {/* Dedicated Non-Overlapping Notification Banner Docked Cleanly Under Header */}
      {toast && (
        <div className="mx-auto max-w-6xl px-4 pt-4 sm:px-6">
          <div
            data-testid="domino-toast"
            className={`flex items-start justify-between gap-3 rounded-2xl border px-4 py-3 text-xs shadow-xs ${
              toast.severity === "RED"
                ? "border-rose-200 bg-rose-50 text-rose-900"
                : toast.severity === "AMBER"
                ? "border-amber-200 bg-amber-50 text-amber-950"
                : "border-slate-200 bg-white text-slate-800"
            }`}
          >
            <div className="flex items-start gap-2.5">
              {toast.severity === "RED" ? (
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" />
              ) : toast.severity === "AMBER" ? (
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              ) : (
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#0F766E]" />
              )}
              <div>
                <div className="font-bold">{toast.title}</div>
                <p className="mt-0.5 text-slate-600">{toast.detail}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={clearToast}
              aria-label="Dismiss notification"
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        <FamilyHome />
      </main>

      <AgentDrawer />
      <DeveloperXRay />
    </div>
  );
}
