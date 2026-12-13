"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Film,
  HeartHandshake,
  Loader2,
  Lock,
  PhoneCall,
  ShieldCheck,
  Sparkles,
  UserPlus,
} from "lucide-react";
import { apiPost } from "@/lib/api";
import { AuthProfile, getAuthToken, loginJudgeDemo, setAuthSession } from "@/lib/auth";
import { stopAllVoice } from "@/lib/tts";

export function AuthScreen() {
  const router = useRouter();
  const [tab, setTab] = useState<"signin" | "register">("signin");

  // Sign-In state
  const [email, setEmail] = useState("rahul@kutumbos.demo");
  const [password, setPassword] = useState("");

  // Register state
  const [parentName, setParentName] = useState("");
  const [familyName, setFamilyName] = useState("");
  const [city, setCity] = useState("Vijayawada");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");

  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [error, setError] = useState("");

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await apiPost<{ token: string; profile: AuthProfile }>("/api/auth/login", {
        email: email.trim(),
        password,
      });
      setAuthSession(res.token, res.profile);
      stopAllVoice();
      router.push("/parent");
    } catch (err: any) {
      setError(err?.message?.includes("401") ? "Invalid email or password." : "Could not sign in right now.");
    } finally {
      setBusy(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await apiPost<{ token: string; profile: AuthProfile }>("/api/auth/register", {
        parent_name: parentName.trim(),
        family_name: familyName.trim(),
        city: city.trim() || "Vijayawada",
        email: regEmail.trim(),
        password: regPassword,
      });
      setAuthSession(res.token, res.profile);
      stopAllVoice();
      router.push("/parent");
    } catch (err: any) {
      setError(
        err?.message?.includes("409")
          ? "That email is already registered — please switch to Sign In."
          : "Please check all fields (password min 4 characters)."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleJudgeDemo = async (targetRoute: "/parent" | "/amma" | "/aarav" = "/parent") => {
    setError("");
    setDemoBusy(true);
    try {
      const { token } = await loginJudgeDemo();
      stopAllVoice();
      if (targetRoute === "/amma" || targetRoute === "/aarav") {
        router.push(`${targetRoute}?token=${encodeURIComponent(token)}`);
      } else {
        router.push(targetRoute);
      }
    } catch {
      setError("Backend is starting up — please tap One-Click Judge Demo Access again in a moment.");
    } finally {
      setDemoBusy(false);
    }
  };

  const handlePortalLaunch = async (target: "/parent" | "/amma" | "/aarav") => {
    const existing = getAuthToken();
    if (existing) {
      stopAllVoice();
      router.push(target === "/parent" ? target : `${target}?token=${encodeURIComponent(existing)}`);
      return;
    }
    await handleJudgeDemo(target);
  };

  return (
    <div
      data-testid="auth-screen"
      className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#090D16] px-4 py-10 text-slate-100"
    >
      {/* Subtle obsidian aurora accents */}
      <div className="pointer-events-none absolute -top-32 left-1/2 h-96 w-[38rem] -translate-x-1/2 rounded-full bg-emerald-500/10 blur-3xl" />
      <div className="pointer-events-none absolute bottom-0 right-0 h-80 w-80 rounded-full bg-cyan-500/10 blur-3xl" />

      <div className="relative z-10 w-full max-w-md space-y-6">
        {/* Brand Header */}
        <div className="text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500/15 ring-1 ring-emerald-400/40">
            <HeartHandshake className="h-7 w-7 text-emerald-400" />
          </div>
          <h1 className="mt-4 text-2xl font-black tracking-tight text-white sm:text-3xl">
            KutumbOS
          </h1>
          <p className="mt-1.5 text-xs font-medium text-slate-400">
            Privacy-First Multi-Agent AI Family Operating System · AWS Bedrock + Edge Vision
          </p>
        </div>

        {/* Prominent One-Click Judge Demo Access Card */}
        <div className="rounded-3xl border border-emerald-500/35 bg-gradient-to-br from-emerald-950/60 via-[#0F172A] to-[#0B1220] p-5 shadow-2xl">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[11px] font-bold text-emerald-300">
              <Sparkles className="h-3 w-3" />
              Pre-Seeded Kanuru Demo Family
            </span>
            <span className="text-[11px] font-medium text-slate-400">Rahul · Savitri Devi · Aarav</span>
          </div>
          <button
            type="button"
            onClick={() => handleJudgeDemo("/parent")}
            disabled={demoBusy}
            data-testid="judge-demo-access-btn"
            className="mt-3.5 flex w-full items-center justify-center gap-2 rounded-2xl bg-emerald-500 px-5 py-3.5 text-sm font-extrabold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:bg-emerald-400 disabled:opacity-60"
          >
            {demoBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
            One-Click Judge Demo Access
            <ArrowRight className="h-4 w-4" />
          </button>

          {/* Quick-Launch Portal Pills */}
          <div className="mt-3.5 grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={() => handlePortalLaunch("/parent")}
              data-testid="quick-portal-parent"
              className="flex flex-col items-center gap-1 rounded-xl border border-slate-700/80 bg-slate-900/70 px-2 py-2.5 text-[11px] font-semibold text-slate-200 transition hover:border-emerald-400/50 hover:text-white"
            >
              <HeartHandshake className="h-3.5 w-3.5 text-emerald-400" />
              Parent Dashboard
            </button>
            <button
              type="button"
              onClick={() => handlePortalLaunch("/amma")}
              data-testid="quick-portal-amma"
              className="flex flex-col items-center gap-1 rounded-xl border border-slate-700/80 bg-slate-900/70 px-2 py-2.5 text-[11px] font-semibold text-slate-200 transition hover:border-amber-400/50 hover:text-white"
            >
              <PhoneCall className="h-3.5 w-3.5 text-amber-400" />
              Amma Kiosk
            </button>
            <button
              type="button"
              onClick={() => handlePortalLaunch("/aarav")}
              data-testid="quick-portal-aarav"
              className="flex flex-col items-center gap-1 rounded-xl border border-slate-700/80 bg-slate-900/70 px-2 py-2.5 text-[11px] font-semibold text-slate-200 transition hover:border-cyan-400/50 hover:text-white"
            >
              <Film className="h-3.5 w-3.5 text-cyan-400" />
              Aarav Tablet
            </button>
          </div>
        </div>

        {/* Sign In / Create Family Account Card */}
        <div className="rounded-3xl border border-slate-800 bg-[#0F1624]/95 p-6 shadow-2xl">
          <div className="grid grid-cols-2 gap-1.5 rounded-2xl bg-slate-950/90 p-1">
            <button
              type="button"
              onClick={() => {
                setTab("signin");
                setError("");
              }}
              className={`rounded-xl py-2 text-xs font-bold transition ${
                tab === "signin"
                  ? "bg-slate-800 text-white shadow"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setTab("register");
                setError("");
              }}
              className={`rounded-xl py-2 text-xs font-bold transition ${
                tab === "register"
                  ? "bg-slate-800 text-white shadow"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Create Family Account
            </button>
          </div>

          {error && (
            <div className="mt-4 rounded-xl border border-rose-500/40 bg-rose-950/50 px-3 py-2 text-xs font-medium text-rose-200">
              {error}
            </div>
          )}

          {tab === "signin" ? (
            <form onSubmit={handleSignIn} className="mt-4 space-y-3.5">
              <div>
                <label className="block text-[11px] font-semibold text-slate-300">Family Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="rahul@kutumbos.demo"
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-xs text-white outline-none focus:border-emerald-400"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password (demo: kanuru2026)"
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-xs text-white outline-none focus:border-emerald-400"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-100 py-2.5 text-xs font-extrabold text-slate-950 transition hover:bg-white disabled:opacity-60"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-3.5 w-3.5" />}
                Sign In to Family Space
              </button>
            </form>
          ) : (
            <form onSubmit={handleRegister} className="mt-4 space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300">Parent Name</label>
                  <input
                    type="text"
                    required
                    value={parentName}
                    onChange={(e) => setParentName(e.target.value)}
                    placeholder="Priya Rao"
                    className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300">City</label>
                  <input
                    type="text"
                    required
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="Vijayawada"
                    className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                  />
                </div>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300">Family Name</label>
                <input
                  type="text"
                  required
                  value={familyName}
                  onChange={(e) => setFamilyName(e.target.value)}
                  placeholder="Rao Family Circle"
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300">Email</label>
                <input
                  type="email"
                  required
                  value={regEmail}
                  onChange={(e) => setRegEmail(e.target.value)}
                  placeholder="priya@example.com"
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300">Password</label>
                <input
                  type="password"
                  required
                  minLength={4}
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  placeholder="Minimum 4 characters"
                  className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-500 py-2.5 text-xs font-extrabold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-60"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-3.5 w-3.5" />}
                Create Family Account
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
