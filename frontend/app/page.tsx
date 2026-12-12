"use client";

import { X } from "lucide-react";
import { useEventStream } from "@/lib/useEventStream";
import { useKutumbStore } from "@/lib/store";
import { PersonaSwitcher } from "@/components/shell/PersonaSwitcher";
import { FamilyHome } from "@/components/consumer/FamilyHome";
import { AmmaPhone } from "@/components/amma/AmmaPhone";
import { StoryShelf } from "@/components/aarav/StoryShelf";
import { AgentDrawer } from "@/components/engineer/AgentDrawer";
import { DeveloperXRay } from "@/components/xray/DeveloperXRay";

export default function HomePage() {
  useEventStream();

  const persona = useKutumbStore((s) => s.persona);
  const toast = useKutumbStore((s) => s.toast);
  const clearToast = useKutumbStore((s) => s.clearToast);

  return (
    <div className="min-h-screen bg-[#FAF8F5] text-[#1F2937]">
      <PersonaSwitcher />

      {/* Warm, Jargon-Free Consumer User POV (Default) */}
      <main className="mx-auto max-w-6xl px-4 py-7 sm:px-6">
        {persona === "engineer" && <FamilyHome />}
        {persona === "amma" && <AmmaPhone />}
        {persona === "aarav" && <StoryShelf />}
      </main>

      {/* Interactive Consumer / Agent Modal Workbench */}
      <AgentDrawer />

      {/* Toggleable Developer X-Ray Mode Overlay (OFF by Default) */}
      <DeveloperXRay />

      {/* Warm Consumer Toast Notification */}
      {toast && (
        <div
          data-testid="domino-toast"
          className={`fixed bottom-5 right-5 z-[60] max-w-md rounded-2xl border p-4 shadow-xl backdrop-blur-md ${
            toast.severity === "RED"
              ? "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
              : toast.severity === "AMBER"
              ? "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
              : "border-[#C6E2D5] bg-[#F0F9F4] text-[#166534]"
          }`}
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="text-xs font-extrabold">{toast.title}</div>
              <p className="mt-1 text-xs leading-snug opacity-90">{toast.detail}</p>
            </div>
            <button onClick={clearToast} className="opacity-70 hover:opacity-100">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
