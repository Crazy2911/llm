"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  AlertTriangle,
  BellOff,
  BellRing,
  BookOpen,
  CalendarHeart,
  Camera,
  CheckCircle2,
  Clock,
  CloudSun,
  Edit3,
  FileText,
  Film,
  FlaskConical,
  Heart,
  HeartPulse,
  Landmark,
  MapPin,
  PhoneCall,
  ShieldAlert,
  ShieldCheck,
  Stethoscope,
  User,
  Users,
  UtensilsCrossed,
} from "lucide-react";
import { apiGet, mediaUrl } from "@/lib/api";
import { FamilyMember } from "@/lib/auth";
import { useKutumbStore } from "@/lib/store";
import { EditAllergensModal } from "@/components/consumer/EditAllergensModal";
import { SmartDropzoneCard } from "@/components/consumer/SmartDropzoneCard";
import { FamilyGraphAssistant } from "@/components/consumer/FamilyGraphAssistant";
import { MorningBriefingCard } from "@/components/consumer/MorningBriefingCard";
import { DoseTrackerCard } from "@/components/consumer/DoseTrackerCard";
import { LabPulsePanel } from "@/components/health/LabPulsePanel";
import { AudioScribePanel } from "@/components/health/AudioScribePanel";
import { EmergencyICEModal } from "@/components/safety/EmergencyICEModal";
import { KutumbVaultPanel } from "@/components/vault/KutumbVaultPanel";
import { SmritiGuardParentCard } from "@/components/smritiguard/SmritiGuardParentCard";
import { KavachPanel } from "@/components/agents/KavachPanel";
import { SarkariPanel } from "@/components/agents/SarkariPanel";
import { CareOpsKitchenPanel } from "@/components/agents/CareOpsKitchenPanel";
import { StoryShelf } from "@/components/aarav/StoryShelf";
import { RAGLabPanel } from "@/components/rag/RAGLabPanel";

const VisionGuardPanel = dynamic(() => import("@/components/agents/VisionGuardPanel"), {
  ssr: false,
  loading: () => (
    <div className="rounded-2xl bg-slate-900 p-8 text-center text-xs text-slate-400">
      Loading Safety Camera &amp; Pose AI...
    </div>
  ),
});

type ParentTab = "today" | "health" | "safety" | "vault" | "raglab";

function humanizeHeadline(
  level: string,
  raw: string,
  isDemo: boolean,
  familyName: string
): { title: string; subtitle: string } {
  if (!isDemo) {
    if (level === "RED") {
      return {
        title: "Family safety alert needs your attention",
        subtitle: raw || "Review the flagged safety item below.",
      };
    }
    if (level === "AMBER") {
      return {
        title: "A family update was logged quietly",
        subtitle: raw || "Everything is under control while you focus — review anytime.",
      };
    }
    return {
      title: `${familyName || "Your Family"} is all clear`,
      subtitle:
        "All clear — drop a prescription, lab report, hospital bill, or fridge photo in Health & Labs to run your first cited check.",
    };
  }

  if (level === "RED") {
    if (raw.toLowerCase().includes("duplicate") || raw.toLowerCase().includes("furosemide")) {
      return {
        title: "Medicine safety check needs your attention",
        subtitle:
          "Amma's new hospital prescription duplicates her home water pill (Lasix & Frusenex) during hot weather in Vijayawada.",
      };
    }
    if (raw.toLowerCase().includes("scam")) {
      return {
        title: "Suspicious call blocked for Amma",
        subtitle:
          "We froze a fake scam call asking Amma to transfer money. Aarav is safe and Amma sees a reassuring alert on her phone.",
      };
    }
    if (raw.toLowerCase().includes("fall")) {
      return {
        title: "Unanswered fall check-in — Emergency ICE & First-Aid Ready",
        subtitle:
          "Amma didn't answer the 10-second voice check. Open Emergency ICE or download the one-page medical brief immediately.",
      };
    }
    return {
      title: "Amma's wellness check needs a quick look",
      subtitle:
        "Tonight's voice story showed unusual pauses compared to her usual rhythm. A non-diagnostic doctor summary is ready to share.",
    };
  }
  if (level === "AMBER") {
    return {
      title: "A small routine update was handled quietly",
      subtitle: "Everything is under control while you focus at work — review anytime when convenient.",
    };
  }
  return {
    title: "Amma & Aarav are safe today",
    subtitle:
      "Morning medicines tracked in Vijayawada, live weather & air quality checked, and Aarav's stories & StudyBuddy are ready.",
  };
}

export function FamilyHome() {
  const triage = useKutumbStore((s) => s.triage);
  const alerts = useKutumbStore((s) => s.alerts);
  const storybooks = useKutumbStore((s) => s.storybooks);
  const familyOverview = useKutumbStore((s) => s.familyOverview);
  const setActiveAgentModal = useKutumbStore((s) => s.setActiveAgentModal);
  const toggleFocusMode = useKutumbStore((s) => s.toggleFocusMode);

  const [activeTab, setActiveTab] = useState<ParentTab>("today");
  const [editAllergensOpen, setEditAllergensOpen] = useState(false);
  const [iceModalOpen, setIceModalOpen] = useState(false);
  const [iceInitialIncident, setIceInitialIncident] = useState<string | undefined>(undefined);
  const [careFeed, setCareFeed] = useState<any[]>([]);

  const isDemo = familyOverview?.is_demo !== false;
  const familyName: string = familyOverview?.family_name || (isDemo ? "Sharma Family (Kanuru)" : "Your Family");
  const members: FamilyMember[] = Array.isArray(familyOverview?.members) ? familyOverview.members : [];
  const livingArrangement: string = familyOverview?.living_arrangement || (isDemo ? "remote" : "co_located");

  const primaryElder =
    members.find((m) => m.role === "elder") ||
    members[0] ||
    ({
      id: isDemo ? "grandparent_savitri" : "member_1",
      name: isDemo ? "Savitri Devi" : "Primary Member",
    } as FamilyMember);

  useEffect(() => {
    apiGet<{ feed: any[] }>("/api/careops/feed")
      .then((res) => setCareFeed(res.feed || []))
      .catch(() => {});
  }, [alerts.length, familyOverview?.family_name]);

  const hero = humanizeHeadline(triage.level, triage.headline, isDemo, familyName);
  const latestBriefAlert = alerts.find((a) => a.action_url);

  const statusStyles =
    triage.level === "RED"
      ? {
          wrap: "border-[#FECACA] bg-gradient-to-br from-[#FEF2F2] via-white to-[#FFF7ED]",
          badge: "bg-[#DC2626] text-white",
          badgeText: "Needs Attention",
          iconBg: "bg-[#FEE2E2] text-[#DC2626]",
          Icon: ShieldAlert,
        }
      : triage.level === "AMBER"
      ? {
          wrap: "border-[#FDE68A] bg-gradient-to-br from-[#FFFBEB] via-white to-[#FAF8F5]",
          badge: "bg-[#D97706] text-white",
          badgeText: "Handled Quietly",
          iconBg: "bg-[#FEF3C7] text-[#D97706]",
          Icon: AlertTriangle,
        }
      : {
          wrap: "border-slate-200 bg-white",
          badge: "bg-[#0F766E] text-white",
          badgeText: "All Safe",
          iconBg: "bg-teal-50 text-[#0F766E]",
          Icon: CheckCircle2,
        };

  const StatusIcon = statusStyles.Icon;

  const memberLocationLine =
    members.length > 0
      ? members.map((m) => `${m.name} (${m.city || m.state || "Home"})`).join(" · ")
      : isDemo
      ? "Savitri Devi (Vijayawada) · Aarav (Bengaluru)"
      : `${familyOverview?.city || "Home"}${familyOverview?.state ? `, ${familyOverview.state}` : ""}`;

  const openICE = (incident?: string) => {
    setIceInitialIncident(incident);
    setIceModalOpen(true);
  };

  return (
    <div className="space-y-6" data-testid="family-home-view">
      {/* Clean 5-Tab Consumer Command Center Navigation */}
      <nav
        data-testid="parent-5tab-nav"
        aria-label="Family Workspace Tabs"
        className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-slate-200/90 bg-white p-2 shadow-xs"
      >
        <div className="grid w-full grid-cols-2 gap-1.5 sm:flex sm:w-auto sm:flex-wrap">
          {(
            [
              ["today", "Today", CalendarHeart],
              ["health", "Health & Labs", Stethoscope],
              ["safety", "Safety & SOS", ShieldCheck],
              ["vault", "Family & Vault", Users],
              ["raglab", "RAG Lab", FlaskConical],
            ] as const
          ).map(([key, label, Icon]) => {
            const active = activeTab === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setActiveTab(key)}
                data-testid={`parent-tab-${key}`}
                className={`flex items-center justify-center gap-2 rounded-2xl px-4 py-2.5 text-sm font-bold transition ${
                  active
                    ? "bg-[#0F766E] text-white shadow-xs"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            );
          })}
        </div>

        <div className="hidden items-center gap-2 pr-2 text-xs text-[#6B7280] xl:flex">
          <MapPin className="h-3.5 w-3.5 text-[#2E7D5B]" />
          <span className="font-semibold text-[#374151]">
            {livingArrangement === "remote" ? "Remote Care" : "Same Home"}:
          </span>
          <span className="truncate max-w-xs">{memberLocationLine}</span>
        </div>
      </nav>

      {/* ==================================================================== */}
      {/* TAB 1: TODAY — Morning Briefing, Status, Dose Tracker, SmritiGuard   */}
      {/* ==================================================================== */}
      {activeTab === "today" && (
        <div className="space-y-6" data-testid="parent-tab-panel-today">
          {/* Proactive Morning Family Briefing (EN / TE / HI + Edge-TTS) */}
          <MorningBriefingCard />

          {/* Co-located / Remote Family Status Bar */}
          <section
            data-testid="triage-banner"
            className={`warm-card rounded-3xl border p-6 sm:p-7 transition-all ${statusStyles.wrap}`}
          >
            <div className="flex flex-wrap items-start justify-between gap-5">
              <div className="flex items-start gap-4">
                <div className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl ${statusStyles.iconBg}`}>
                  <StatusIcon className="h-7 w-7" />
                </div>
                <div className="max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${statusStyles.badge}`}>
                      {statusStyles.badgeText}
                    </span>
                    <span className="inline-flex items-center gap-1 rounded-full border border-[#E7E0D6] bg-white/80 px-2.5 py-0.5 text-xs font-medium text-[#4B5563]">
                      <MapPin className="h-3 w-3 text-[#2E7D5B]" />
                      {livingArrangement === "remote" ? "Remote Care" : "Same Home"} · {memberLocationLine}
                    </span>
                  </div>
                  <h1 className="mt-2.5 text-2xl font-bold tracking-tight text-[#1F2937] sm:text-3xl">
                    {hero.title}
                  </h1>
                  <p className="mt-1.5 text-sm leading-relaxed text-[#4B5563]">{hero.subtitle}</p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  onClick={() => toggleFocusMode()}
                  data-testid="focus-mode-toggle"
                  className={`flex items-center gap-2 rounded-full border px-4 py-2 text-xs font-semibold transition ${
                    triage.focus_mode
                      ? "border-[#2E7D5B]/40 bg-white text-[#2E7D5B] shadow-sm"
                      : "border-[#E7E0D6] bg-white/70 text-[#4B5563]"
                  }`}
                >
                  {triage.focus_mode ? <BellOff className="h-4 w-4" /> : <BellRing className="h-4 w-4" />}
                  {triage.focus_mode ? "Work Focus: Quiet" : "All Alerts Active"}
                </button>

                {latestBriefAlert?.action_url && (
                  <a
                    href={mediaUrl(latestBriefAlert.action_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1.5 rounded-full bg-[#2E7D5B] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#24664A]"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    Download Doctor Summary
                  </a>
                )}
              </div>
            </div>
          </section>

          {/* Dose Tracker + Caregiver & Safety Timeline */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <DoseTrackerCard />

            <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-amber-50 text-[#D97706]">
                    <Clock className="h-4 w-4" />
                  </div>
                  <h2 className="text-base font-bold text-[#1F2937]">Caregiver &amp; Safety Timeline</h2>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveAgentModal("vayudisaster")}
                  className="inline-flex items-center gap-1 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-700 hover:bg-sky-100"
                >
                  <CloudSun className="h-3.5 w-3.5" />
                  Live Weather
                </button>
              </div>

              {alerts.length === 0 && careFeed.length === 0 ? (
                <div className="mt-4 rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-5 text-center text-xs text-[#6B7280]">
                  All quiet today. Caregiver check-ins, delivery handoffs, and safety alerts will appear here.
                </div>
              ) : (
                <div className="mt-4 space-y-2.5" data-testid="caregiver-timeline-list">
                  {alerts.slice(0, 3).map((a) => (
                    <div
                      key={a.id}
                      className={`rounded-2xl border border-l-4 p-3.5 ${
                        a.severity === "RED"
                          ? "border-rose-200 border-l-[#DC2626] bg-rose-50/45"
                          : a.severity === "AMBER"
                          ? "border-amber-200 border-l-amber-500 bg-amber-50/45"
                          : "border-slate-200 border-l-slate-300 bg-white"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-900">{a.title}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            a.severity === "RED"
                              ? "bg-rose-100 text-[#DC2626]"
                              : a.severity === "AMBER"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {a.severity === "GREEN" ? "Routine" : a.severity}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-600 line-clamp-2">{a.detail}</p>
                    </div>
                  ))}
                  {careFeed.slice(0, 4).map((c: any) => {
                    const txt = `${c.actor || ""} ${c.message || ""} ${c.status || ""}`.toLowerCase();
                    const isFlagged =
                      c.severity === "AMBER" ||
                      c.severity === "RED" ||
                      Number(c.delay_minutes || 0) > 0 ||
                      /(delay|late|stuck|missed|alert|high|low|warning|out of range|flagged)/.test(txt);
                    return (
                      <div
                        key={c.id}
                        data-testid={isFlagged ? "timeline-entry-flagged" : "timeline-entry-routine"}
                        className={`flex items-start justify-between gap-2 rounded-2xl border border-l-4 px-4 py-3 text-xs ${
                          isFlagged
                            ? "border-amber-200 border-l-amber-500 bg-amber-50/40"
                            : "border-slate-200 border-l-slate-300 bg-white"
                        }`}
                      >
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-slate-900">{c.actor}</span>
                            {isFlagged && (
                              <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                                Attention
                              </span>
                            )}
                          </div>
                          <p className="mt-0.5 text-slate-600">{c.message}</p>
                        </div>
                        <span className="shrink-0 text-[10px] font-semibold text-slate-500">{c.time}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </div>

          {/* SmritiGuard Dementia & Memory Care Card */}
          <SmritiGuardParentCard isDemo={isDemo} onOpenICE={() => openICE()} />

          {/* Unified Cited Family GraphRAG Assistant */}
          <FamilyGraphAssistant isDemo={isDemo} familyName={familyName} />
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 2: HEALTH & LABS — Dropzone, LabPulse, Audio Scribe, Kitchen     */}
      {/* ==================================================================== */}
      {activeTab === "health" && (
        <div className="space-y-6" data-testid="parent-tab-panel-health">
          {/* Universal 6-Category Smart Dropzone + MaskVault Before/After Slider */}
          <SmartDropzoneCard />

          {/* LabPulse Longitudinal Biomarker Trends + 1-Page Pre-Doctor Visit Brief PDF */}
          <LabPulsePanel memberId={primaryElder.id} memberName={primaryElder.name} members={members} />

          {/* Doctor-Visit Audio Scribe */}
          <AudioScribePanel memberId={primaryElder.id} />

          {/* CareOps Clinical Nutrition Co-Pilot (ICMR-NIN) */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
                <UtensilsCrossed className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-[#1F2937]">CareOps Clinical Kitchen (ICMR-NIN)</h2>
                <p className="text-xs text-[#6B7280]">
                  Dual-diet meal plans blocking family allergens &amp; citing ICMR-NIN Dietary Guidelines
                </p>
              </div>
            </div>
            <div className="rounded-2xl bg-[#0F172A] p-4 text-slate-100">
              <CareOpsKitchenPanel consumerMode={true} />
            </div>
          </section>
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 3: SAFETY & SOS — Golden Hour ICE, VisionGuard, KavachScam       */}
      {/* ==================================================================== */}
      {activeTab === "safety" && (
        <div className="space-y-6" data-testid="parent-tab-panel-safety">
          {/* One-Tap Golden Hour Emergency ICE & Post-Fall Triage Banner */}
          <section className="warm-card flex flex-wrap items-center justify-between gap-4 rounded-3xl border-2 border-[#FECACA] bg-gradient-to-r from-[#FEF2F2] via-white to-[#FFF7ED] p-6">
            <div className="flex items-start gap-3.5">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[#DC2626] text-white shadow">
                <HeartPulse className="h-6 w-6" />
              </div>
              <div>
                <h2 className="text-lg font-black text-[#991B1B]">
                  Golden Hour Emergency ICE Card &amp; First-Aid RAG Triage
                </h2>
                <p className="mt-0.5 text-xs text-[#4B5563]">
                  Instant Blood Group, Active Medications, Anticoagulant Bleeding Alert, TPA Policy ID, Safe-Return QR &amp; ICMR/Red Cross checklist
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => openICE("elder_fall")}
                data-testid="safety-tab-postfall-triage-btn"
                className="rounded-2xl border border-[#DC2626] bg-white px-4 py-2.5 text-xs font-extrabold text-[#B91C1C] hover:bg-rose-50"
              >
                Run Post-Fall First-Aid Triage
              </button>
              <button
                type="button"
                onClick={() => openICE()}
                data-testid="safety-tab-open-ice-btn"
                className="inline-flex items-center gap-1.5 rounded-2xl bg-[#DC2626] px-5 py-2.5 text-xs font-extrabold text-white shadow hover:bg-[#B91C1C]"
              >
                <HeartPulse className="h-4 w-4" />
                Open Full ICE Card
              </button>
            </div>
          </section>

          {/* VisionGuard Safety Camera */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-rose-50 text-[#DC2626]">
                  <Camera className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-[#1F2937]">VisionGuard Safety Camera</h2>
                  <p className="text-xs text-[#6B7280]">
                    Private on-device live webcam &amp; uploaded video fall detection with 10-second spoken check-in
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setActiveAgentModal("vayudisaster")}
                className="inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-3.5 py-1.5 text-xs font-semibold text-sky-700 hover:bg-sky-100"
              >
                <CloudSun className="h-3.5 w-3.5" />
                Local Weather &amp; AQI Map
              </button>
            </div>
            <div className="rounded-2xl bg-[#0F172A] p-4 text-slate-100">
              <VisionGuardPanel />
            </div>
          </section>

          {/* KavachScam Multilingual Phone Shield */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-amber-50 text-[#D97706]">
                <ShieldAlert className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-[#1F2937]">KavachScam Call Shield</h2>
                <p className="text-xs text-[#6B7280]">
                  Check suspicious phone calls in English, Telugu, or Hindi citing MHA I4C &amp; RBI advisories
                </p>
              </div>
            </div>
            <div className="rounded-2xl bg-[#0F172A] p-4 text-slate-100">
              <KavachPanel consumerMode={true} />
            </div>
          </section>
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 4: FAMILY & VAULT — KutumbVault, SarkariHaq, Stories, Members    */}
      {/* ==================================================================== */}
      {activeTab === "vault" && (
        <div className="space-y-6" data-testid="parent-tab-panel-vault">
          {/* KutumbVault — Insurance, Legal & Nominee RAG */}
          <KutumbVaultPanel />

          {/* SarkariHaq & BillAudit */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
                <Landmark className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-[#1F2937]">SarkariHaq Benefits &amp; Hospital Bill Checker</h2>
                <p className="text-xs text-[#6B7280]">
                  Live Indian central &amp; state scheme eligibility + CGHS/PM-JAY bill auditing with dispute letter
                </p>
              </div>
            </div>
            <div className="rounded-2xl bg-[#0F172A] p-4 text-slate-100">
              <SarkariPanel />
            </div>
          </section>

          {/* KathaPulse Storybooks & Device Kiosk Links */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-amber-50 text-[#D97706]">
                  <BookOpen className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-[#1F2937]">KathaPulse Bedtime Storybooks</h2>
                  <p className="text-xs text-[#6B7280]">
                    {storybooks.length} illustrated voice stories ready · background animated MP4 cinema
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  href="/amma"
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#2E7D5B] px-4 py-2 text-xs font-bold text-white hover:bg-[#24664A]"
                >
                  <PhoneCall className="h-3.5 w-3.5" />
                  Open Elder Voice Kiosk
                </Link>
                <Link
                  href="/aarav"
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#F3E2B8] bg-[#FFF9EC] px-4 py-2 text-xs font-bold text-[#B45309] hover:bg-[#FEF3C7]"
                >
                  <Film className="h-3.5 w-3.5" />
                  Open Kids Cinema &amp; StudyBuddy
                </Link>
              </div>
            </div>
            <StoryShelf />
          </section>

          {/* Members, Allergens & Caregivers Manager */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-rose-50 text-[#DC2626]">
                  <Heart className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-[#1F2937]">Family Members, Allergens &amp; Blood Groups</h2>
                  <p className="text-xs text-[#6B7280]">
                    Synced across Meal Planner, Emergency ICE Card, LabPulse, and SarkariHaq
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setEditAllergensOpen(true)}
                data-testid="member-card-edit-allergens-btn"
                className="inline-flex items-center gap-1.5 rounded-full border border-[#2E7D5B]/30 bg-emerald-50 px-4 py-2 text-xs font-bold text-[#2E7D5B] hover:bg-emerald-100"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Edit Allergens &amp; Diet
              </button>
            </div>

            {members.length > 0 && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {members.map((m: any) => (
                  <div
                    key={m.id}
                    data-testid={`member-quick-card-${m.id}`}
                    className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <User className="h-4 w-4 text-[#2E7D5B]" />
                        <span className="text-sm font-bold text-[#1F2937]">{m.name}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span
                          data-testid={`member-blood-group-${m.id}`}
                          className="rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[10px] font-extrabold text-[#B91C1C]"
                        >
                          Blood: {m.blood_group || "O+"}
                        </span>
                        <span className="rounded-full bg-white px-2.5 py-0.5 text-[10px] font-bold uppercase text-[#2E7D5B] border border-[#D1E7DD]">
                          {m.role} · {m.age}y
                        </span>
                      </div>
                    </div>
                    <div className="mt-1 text-xs text-[#6B7280]">
                      {m.city || "Home"}
                      {m.state ? `, ${m.state}` : ""} {m.gender ? `· ${m.gender}` : ""}
                    </div>
                    <div className="mt-2.5 flex flex-wrap gap-1">
                      {(m.allergens || []).map((a: string) => (
                        <span
                          key={a}
                          className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700"
                        >
                          Allergy: {a}
                        </span>
                      ))}
                      {(m.conditions || []).map((c: string) => (
                        <span
                          key={c}
                          className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800"
                        >
                          {c}
                        </span>
                      ))}
                      {(m.medications || []).slice(0, 2).map((med: string) => (
                        <span
                          key={med}
                          className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-[#2E7D5B]"
                        >
                          Rx: {med}
                        </span>
                      ))}
                      {(!m.allergens || m.allergens.length === 0) &&
                        (!m.conditions || m.conditions.length === 0) &&
                        (!m.medications || m.medications.length === 0) && (
                          <span className="text-[11px] text-[#9CA3AF]">No allergens or conditions listed</span>
                        )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 5: RAG LAB — Unseen PDF X-Ray, Baseline vs RAG, RAGAS, KG        */}
      {/* ==================================================================== */}
      {activeTab === "raglab" && (
        <div data-testid="parent-tab-panel-raglab">
          <RAGLabPanel />
        </div>
      )}

      <EditAllergensModal
        open={editAllergensOpen}
        onClose={() => setEditAllergensOpen(false)}
        members={members}
      />

      <EmergencyICEModal
        open={iceModalOpen}
        onClose={() => setIceModalOpen(false)}
        members={members}
        isDemo={isDemo}
        initialIncident={iceInitialIncident}
      />
    </div>
  );
}
