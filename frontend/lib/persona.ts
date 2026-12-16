"use client";

import type { AuthProfile, FamilyMember } from "@/lib/auth";

export interface TimeGreetingInfo {
  slot: "morning" | "afternoon" | "evening" | "night";
  briefingTitle: string;
  greetingEn: string;
  greetingHi: string;
  greetingTe: string;
}

export function getIstTimeGreeting(date = new Date()): TimeGreetingInfo {
  const istStr = date.toLocaleString("en-US", { timeZone: "Asia/Kolkata", hour12: false, hour: "numeric" });
  const hr = Number.parseInt(istStr, 10) || date.getHours();
  if (hr >= 5 && hr < 12) {
    return {
      slot: "morning",
      briefingTitle: "Morning Briefing",
      greetingEn: "Good morning",
      greetingHi: "सुप्रभात",
      greetingTe: "శుభోదయం",
    };
  }
  if (hr >= 12 && hr < 17) {
    return {
      slot: "afternoon",
      briefingTitle: "Afternoon Briefing",
      greetingEn: "Good afternoon",
      greetingHi: "शुभ दोपहर",
      greetingTe: "శుభ మధ్యాహ్నం",
    };
  }
  if (hr >= 17 && hr < 21) {
    return {
      slot: "evening",
      briefingTitle: "Evening Briefing",
      greetingEn: "Good evening",
      greetingHi: "शुभ संध्या",
      greetingTe: "శుభ సాయంత్రం",
    };
  }
  return {
    slot: "night",
    briefingTitle: "Night Briefing",
    greetingEn: "Good evening",
    greetingHi: "शुभ रात्रि",
    greetingTe: "శుభ రాత్రి",
  };
}

export interface PersonaDisplayNames {
  isDemo: boolean;
  elderName: string;
  elderGender: "Male" | "Female";
  elderHonorific: Record<"en-IN" | "hi-IN" | "te-IN", string>;
  elderKioskLabel: string;
  childName: string;
  hasChild: boolean;
  childKioskLabel: string;
  parentName: string;
  emergencyContactName: string;
  circleSubtitle: string;
}

export function resolvePersonaDisplay(
  profile?: Partial<AuthProfile> | null,
  membersOverride?: FamilyMember[]
): PersonaDisplayNames {
  const isDemo = profile ? profile.is_demo !== false : true;
  if (isDemo) {
    return {
      isDemo: true,
      elderName: "Savitri Devi",
      elderGender: "Female",
      elderHonorific: { "en-IN": "Amma", "hi-IN": "अम्मा", "te-IN": "అమ్మా" },
      elderKioskLabel: "Amma's Voice Kiosk",
      childName: "Aarav",
      hasChild: true,
      childKioskLabel: "Aarav's Storybook Tablet",
      parentName: profile?.parent_name || "Rahul",
      emergencyContactName: "Rahul",
      circleSubtitle: `${profile?.parent_name || "Rahul"} · Circle of care for Amma & Aarav`,
    };
  }

  const members = membersOverride || profile?.members || [];
  const elder = members.find((m) => m.role === "elder") || members[0];
  const child = members.find((m) => m.role === "child");
  const elderName = elder?.name?.trim() || profile?.parent_name?.trim() || "Family Elder";
  const elderGender: "Male" | "Female" = elder?.gender === "Male" ? "Male" : "Female";
  const childName = child?.name?.trim() || "";
  const parentName = profile?.parent_name?.trim() || "Caregiver";
  const caregivers = profile?.caregivers || [];
  const emergencyContactName = caregivers[0]?.name?.trim() || parentName;

  const elderHonorific: Record<"en-IN" | "hi-IN" | "te-IN", string> =
    elderGender === "Male"
      ? { "en-IN": elderName, "hi-IN": `${elderName} जी`, "te-IN": `${elderName} గారు` }
      : { "en-IN": elderName, "hi-IN": elderName, "te-IN": elderName };

  const namesSummary = [elder?.name, child?.name].filter(Boolean).join(" & ");
  return {
    isDemo: false,
    elderName,
    elderGender,
    elderHonorific,
    elderKioskLabel: `${elderName}'s Voice Kiosk`,
    childName,
    hasChild: Boolean(childName),
    childKioskLabel: childName ? `${childName}'s Storybook Tablet` : "Family Storybook & KidsFit",
    parentName,
    emergencyContactName,
    circleSubtitle: `${parentName}${namesSummary ? ` · Care circle for ${namesSummary}` : ""}`,
  };
}
