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
  Landmark,
  MapPin,
  PhoneCall,
  Pill,
  ShieldAlert,
  ShieldCheck,
  User,
  Users,
} from "lucide-react";
import { apiGet, mediaUrl } from "@/lib/api";
import { FamilyMember } from "@/lib/auth";
import { useKutumbStore } from "@/lib/store";
import { EditAllergensModal } from "@/components/consumer/EditAllergensModal";
import { SmartDropzoneCard } from "@/components/consumer/SmartDropzoneCard";
import { FamilyGraphAssistant } from "@/components/consumer/FamilyGraphAssistant";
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

type ParentTab = "today" | "health" | "hub" | "raglab";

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
        "All clear — drop a prescription, hospital bill, or fridge photo in Health & Safety to run your first check.",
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
        title: "Unanswered fall check-in — help summary ready",
        subtitle:
          "Amma didn't answer the 10-second voice check. A one-page medical summary is ready for Dr. Srinivas Rao and Ramesh Uncle.",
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
      "Morning medicines taken on time in Vijayawada, air and weather checked, and Aarav's bedtime stories are ready for 8:30 PM.",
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
  const [careFeed, setCareFeed] = useState<any[]>([]);
  const [latestDischarge, setLatestDischarge] = useState<any>(null);

  const isDemo = familyOverview?.is_demo !== false;
  const familyName: string = familyOverview?.family_name || (isDemo ? "Sharma Family (Kanuru)" : "Your Family");
  const members: FamilyMember[] = Array.isArray(familyOverview?.members) ? familyOverview.members : [];
  const livingArrangement: string = familyOverview?.living_arrangement || (isDemo ? "remote" : "co_located");

  useEffect(() => {
    apiGet<{ feed: any[] }>("/api/careops/feed")
      .then((res) => setCareFeed(res.feed || []))
      .catch(() => {});
    apiGet<{ audit: any }>("/api/discharge/latest")
      .then((res) => setLatestDischarge(res.audit || null))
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
          wrap: "border-[#D1E7DD] bg-gradient-to-br from-[#F0F9F4] via-white to-[#FAF8F5]",
          badge: "bg-[#2E7D5B] text-white",
          badgeText: "All Safe",
          iconBg: "bg-[#DCFCE7] text-[#2E7D5B]",
          Icon: CheckCircle2,
        };

  const StatusIcon = statusStyles.Icon;

  const memberLocationLine =
    members.length > 0
      ? members.map((m) => `${m.name} (${m.city || m.state || "Home"})`).join(" · ")
      : isDemo
      ? "Savitri Devi (Vijayawada) · Aarav (Bengaluru)"
      : `${familyOverview?.city || "Home"}${familyOverview?.state ? `, ${familyOverview.state}` : ""}`;

  // Collect active medications from latest discharge scan or demo seed
  const activeMedications: Array<{ brand: string; salt: string; timing: string }> = (() => {
    if (latestDischarge?.extracted_medications?.length) {
      return latestDischarge.extracted_medications.map((m: any) => ({
        brand: m.brand_name,
        salt: m.generic_salt,
        timing: `${m.frequency || "Daily"} · ${m.timing || "As prescribed"}`,
      }));
    }
    const memberMeds: Array<{ brand: string; salt: string; timing: string }> = [];
    members.forEach((m: any) => {
      (m.medications || []).forEach((label: string) => {
        memberMeds.push({ brand: label, salt: m.name, timing: "Synced from scan" });
      });
    });
    if (memberMeds.length > 0) return memberMeds;
    if (isDemo) {
      return [
        { brand: "Lasix 40mg", salt: "Furosemide", timing: "Morning · Active Home Med" },
        { brand: "Glycomet 500mg", salt: "Metformin", timing: "After Breakfast & Dinner" },
        { brand: "Telma 40mg", salt: "Telmisartan", timing: "Morning · BP Control" },
      ];
    }
    return [];
  })();

  return (
    <div className="space-y-6" data-testid="family-home-view">
      {/* Clean 4-Tab Consumer + RAG Lab Workspace Navigation */}
      <nav
        data-testid="parent-4tab-nav"
        aria-label="Family Workspace Tabs"
        className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-[#ECE7DF] bg-white p-2 shadow-sm"
      >
        <div className="grid w-full grid-cols-2 gap-1.5 sm:w-auto sm:flex">
          {(
            [
              ["today", "Today", CalendarHeart],
              ["health", "Health & Safety", ShieldCheck],
              ["hub", "Family Hub", Users],
              ["raglab", "RAG Lab & Eval", FlaskConical],
            ] as const
          ).map(([key, label, Icon]) => {
            const active = activeTab === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setActiveTab(key)}
                data-testid={`parent-tab-${key}`}
                className={`flex items-center justify-center gap-2 rounded-2xl px-5 py-2.5 text-sm font-bold transition ${
                  active
                    ? "bg-[#2E7D5B] text-white shadow-sm"
                    : "text-[#4B5563] hover:bg-[#FAF8F5] hover:text-[#1F2937]"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            );
          })}
        </div>

        <div className="hidden items-center gap-2 pr-2 text-xs text-[#6B7280] md:flex">
          <MapPin className="h-3.5 w-3.5 text-[#2E7D5B]" />
          <span className="font-semibold text-[#374151]">
            {livingArrangement === "remote" ? "Remote Care" : "Same Home"}:
          </span>
          <span className="truncate max-w-xs">{memberLocationLine}</span>
        </div>
      </nav>

      {/* ==================================================================== */}
      {/* TAB 1: TODAY — Status Bar, Active Meds & Caregiver Timeline, GraphRAG */}
      {/* ==================================================================== */}
      {activeTab === "today" && (
        <div className="space-y-6" data-testid="parent-tab-panel-today">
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

          {/* Active Medications & Caregiver Timeline */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Active Medications */}
            <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
                    <Pill className="h-4 w-4" />
                  </div>
                  <h2 className="text-base font-bold text-[#1F2937]">Active Medications</h2>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab("health")}
                  className="text-xs font-semibold text-[#2E7D5B] hover:underline"
                >
                  Scan Prescription →
                </button>
              </div>

              {activeMedications.length === 0 ? (
                <div className="mt-4 rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-5 text-center text-xs text-[#6B7280]">
                  No prescriptions scanned yet. Drop a prescription or discharge summary in <strong>Health &amp; Safety</strong> to auto-sync medications and conditions here.
                </div>
              ) : (
                <div className="mt-4 space-y-2.5">
                  {activeMedications.slice(0, 6).map((m, idx) => (
                    <div
                      key={`${m.brand}-${idx}`}
                      className="flex items-center justify-between gap-3 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] px-4 py-3"
                    >
                      <div>
                        <div className="text-sm font-bold text-[#1F2937]">{m.brand}</div>
                        <div className="text-xs text-[#6B7280]">{m.salt}</div>
                      </div>
                      <span className="rounded-full bg-white px-3 py-1 text-[11px] font-semibold text-[#2E7D5B] border border-[#D1E7DD]">
                        {m.timing}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Caregiver & Safety Timeline */}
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
                <div className="mt-4 space-y-2.5">
                  {alerts.slice(0, 3).map((a) => (
                    <div
                      key={a.id}
                      className={`rounded-2xl border p-3.5 ${
                        a.severity === "RED"
                          ? "border-[#FECACA] bg-[#FEF2F2]"
                          : a.severity === "AMBER"
                          ? "border-[#FDE68A] bg-[#FFFBEB]"
                          : "border-[#D1E7DD] bg-[#F0F9F4]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-[#1F2937]">{a.title}</span>
                        <span className="text-[10px] font-bold uppercase text-[#6B7280]">{a.severity}</span>
                      </div>
                      <p className="mt-1 text-xs text-[#4B5563] line-clamp-2">{a.detail}</p>
                    </div>
                  ))}
                  {careFeed.slice(0, 3).map((c: any) => (
                    <div
                      key={c.id}
                      className="flex items-start justify-between gap-2 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] px-4 py-3 text-xs"
                    >
                      <div>
                        <span className="font-bold text-[#1F2937]">{c.actor}</span>
                        <p className="mt-0.5 text-[#4B5563]">{c.message}</p>
                      </div>
                      <span className="shrink-0 text-[10px] font-semibold text-[#6B7280]">{c.time}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Unified Family GraphRAG Assistant */}
          <FamilyGraphAssistant isDemo={isDemo} familyName={familyName} />
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 2: HEALTH & SAFETY — Smart Dropzone, VisionGuard, KavachScam     */}
      {/* ==================================================================== */}
      {activeTab === "health" && (
        <div className="space-y-6" data-testid="parent-tab-panel-health">
          {/* Unified Smart Document & Fridge Dropzone */}
          <SmartDropzoneCard />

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

          {/* KavachScam Multilingual Phone Shield (Consumer Mode — zero dev DSP clutter) */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-amber-50 text-[#D97706]">
                <ShieldAlert className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-[#1F2937]">KavachScam Call Shield</h2>
                <p className="text-xs text-[#6B7280]">
                  Check suspicious phone calls in English, Telugu, or Hindi for digital-arrest or OTP/UPI scams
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
      {/* TAB 3: FAMILY HUB — Storybooks, SarkariHaq, Members/Allergens/Help   */}
      {/* ==================================================================== */}
      {activeTab === "hub" && (
        <div className="space-y-6" data-testid="parent-tab-panel-hub">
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
                  Open Kids Cinema
                </Link>
              </div>
            </div>
            <StoryShelf />
          </section>

          {/* SarkariHaq Live Eligibility Checker */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6">
            <div className="mb-4 flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
                <Landmark className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-lg font-bold text-[#1F2937]">SarkariHaq Benefits &amp; Bill Checker</h2>
                <p className="text-xs text-[#6B7280]">
                  Live Indian central &amp; state scheme eligibility matched to your family ages and states
                </p>
              </div>
            </div>
            <div className="rounded-2xl bg-[#0F172A] p-4 text-slate-100">
              <SarkariPanel />
            </div>
          </section>

          {/* Members, Allergens & Caregivers Manager */}
          <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-rose-50 text-[#DC2626]">
                  <Heart className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-lg font-bold text-[#1F2937]">Members, Allergens &amp; Caregivers</h2>
                  <p className="text-xs text-[#6B7280]">
                    Keep dietary allergens, health conditions, and trusted household help updated in one place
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
                      <span className="rounded-full bg-white px-2.5 py-0.5 text-[10px] font-bold uppercase text-[#2E7D5B] border border-[#D1E7DD]">
                        {m.role} · {m.age}y
                      </span>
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

            <div className="rounded-2xl bg-[#0F172A] p-4 text-slate-100">
              <CareOpsKitchenPanel consumerMode={true} />
            </div>
          </section>
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 4: RAG LAB & EVAL — Unseen PDF X-Ray, Baseline vs RAG, KG        */}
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
    </div>
  );
}
