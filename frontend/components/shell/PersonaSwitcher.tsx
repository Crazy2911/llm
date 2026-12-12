"use client";

import { Film, HeartHandshake, Home, PhoneCall, Zap } from "lucide-react";
import { PersonaView, useKutumbStore } from "@/lib/store";

const TABS: Array<{ id: PersonaView; label: string; subtitle: string; icon: any }> = [
  {
    id: "engineer",
    label: "Family Home",
    subtitle: "Rahul · Care Overview",
    icon: Home,
  },
  {
    id: "amma",
    label: "Amma's Phone",
    subtitle: "Savitri Devi · 72",
    icon: PhoneCall,
  },
  {
    id: "aarav",
    label: "Aarav's Storybook Cinema",
    subtitle: "Bedtime Movies · 7yo",
    icon: Film,
  },
];

export function PersonaSwitcher() {
  const persona = useKutumbStore((s) => s.persona);
  const setPersona = useKutumbStore((s) => s.setPersona);
  const xrayMode = useKutumbStore((s) => s.xrayMode);
  const setXrayMode = useKutumbStore((s) => s.setXrayMode);
  const ammaPhone = useKutumbStore((s) => s.ammaPhone);

  return (
    <header className="sticky top-0 z-40 border-b border-[#ECE7DF] bg-[#FAF8F5]/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        {/* Warm Consumer Brand */}
        <button
          onClick={() => setPersona("engineer")}
          className="flex items-center gap-3 text-left"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#2E7D5B] text-white shadow-sm">
            <HeartHandshake className="h-5 w-5" />
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight text-[#1F2937]">KutumbOS</div>
            <p className="text-xs text-[#6B7280]">Your family&apos;s quiet circle of care</p>
          </div>
        </button>

        {/* 3 Effortless Consumer Tabs */}
        <nav className="flex flex-wrap items-center gap-1 rounded-2xl border border-[#E6E0D6] bg-white p-1 shadow-sm">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = persona === t.id;
            const hasAlertDot =
              t.id === "amma" &&
              (ammaPhone.scam_blocked || ammaPhone.welfare_check_active || ammaPhone.ringing);

            return (
              <button
                key={t.id}
                onClick={() => setPersona(t.id)}
                data-testid={`persona-${t.id}`}
                className={`relative flex items-center gap-2 rounded-xl px-3.5 py-2 text-left transition ${
                  active
                    ? "bg-[#2E7D5B] text-white shadow-sm"
                    : "text-[#4B5563] hover:bg-[#F5F2EC] hover:text-[#1F2937]"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-white" : "text-[#2E7D5B]"}`} />
                <div>
                  <div className="text-xs font-semibold leading-tight">{t.label}</div>
                  <div
                    className={`text-[10px] ${
                      active ? "text-emerald-100" : "text-[#6B7280]"
                    }`}
                  >
                    {t.subtitle}
                  </div>
                </div>
                {hasAlertDot && (
                  <span className="ml-1 flex h-2.5 w-2.5">
                    <span className="absolute inline-flex h-2.5 w-2.5 animate-ping rounded-full bg-[#DC2626] opacity-75" />
                    <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-[#DC2626]" />
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Top-Right 1-Click Developer X-Ray Mode Toggle (Default OFF) */}
        <button
          onClick={() => setXrayMode(!xrayMode)}
          data-testid="xray-toggle-btn"
          className={`flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
            xrayMode
              ? "border-slate-800 bg-[#0F172A] text-cyan-300 shadow-md"
              : "border-[#DFD8CC] bg-white text-[#4B5563] hover:border-[#2E7D5B]/50 hover:text-[#1F2937]"
          }`}
          title="Inspect live AI agents, models, family memory graph, and quality metrics"
        >
          <Zap className={`h-3.5 w-3.5 ${xrayMode ? "text-amber-400" : "text-[#D97706]"}`} />
          Developer X-Ray Mode
        </button>
      </div>
    </header>
  );
}
