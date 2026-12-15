"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Film,
  HeartHandshake,
  Home,
  Loader2,
  Lock,
  MapPin,
  PhoneCall,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { apiPost } from "@/lib/api";
import {
  ALLERGEN_CHIPS,
  AuthProfile,
  BLOOD_GROUPS,
  CaregiverEntry,
  CONDITION_CHIPS,
  FamilyMember,
  getAuthToken,
  INDIAN_STATES,
  loginJudgeDemo,
  setAuthSession,
} from "@/lib/auth";
import { stopAllVoice } from "@/lib/tts";

function makeMember(
  role: "elder" | "child",
  idx: number,
  baseCity: string,
  baseState: string
): FamilyMember {
  return {
    id: `${role}_${idx}_${Math.random().toString(36).slice(2, 7)}`,
    role,
    name: "",
    age: role === "elder" ? 68 : 8,
    gender: role === "elder" ? "Female" : "Male",
    blood_group: "O+",
    city: baseCity,
    state: baseState,
    allergens: [],
    conditions: [],
    grade: role === "child" ? "Grade 3" : null,
  };
}

export function AuthScreen() {
  const router = useRouter();
  const [tab, setTab] = useState<"signin" | "register">("signin");

  // Sign-In state (pre-filled with both demo credentials so clicking Sign In works immediately with zero friction)
  const [email, setEmail] = useState("rahul@kutumbos.demo");
  const [password, setPassword] = useState("kanuru2026");

  // 4-Step Dynamic Onboarding Wizard state
  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [parentName, setParentName] = useState("");
  const [familyName, setFamilyName] = useState("");
  const [baseCity, setBaseCity] = useState("Hyderabad");
  const [baseState, setBaseState] = useState("Telangana");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [livingArrangement, setLivingArrangement] = useState<"co_located" | "remote">("co_located");
  const [elderCount, setElderCount] = useState<0 | 1 | 2>(1);
  const [childCount, setChildCount] = useState<0 | 1 | 2>(1);
  const [elders, setElders] = useState<FamilyMember[]>([makeMember("elder", 1, "Hyderabad", "Telangana")]);
  const [children, setChildren] = useState<FamilyMember[]>([makeMember("child", 1, "Hyderabad", "Telangana")]);
  const [customInputs, setCustomInputs] = useState<Record<string, string>>({});
  const [caregivers, setCaregivers] = useState<CaregiverEntry[]>([]);

  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [error, setError] = useState("");

  const syncElderCount = (count: 0 | 1 | 2) => {
    setElderCount(count);
    setElders((prev) => {
      const next = prev.slice(0, count);
      while (next.length < count) {
        next.push(makeMember("elder", next.length + 1, baseCity, baseState));
      }
      return next;
    });
  };

  const syncChildCount = (count: 0 | 1 | 2) => {
    setChildCount(count);
    setChildren((prev) => {
      const next = prev.slice(0, count);
      while (next.length < count) {
        next.push(makeMember("child", next.length + 1, baseCity, baseState));
      }
      return next;
    });
  };

  const updateMember = (
    role: "elder" | "child",
    idx: number,
    patch: Partial<FamilyMember>
  ) => {
    const setter = role === "elder" ? setElders : setChildren;
    setter((prev) => prev.map((m, i) => (i === idx ? { ...m, ...patch } : m)));
  };

  const toggleChip = (
    role: "elder" | "child",
    idx: number,
    field: "allergens" | "conditions",
    val: string
  ) => {
    const setter = role === "elder" ? setElders : setChildren;
    setter((prev) =>
      prev.map((m, i) => {
        if (i !== idx) return m;
        const exists = m[field].includes(val);
        return {
          ...m,
          [field]: exists ? m[field].filter((x) => x !== val) : [...m[field], val],
        };
      })
    );
  };

  const addCustomTag = (role: "elder" | "child", idx: number, memberId: string) => {
    const raw = (customInputs[memberId] || "").trim();
    if (!raw) return;
    const setter = role === "elder" ? setElders : setChildren;
    setter((prev) =>
      prev.map((m, i) => {
        if (i !== idx) return m;
        if (m.allergens.includes(raw)) return m;
        return { ...m, allergens: [...m.allergens, raw] };
      })
    );
    setCustomInputs((prev) => ({ ...prev, [memberId]: "" }));
  };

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

  const goNextStep = () => {
    setError("");
    if (step === 1) {
      if (!parentName.trim() || !familyName.trim() || !regEmail.trim() || regPassword.length < 4) {
        setError("Please fill Parent Name, Family Name, Email, and Password (min 4 chars).");
        return;
      }
      // Sync base city/state into members if co-located or untouched
      setElders((prev) =>
        prev.map((m) => ({ ...m, city: m.city || baseCity, state: m.state || baseState }))
      );
      setChildren((prev) =>
        prev.map((m) => ({ ...m, city: m.city || baseCity, state: m.state || baseState }))
      );
      setStep(2);
    } else if (step === 2) {
      if (livingArrangement === "co_located") {
        setElders((prev) => prev.map((m) => ({ ...m, city: baseCity, state: baseState })));
        setChildren((prev) => prev.map((m) => ({ ...m, city: baseCity, state: baseState })));
      }
      setStep(3);
    } else if (step === 3) {
      if (elderCount + childCount < 1) {
        setError("Please add at least 1 Elder or Child to your family circle.");
        return;
      }
      const allM = [...elders, ...children];
      if (allM.some((m) => !m.name.trim())) {
        setError("Please enter a name for every selected family member.");
        return;
      }
      setStep(4);
    }
  };

  const handleSignupSubmit = async () => {
    setError("");
    setBusy(true);
    try {
      const membersPayload = [...elders, ...children].map((m) => ({
        ...m,
        name: m.name.trim(),
        city: livingArrangement === "co_located" ? baseCity.trim() : (m.city.trim() || baseCity.trim()),
        state: livingArrangement === "co_located" ? baseState : (m.state || baseState),
      }));
      const caregiversPayload = caregivers.filter((c) => c.name.trim().length > 0).slice(0, 3);
      const res = await apiPost<{ token: string; profile: AuthProfile }>("/api/auth/signup", {
        parent_name: parentName.trim(),
        family_name: familyName.trim(),
        city: baseCity.trim() || "Hyderabad",
        state: baseState,
        email: regEmail.trim(),
        password: regPassword,
        living_arrangement: livingArrangement,
        members: membersPayload,
        caregivers: caregiversPayload,
      });
      setAuthSession(res.token, res.profile);
      stopAllVoice();
      router.push("/parent");
    } catch (err: any) {
      setError(
        err?.message?.includes("409")
          ? "That email is already registered — please switch to Sign In."
          : "Could not create your family account. Please check all fields."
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
      <div className="pointer-events-none absolute -top-32 left-1/2 h-96 w-[38rem] -translate-x-1/2 rounded-full bg-emerald-500/10 blur-3xl" />
      <div className="pointer-events-none absolute bottom-0 right-0 h-80 w-80 rounded-full bg-cyan-500/10 blur-3xl" />

      <div className={`relative z-10 w-full space-y-6 ${tab === "register" ? "max-w-2xl" : "max-w-md"}`}>
        {/* Brand Header */}
        <div className="text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500/15 ring-1 ring-emerald-400/40">
            <HeartHandshake className="h-7 w-7 text-emerald-400" />
          </div>
          <h1 className="mt-4 text-2xl font-black tracking-tight text-white sm:text-3xl">
            KutumbOS
          </h1>
          <p className="mt-1.5 text-xs font-medium text-slate-400">
            Privacy-First Multi-Agent Indian Family OS · Hybrid Qdrant RAG + Gemini 4 Hydrogen
          </p>
        </div>

        {/* Prominent One-Click Judge Demo Access Card */}
        <div className="rounded-3xl border border-emerald-500/35 bg-gradient-to-br from-emerald-950/60 via-[#0F172A] to-[#0B1220] p-5 shadow-2xl">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[11px] font-bold text-emerald-300">
              <Sparkles className="h-3 w-3" />
              Pre-Seeded Sharma Demo Family (Remote Care)
            </span>
            <span className="text-[11px] font-medium text-slate-400">
              Savitri Devi (Vijayawada) · Aarav (Bengaluru)
            </span>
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

        {/* Sign In / 4-Step Dynamic Family Onboarding Card */}
        <div className="rounded-3xl border border-slate-800 bg-[#0F1624]/95 p-6 shadow-2xl">
          <div className="grid grid-cols-2 gap-1.5 rounded-2xl bg-slate-950/90 p-1">
            <button
              type="button"
              onClick={() => {
                setTab("signin");
                setError("");
              }}
              className={`rounded-xl py-2 text-xs font-bold transition ${
                tab === "signin" ? "bg-slate-800 text-white shadow" : "text-slate-400 hover:text-slate-200"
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
              data-testid="tab-create-family"
              className={`rounded-xl py-2 text-xs font-bold transition ${
                tab === "register" ? "bg-slate-800 text-white shadow" : "text-slate-400 hover:text-slate-200"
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
            <div className="mt-5 space-y-4">
              {/* Step Indicator */}
              <div className="grid grid-cols-4 gap-2 text-[11px]">
                {[
                  [1, "Account"],
                  [2, "Living Setup"],
                  [3, "Members"],
                  [4, "Caregivers"],
                ].map(([n, lbl]) => {
                  const active = step === n;
                  const done = step > (n as number);
                  return (
                    <div
                      key={n}
                      className={`flex items-center justify-center gap-1.5 rounded-xl border py-1.5 font-bold ${
                        active
                          ? "border-emerald-400/60 bg-emerald-500/15 text-emerald-300"
                          : done
                          ? "border-emerald-500/30 bg-emerald-950/30 text-emerald-400"
                          : "border-slate-800 bg-slate-950/70 text-slate-500"
                      }`}
                    >
                      {done ? <Check className="h-3 w-3" /> : <span>{n}.</span>}
                      <span>{lbl}</span>
                    </div>
                  );
                })}
              </div>

              {/* STEP 1: Account */}
              {step === 1 && (
                <div className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300">Parent Name *</label>
                      <input
                        value={parentName}
                        onChange={(e) => setParentName(e.target.value)}
                        placeholder="Priya Rao"
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300">Family Name *</label>
                      <input
                        value={familyName}
                        onChange={(e) => setFamilyName(e.target.value)}
                        placeholder="Rao Family Circle"
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300">Base City *</label>
                      <input
                        value={baseCity}
                        onChange={(e) => setBaseCity(e.target.value)}
                        placeholder="Hyderabad"
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300">Base State *</label>
                      <select
                        value={baseState}
                        onChange={(e) => setBaseState(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                      >
                        {INDIAN_STATES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300">Email *</label>
                      <input
                        type="email"
                        value={regEmail}
                        onChange={(e) => setRegEmail(e.target.value)}
                        placeholder="priya@example.com"
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300">Password *</label>
                      <input
                        type="password"
                        value={regPassword}
                        onChange={(e) => setRegPassword(e.target.value)}
                        placeholder="Min 4 characters"
                        className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white outline-none focus:border-emerald-400"
                      />
                    </div>
                  </div>
                </div>
              )}

              {/* STEP 2: Living Arrangement */}
              {step === 2 && (
                <div className="space-y-3">
                  <p className="text-xs text-slate-300">
                    How does your family live? This personalizes safety monitoring, weather checks, and home twin views.
                  </p>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <button
                      type="button"
                      onClick={() => setLivingArrangement("co_located")}
                      className={`rounded-2xl border p-4 text-left transition ${
                        livingArrangement === "co_located"
                          ? "border-emerald-400 bg-emerald-500/15"
                          : "border-slate-700 bg-slate-950/70 hover:border-slate-500"
                      }`}
                    >
                      <Home className="h-5 w-5 text-emerald-400" />
                      <div className="mt-2 text-xs font-extrabold text-white">
                        Living Together in Same Home (Co-located)
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400">
                        Shared city &amp; state auto-filled for all family members ({baseCity}, {baseState}).
                      </p>
                    </button>
                    <button
                      type="button"
                      onClick={() => setLivingArrangement("remote")}
                      className={`rounded-2xl border p-4 text-left transition ${
                        livingArrangement === "remote"
                          ? "border-cyan-400 bg-cyan-500/15"
                          : "border-slate-700 bg-slate-950/70 hover:border-slate-500"
                      }`}
                    >
                      <MapPin className="h-5 w-5 text-cyan-400" />
                      <div className="mt-2 text-xs font-extrabold text-white">
                        Living Separately / Remote Care (Different Cities)
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400">
                        Set each elder&apos;s and child&apos;s city &amp; state individually for accurate weather &amp; schemes.
                      </p>
                    </button>
                  </div>
                </div>
              )}

              {/* STEP 3: Family Members */}
              {step === 3 && (
                <div className="space-y-4 max-h-[54vh] overflow-y-auto pr-1">
                  <div className="grid grid-cols-2 gap-3 rounded-2xl border border-slate-800 bg-slate-950/70 p-3">
                    <div>
                      <div className="text-[11px] font-bold text-slate-300">Grandparents / Elders</div>
                      <div className="mt-1.5 flex gap-1.5">
                        {([0, 1, 2] as const).map((n) => (
                          <button
                            key={n}
                            type="button"
                            onClick={() => syncElderCount(n)}
                            className={`flex-1 rounded-lg py-1.5 text-xs font-extrabold ${
                              elderCount === n
                                ? "bg-emerald-500 text-slate-950"
                                : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                            }`}
                          >
                            {n}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div>
                      <div className="text-[11px] font-bold text-slate-300">Children</div>
                      <div className="mt-1.5 flex gap-1.5">
                        {([0, 1, 2] as const).map((n) => (
                          <button
                            key={n}
                            type="button"
                            onClick={() => syncChildCount(n)}
                            className={`flex-1 rounded-lg py-1.5 text-xs font-extrabold ${
                              childCount === n
                                ? "bg-amber-500 text-slate-950"
                                : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                            }`}
                          >
                            {n}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>

                  {[
                    ...elders.map((m, idx) => ({ m, idx, role: "elder" as const })),
                    ...children.map((m, idx) => ({ m, idx, role: "child" as const })),
                  ].map(({ m, idx, role }) => (
                    <div
                      key={m.id}
                      className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                            role === "elder"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-amber-500/20 text-amber-300"
                          }`}
                        >
                          {role === "elder" ? `Elder #${idx + 1}` : `Child #${idx + 1}`}
                        </span>
                      </div>

                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                        <input
                          value={m.name}
                          onChange={(e) => updateMember(role, idx, { name: e.target.value })}
                          placeholder={role === "elder" ? "e.g., Padma Devi" : "e.g., Kabir"}
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white outline-none focus:border-emerald-400"
                        />
                        <input
                          type="number"
                          min={0}
                          max={120}
                          value={m.age}
                          onChange={(e) => updateMember(role, idx, { age: Number(e.target.value) || 0 })}
                          placeholder="Age"
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white outline-none focus:border-emerald-400"
                        />
                        <select
                          value={m.gender}
                          onChange={(e) =>
                            updateMember(role, idx, { gender: e.target.value as "Male" | "Female" })
                          }
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white outline-none"
                        >
                          <option value="Female">Female</option>
                          <option value="Male">Male</option>
                        </select>
                        <select
                          value={m.blood_group || "O+"}
                          onChange={(e) => updateMember(role, idx, { blood_group: e.target.value })}
                          aria-label="Blood Group"
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white outline-none"
                        >
                          {BLOOD_GROUPS.map((bg) => (
                            <option key={bg} value={bg}>
                              Blood: {bg}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        <input
                          value={livingArrangement === "co_located" ? baseCity : m.city}
                          disabled={livingArrangement === "co_located"}
                          onChange={(e) => updateMember(role, idx, { city: e.target.value })}
                          placeholder="City"
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white disabled:opacity-60"
                        />
                        <select
                          value={livingArrangement === "co_located" ? baseState : m.state}
                          disabled={livingArrangement === "co_located"}
                          onChange={(e) => updateMember(role, idx, { state: e.target.value })}
                          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white disabled:opacity-60"
                        >
                          {INDIAN_STATES.map((st) => (
                            <option key={st} value={st}>
                              {st}
                            </option>
                          ))}
                        </select>
                      </div>

                      {/* Allergens Quick-Toggle Chips */}
                      <div>
                        <div className="mb-1 text-[10px] font-semibold uppercase text-slate-400">
                          Allergens (Tap to Toggle)
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {ALLERGEN_CHIPS.map((alg) => {
                            const on = m.allergens.includes(alg);
                            return (
                              <button
                                key={alg}
                                type="button"
                                onClick={() => toggleChip(role, idx, "allergens", alg)}
                                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold transition ${
                                  on
                                    ? "bg-rose-500 text-white"
                                    : "border border-slate-700 bg-slate-900 text-slate-300 hover:border-rose-400"
                                }`}
                              >
                                {alg}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      {/* Health / Dietary Conditions Chips */}
                      <div>
                        <div className="mb-1 text-[10px] font-semibold uppercase text-slate-400">
                          Health &amp; Dietary Conditions
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {CONDITION_CHIPS.map((cond) => {
                            const on = m.conditions.includes(cond);
                            return (
                              <button
                                key={cond}
                                type="button"
                                onClick={() => toggleChip(role, idx, "conditions", cond)}
                                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold transition ${
                                  on
                                    ? "bg-amber-500 text-slate-950"
                                    : "border border-slate-700 bg-slate-900 text-slate-300 hover:border-amber-400"
                                }`}
                              >
                                {cond}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      {/* Custom allergen/diet tag input */}
                      <div className="flex gap-1.5">
                        <input
                          value={customInputs[m.id] || ""}
                          onChange={(e) =>
                            setCustomInputs((prev) => ({ ...prev, [m.id]: e.target.value }))
                          }
                          placeholder="Add custom allergen (e.g., Sesame, Mustard)..."
                          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-white outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => addCustomTag(role, idx, m.id)}
                          className="rounded-lg bg-slate-800 px-2.5 py-1 text-[11px] font-bold text-emerald-300 hover:bg-slate-700"
                        >
                          + Add
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* STEP 4: Optional Caregivers / Backup Contacts */}
              {step === 4 && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-200">
                      <Users className="h-4 w-4 text-emerald-400" />
                      Optional Household Help / Backup Contacts (0–3)
                    </div>
                    {caregivers.length < 3 && (
                      <button
                        type="button"
                        onClick={() =>
                          setCaregivers((prev) => [
                            ...prev,
                            { name: "", role: "Home Attendant", phone: "" },
                          ])
                        }
                        className="flex items-center gap-1 rounded-lg bg-emerald-500/20 px-2.5 py-1 text-[11px] font-bold text-emerald-300 hover:bg-emerald-500/30"
                      >
                        <Plus className="h-3 w-3" /> Add Contact
                      </button>
                    )}
                  </div>

                  {caregivers.length === 0 ? (
                    <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-950/60 p-4 text-center text-xs text-slate-400">
                      No caregivers added yet — you can skip this step or add up to 3 helpers/backup neighbors anytime.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {caregivers.map((cg, idx) => (
                        <div
                          key={idx}
                          className="grid grid-cols-1 gap-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3 sm:grid-cols-12"
                        >
                          <input
                            value={cg.name}
                            onChange={(e) =>
                              setCaregivers((prev) =>
                                prev.map((x, i) => (i === idx ? { ...x, name: e.target.value } : x))
                              )
                            }
                            placeholder="Contact Name"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white sm:col-span-4"
                          />
                          <select
                            value={cg.role}
                            onChange={(e) =>
                              setCaregivers((prev) =>
                                prev.map((x, i) =>
                                  i === idx
                                    ? { ...x, role: e.target.value as CaregiverEntry["role"] }
                                    : x
                                )
                              )
                            }
                            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white sm:col-span-4"
                          >
                            <option value="Home Attendant">Home Attendant</option>
                            <option value="Cook">Cook</option>
                            <option value="School Van / Driver">School Van / Driver</option>
                            <option value="Backup Neighbor">Backup Neighbor</option>
                            <option value="Family Doctor">Family Doctor</option>
                          </select>
                          <input
                            value={cg.phone}
                            onChange={(e) =>
                              setCaregivers((prev) =>
                                prev.map((x, i) => (i === idx ? { ...x, phone: e.target.value } : x))
                              )
                            }
                            placeholder="Phone"
                            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white sm:col-span-3"
                          />
                          <button
                            type="button"
                            onClick={() => setCaregivers((prev) => prev.filter((_, i) => i !== idx))}
                            className="flex items-center justify-center rounded-lg bg-rose-950/60 text-rose-300 hover:bg-rose-900 sm:col-span-1"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Wizard Footer Buttons */}
              <div className="flex items-center justify-between gap-3 pt-2">
                {step > 1 ? (
                  <button
                    type="button"
                    onClick={() => setStep((s) => (s - 1) as 1 | 2 | 3 | 4)}
                    className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-4 py-2.5 text-xs font-bold text-slate-200 hover:bg-slate-800"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Back
                  </button>
                ) : (
                  <div />
                )}

                {step < 4 ? (
                  <button
                    type="button"
                    onClick={goNextStep}
                    data-testid="wizard-next-btn"
                    className="flex items-center gap-1.5 rounded-xl bg-emerald-500 px-5 py-2.5 text-xs font-extrabold text-slate-950 hover:bg-emerald-400"
                  >
                    Continue
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={handleSignupSubmit}
                    disabled={busy}
                    data-testid="wizard-submit-btn"
                    className="flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-xs font-extrabold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
                  >
                    {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />}
                    Create Isolated Family Space
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
