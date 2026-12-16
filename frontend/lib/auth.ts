"use client";

import { API_BASE } from "@/lib/api";

export interface FamilyMember {
  id: string;
  role: "elder" | "child" | "adult";
  name: string;
  age: number;
  gender: "Male" | "Female";
  blood_group?: string;
  city: string;
  state: string;
  allergens: string[];
  conditions: string[];
  grade?: string | null;
}

export interface CaregiverEntry {
  id?: string;
  name: string;
  role: "Home Attendant" | "Cook" | "School Van / Driver" | "Backup Neighbor" | "Family Doctor";
  phone: string;
}

export const BLOOD_GROUPS = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"];

export interface AuthProfile {
  user_id: string;
  parent_name: string;
  family_name: string;
  city: string;
  state: string;
  email: string;
  is_demo: boolean;
  living_arrangement: "co_located" | "remote";
  members: FamilyMember[];
  caregivers: CaregiverEntry[];
}

export const INDIAN_STATES = [
  "Andhra Pradesh",
  "Telangana",
  "Karnataka",
  "Tamil Nadu",
  "Maharashtra",
  "Kerala",
  "Delhi",
  "Gujarat",
  "West Bengal",
  "Uttar Pradesh",
  "Rajasthan",
  "Punjab",
  "Haryana",
  "Madhya Pradesh",
  "Bihar",
  "Odisha",
  "Assam",
  "Jharkhand",
  "Chhattisgarh",
  "Uttarakhand",
  "Himachal Pradesh",
  "Goa",
  "Jammu and Kashmir",
  "Chandigarh",
];

export const ALLERGEN_CHIPS = [
  "Peanuts",
  "Tree Nuts",
  "Milk/Dairy",
  "Eggs",
  "Wheat/Gluten",
  "Soy",
  "Fish",
  "Shellfish",
];

export const CONDITION_CHIPS = [
  "Type 2 Diabetes",
  "Hypertension",
  "Mild Asthma",
  "Kidney / Low-Sodium",
];

const TOKEN_KEY = "kutumbos_auth_token";
const PROFILE_KEY = "kutumbos_auth_profile";

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getAuthProfile(): AuthProfile | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(PROFILE_KEY);
    return raw ? (JSON.parse(raw) as AuthProfile) : null;
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, profile: AuthProfile): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
    window.localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
  } catch {
    // ignore storage quota errors
  }
}

export function updateCachedProfile(profile: AuthProfile): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(PROFILE_KEY, JSON.stringify(profile));
  } catch {
    // ignore
  }
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(PROFILE_KEY);
  } catch {
    // ignore
  }
}

/**
 * QR Pairing Safeguard: if `/amma?token=<signed_family_token>` is opened on a phone,
 * persist the signed family token immediately and verify it cleanly with zero login wall.
 */
export async function hydrateTokenFromQuery(): Promise<AuthProfile | null> {
  if (typeof window === "undefined") return null;
  const params = new URLSearchParams(window.location.search);
  const queryToken = params.get("token");
  const token = queryToken || getAuthToken();
  if (!token) return null;

  try {
    const res = await fetch(`${API_BASE}/api/auth/me?token=${encodeURIComponent(token)}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (res.ok) {
      const data = await res.json();
      if (data?.profile) {
        setAuthSession(token, data.profile as AuthProfile);
        return data.profile as AuthProfile;
      }
    }
  } catch {
    // offline resilience: keep cached profile if present
  }
  return getAuthProfile();
}

export async function loginJudgeDemo(): Promise<{ token: string; profile: AuthProfile }> {
  const res = await fetch(`${API_BASE}/api/auth/demo`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    throw new Error("Could not initialize Demo Family session.");
  }
  const data = (await res.json()) as { token: string; profile: AuthProfile };
  setAuthSession(data.token, data.profile);
  return data;
}
