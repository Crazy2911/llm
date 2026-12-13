"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  BellOff,
  BellRing,
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CloudSun,
  Edit3,
  FileHeart,
  FileText,
  Film,
  Heart,
  Loader2,
  MapPin,
  PhoneCall,
  ShieldAlert,
  Sparkles,
  User,
  UtensilsCrossed,
} from "lucide-react";
import { apiPost, mediaUrl } from "@/lib/api";
import { FamilyMember } from "@/lib/auth";
import { AgentModalKey, useKutumbStore } from "@/lib/store";
import { EditAllergensModal } from "@/components/consumer/EditAllergensModal";

const SCENARIOS = [
  { num: 1 as const, label: "Scan Hospital Discharge", hint: "Duplicate medicine + heatwave check" },
  { num: 2 as const, label: "6-Month Memory Check", hint: "Voice wellness trend + bedtime story" },
  { num: 3 as const, label: "Incoming Suspicious Call", hint: "Block fake scam call on Amma's phone" },
  { num: 4 as const, label: "Check Home Fall Safety", hint: "Fall check-in + doctor brief + benefits" },
];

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
        "All clear — upload a prescription or hospital bill to run your first safety check, scan your fridge for a personalized meal, or open Safety Camera.",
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
  const triggerDomino = useKutumbStore((s) => s.triggerDomino);
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const kathaHistory = useKutumbStore((s) => s.kathaHistory);
  const runningDomino = useKutumbStore((s) => s.runningDomino);

  const [scenariosOpen, setScenariosOpen] = useState(true);
  const [simulatingDrift, setSimulatingDrift] = useState(false);
  const [editAllergensOpen, setEditAllergensOpen] = useState(false);

  const isDemo = familyOverview?.is_demo !== false;
  const familyName: string = familyOverview?.family_name || (isDemo ? "Sharma Family (Kanuru)" : "Your Family");
  const members: FamilyMember[] = Array.isArray(familyOverview?.members) ? familyOverview.members : [];
  const livingArrangement: string = familyOverview?.living_arrangement || (isDemo ? "remote" : "co_located");

  const actionCards: Array<{
    key: Exclude<AgentModalKey, null>;
    title: string;
    description: string;
    cta: string;
    secondaryKey?: Exclude<AgentModalKey, null>;
    secondaryLabel?: string;
    icon: any;
    tint: string;
  }> = [
    {
      key: "dischargeshield",
      title: "Scan Any Prescription or Hospital Bill",
      description: isDemo
        ? "Check new hospital medicines against Amma's current pills, protect private IDs automatically, and spot overcharges on hospital bills."
        : "Upload any prescription, pill strip, or hospital bill to detect duplicate generic salts, blur private IDs, and flag IRDAI non-payable overcharges.",
      cta: "Check Medicines & Bills",
      secondaryKey: "sarkarihaq",
      secondaryLabel: "Hospital Bills & Benefits",
      icon: FileHeart,
      tint: "bg-emerald-50 text-[#2E7D5B]",
    },
    {
      key: "careops",
      title: "Snap Fridge for Family Meal",
      description: isDemo
        ? "Take a fridge photo or list ingredients for one shared dinner tailored to Amma's diabetes & BP and Aarav's peanut allergy."
        : "Upload a fridge photo or list ingredients to plan one shared meal tailored to your family's saved allergens and dietary conditions.",
      cta: "Plan Tonight's Dinner",
      icon: UtensilsCrossed,
      tint: "bg-amber-50 text-[#D97706]",
    },
    {
      key: "vayudisaster",
      title: "Check Live Safety & Weather",
      description: isDemo
        ? "See live Vijayawada heat and air quality tailored to Amma's medicines, check suspicious scam calls, and explore senior benefits."
        : "Check local weather and air quality for your family's cities, scan suspicious scam calls in English/Telugu/Hindi, and check government scheme eligibility.",
      cta: "Open Weather & Safety",
      secondaryKey: "kavachscam",
      secondaryLabel: "Scam Call Shield",
      icon: CloudSun,
      tint: "bg-sky-50 text-sky-700",
    },
    {
      key: "visionguard",
      title: "Safety Camera",
      description:
        "Private on-device MediaPipe Pose camera & video-file fall detection with a 10-second spoken check-in and posture tracking.",
      cta: "Open Safety Camera",
      icon: Camera,
      tint: "bg-rose-50 text-[#DC2626]",
    },
  ];

  const latestAssessment =
    kathaHistory?.assessments && kathaHistory.assessments.length > 0
      ? kathaHistory.assessments[kathaHistory.assessments.length - 1]
      : null;

  const handleSimulate14DayDrift = async () => {
    setSimulatingDrift(true);
    try {
      await apiPost("/api/kathapulse/stage-cliff");
      await refreshAll();
      setActiveAgentModal("kathapulse");
    } finally {
      setSimulatingDrift(false);
    }
  };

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

  return (
    <div className="space-y-7" data-testid="family-home-view">
      {/* Warm Family Status Hero Card */}
      <section
        data-testid="triage-banner"
        className={`warm-card rounded-3xl border p-6 sm:p-8 transition-all ${statusStyles.wrap}`}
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
                <span className="text-xs font-medium text-[#6B7280]">{memberLocationLine}</span>
                <span className="rounded-full border border-[#DFD8CC] bg-white px-2.5 py-0.5 text-[10px] font-semibold text-[#4B5563]">
                  {livingArrangement === "remote" ? "Remote Care" : "Same Home"}
                </span>
              </div>
              <h1 className="mt-2.5 text-2xl font-bold tracking-tight text-[#1F2937] sm:text-3xl">
                {hero.title}
              </h1>
              <p className="mt-2 text-sm leading-relaxed text-[#4B5563] sm:text-base">{hero.subtitle}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {isDemo && (
              <a
                href={mediaUrl(latestBriefAlert?.action_url || "/api/kathapulse/brief.pdf")}
                target="_blank"
                rel="noreferrer"
                data-testid="download-doctor-summary-btn"
                className="flex items-center gap-2 rounded-2xl bg-[#2E7D5B] px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-[#24664A]"
              >
                <FileText className="h-4 w-4" />
                Download Doctor Summary
              </a>
            )}
            <button
              onClick={() => toggleFocusMode()}
              className={`flex items-center gap-1.5 rounded-2xl border px-4 py-2.5 text-xs font-semibold transition ${
                triage.focus_mode
                  ? "border-[#D6D0C4] bg-white text-[#1F2937] hover:bg-[#F5F2EC]"
                  : "border-[#D97706]/40 bg-amber-50 text-[#B45309]"
              }`}
            >
              {triage.focus_mode ? (
                <BellOff className="h-4 w-4 text-[#2E7D5B]" />
              ) : (
                <BellRing className="h-4 w-4 text-[#D97706]" />
              )}
              {triage.focus_mode ? "Quiet Work Mode On" : "All Updates On"}
            </button>
          </div>
        </div>

        {/* Dynamic Member Quick-Cards: STRICTLY from members[] when is_demo == false */}
        {isDemo ? (
          <div className="mt-6 grid grid-cols-1 gap-3 border-t border-[#ECE7DF] pt-5 sm:grid-cols-3">
            <Link
              href="/amma"
              className="flex items-center justify-between rounded-2xl border border-[#ECE7DF] bg-white/90 px-4 py-3 text-left transition hover:border-[#2E7D5B]/40"
            >
              <div className="flex items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-50 text-[#D97706]">
                  <PhoneCall className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[#1F2937]">Amma (Savitri, 72)</div>
                  <div className="text-[11px] text-[#6B7280]">Vijayawada · Dedicated Voice Kiosk</div>
                </div>
              </div>
              <span className="text-xs font-semibold text-[#2E7D5B]">/amma →</span>
            </Link>

            <Link
              href="/aarav"
              className="flex items-center justify-between rounded-2xl border border-[#ECE7DF] bg-white/90 px-4 py-3 text-left transition hover:border-[#2E7D5B]/40"
            >
              <div className="flex items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                  <Film className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-bold text-[#1F2937]">Aarav (7, Grade 2)</div>
                  <div className="text-[11px] text-[#6B7280]">
                    Bengaluru · {storybooks.length} stories · Kids Cinema
                  </div>
                </div>
              </div>
              <span className="text-xs font-semibold text-[#2E7D5B]">/aarav →</span>
            </Link>

            <div className="flex flex-col justify-between gap-2 rounded-2xl border border-[#ECE7DF] bg-white/90 px-4 py-3 text-left transition hover:border-[#2E7D5B]/40">
              <button
                onClick={() => setActiveAgentModal("kathapulse")}
                className="flex items-center justify-between text-left"
              >
                <div className="flex items-center gap-3">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-[#2E7D5B]">
                    <Heart className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-xs font-bold text-[#1F2937]">Speech Cadence Monitor</div>
                    <div className="text-[11px] text-[#6B7280]">
                      {latestAssessment?.clinical_status_label || "Speech Cadence Stable (Within Personal Baseline)"}
                    </div>
                  </div>
                </div>
                <span className="text-xs font-semibold text-[#2E7D5B]">View →</span>
              </button>
              <button
                type="button"
                onClick={handleSimulate14DayDrift}
                disabled={simulatingDrift}
                data-testid="parent-simulate-14day-drift-btn"
                className="w-full rounded-xl border border-[#D97706]/35 bg-amber-50/80 px-2.5 py-1.5 text-[11px] font-semibold text-[#B45309] transition hover:bg-amber-100 disabled:opacity-60"
              >
                {simulatingDrift ? "Running 14-Day Drift Demo..." : "Simulate 14-Day Speech Drift"}
              </button>
            </div>
          </div>
        ) : (
          <div className="mt-6 border-t border-[#ECE7DF] pt-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold text-[#374151]">
                Your Family Circle ({members.length} member{members.length === 1 ? "" : "s"})
              </span>
              <button
                type="button"
                onClick={() => setEditAllergensOpen(true)}
                data-testid="home-edit-allergens-btn"
                className="flex items-center gap-1.5 rounded-full border border-[#2E7D5B]/35 bg-emerald-50 px-3 py-1 text-[11px] font-semibold text-[#2E7D5B] hover:bg-emerald-100"
              >
                <Edit3 className="h-3 w-3" />
                Edit Allergens &amp; Diet
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {members.map((m) => (
                <div
                  key={m.id}
                  data-testid={`member-card-${m.id}`}
                  className="flex flex-col justify-between gap-2 rounded-2xl border border-[#ECE7DF] bg-white/95 p-4"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <div
                        className={`flex h-9 w-9 items-center justify-center rounded-xl ${
                          m.role === "elder"
                            ? "bg-emerald-50 text-[#2E7D5B]"
                            : "bg-amber-50 text-[#D97706]"
                        }`}
                      >
                        <User className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="text-xs font-bold text-[#1F2937]">
                          {m.name} ({m.age}, {m.gender})
                        </div>
                        <div className="flex items-center gap-1 text-[11px] text-[#6B7280]">
                          <MapPin className="h-3 w-3" />
                          {m.city}{m.state ? `, ${m.state}` : ""}
                        </div>
                      </div>
                    </div>
                    <span className="rounded-full bg-[#FAF8F5] px-2 py-0.5 text-[10px] font-bold uppercase text-[#4B5563]">
                      {m.role}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(m.allergens || []).map((a) => (
                      <span
                        key={a}
                        className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-[#DC2626]"
                      >
                        Allergy: {a}
                      </span>
                    ))}
                    {(m.conditions || []).map((c) => (
                      <span
                        key={c}
                        className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-[#B45309]"
                      >
                        {c}
                      </span>
                    ))}
                    {!(m.allergens?.length || m.conditions?.length) && (
                      <span className="text-[10px] text-[#9CA3AF]">No allergens/conditions listed</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 4 Effortless Consumer Action Cards */}
      <section>
        <div className="mb-3.5 flex items-center justify-between">
          <h2 className="text-base font-bold text-[#1F2937]">How can we help today?</h2>
          <span className="text-xs text-[#6B7280]">
            Private details are blurred automatically before any check
          </span>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {actionCards.map((card) => {
            const Icon = card.icon;
            return (
              <div key={card.key} className="warm-card warm-card-hover flex flex-col justify-between rounded-3xl p-6">
                <div>
                  <div className={`inline-flex h-12 w-12 items-center justify-center rounded-2xl ${card.tint}`}>
                    <Icon className="h-6 w-6" />
                  </div>
                  <h3 className="mt-4 text-lg font-bold text-[#1F2937]">{card.title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-[#57534E]">{card.description}</p>
                </div>
                <div className="mt-5 flex flex-wrap items-center gap-2.5">
                  <button
                    onClick={() => setActiveAgentModal(card.key)}
                    data-testid={`consumer-action-${card.key}`}
                    className="rounded-xl bg-[#1F2937] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#2E7D5B]"
                  >
                    {card.cta}
                  </button>
                  {card.secondaryKey && card.secondaryLabel && (
                    <button
                      onClick={() => setActiveAgentModal(card.secondaryKey!)}
                      className="rounded-xl border border-[#E5DFD5] bg-[#FAF8F5] px-3.5 py-2.5 text-xs font-semibold text-[#4B5563] transition hover:border-[#2E7D5B]/40 hover:text-[#1F2937]"
                    >
                      {card.secondaryLabel}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Plain-English Recent Family Care Notes OR Clean Empty State for Non-Demo Signups */}
      {alerts.length > 0 ? (
        <section className="warm-card rounded-3xl p-6">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-bold text-[#1F2937]">Recent Family Care Notes</h2>
            <span className="text-xs text-[#6B7280]">{alerts.length} update(s)</span>
          </div>
          <div className="space-y-2.5">
            {alerts.slice(0, 4).map((a: any) => (
              <div
                key={a.id}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 ${
                  a.severity === "RED"
                    ? "border-[#FECACA] bg-[#FEF2F2]/70"
                    : "border-[#FDE68A] bg-[#FFFBEB]/70"
                }`}
              >
                <div className="max-w-2xl">
                  <div className="flex items-center gap-2">
                    <span
                      className={`h-2 w-2 rounded-full ${
                        a.severity === "RED" ? "bg-[#DC2626]" : "bg-[#D97706]"
                      }`}
                    />
                    <span className="text-sm font-bold text-[#1F2937]">{a.title}</span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[#4B5563]">{a.detail}</p>
                </div>
                {a.action_url && (
                  <a
                    href={mediaUrl(a.action_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-xl border border-[#2E7D5B]/30 bg-white px-3.5 py-2 text-xs font-semibold text-[#2E7D5B] hover:bg-emerald-50"
                  >
                    Open PDF Summary
                  </a>
                )}
              </div>
            ))}
          </div>
        </section>
      ) : (
        !isDemo && (
          <section
            data-testid="non-demo-empty-state"
            className="warm-card rounded-3xl border border-dashed border-[#D6D0C4] bg-white/80 p-6 text-center"
          >
            <CheckCircle2 className="mx-auto h-8 w-8 text-[#2E7D5B]" />
            <h3 className="mt-2 text-sm font-bold text-[#1F2937]">
              All clear — upload a prescription or hospital bill to run your first safety check
            </h3>
            <p className="mt-1 text-xs text-[#6B7280]">
              Your family space starts completely clean. Alerts, redacted documents, and voice stories will appear here as you use KutumbOS.
            </p>
          </section>
        )
      )}

      {/* Hide Demo Scenario Strip completely when is_demo == false (Zero Demo Leakage Rule) */}
      {isDemo && (
        <section
          data-testid="live-scenarios-bar"
          className="rounded-2xl border border-[#E6E0D6] bg-white/85 px-5 py-3.5 shadow-sm"
        >
          <button
            onClick={() => setScenariosOpen(!scenariosOpen)}
            className="flex w-full items-center justify-between text-left"
          >
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#D97706]" />
              <span className="text-xs font-bold text-[#374151]">Try a Live Family Scenario</span>
              <span className="hidden text-xs text-[#6B7280] sm:inline">
                — 1-click guided walkthroughs using Amma &amp; Aarav&apos;s story
              </span>
            </div>
            {scenariosOpen ? (
              <ChevronUp className="h-4 w-4 text-[#6B7280]" />
            ) : (
              <ChevronDown className="h-4 w-4 text-[#6B7280]" />
            )}
          </button>

          {scenariosOpen && (
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {SCENARIOS.map((sc) => {
                const busy = runningDomino === sc.num;
                return (
                  <button
                    key={sc.num}
                    data-testid={`scenario-btn-${sc.num}`}
                    disabled={runningDomino !== null}
                    onClick={() => triggerDomino(sc.num)}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[#E6E0D6] bg-[#FAF8F5] px-3.5 py-2.5 text-left transition hover:border-[#2E7D5B] hover:bg-emerald-50/40 disabled:opacity-60"
                  >
                    <div>
                      <div className="text-xs font-bold text-[#1F2937]">{sc.label}</div>
                      <div className="text-[11px] text-[#6B7280]">
                        {busy ? "Checking now..." : sc.hint}
                      </div>
                    </div>
                    {busy && <Loader2 className="h-4 w-4 shrink-0 animate-spin text-[#2E7D5B]" />}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      )}

      <EditAllergensModal
        open={editAllergensOpen}
        onClose={() => setEditAllergensOpen(false)}
        members={members}
      />
    </div>
  );
}
