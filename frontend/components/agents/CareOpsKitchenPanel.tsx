"use client";

import { useEffect, useState } from "react";
import { Camera, Clock, ShieldCheck, UtensilsCrossed, Users } from "lucide-react";
import { apiGet, apiPost, apiPostForm } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";

export function CareOpsKitchenPanel() {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const [feed, setFeed] = useState<any[]>([]);
  const [mealPlan, setMealPlan] = useState<any>(null);
  const [ingredientsText, setIngredientsText] = useState(
    "Fresh Spinach (Palak), Yellow Moong Dal, Paneer, Steel-cut Oats, Curd, Cucumber, Bananas, Peanut Chutney"
  );
  const [busy, setBusy] = useState(false);

  const loadFeed = async () => {
    const res = await apiGet<{ feed: any[]; kitchen_plan: any }>("/api/careops/feed");
    setFeed(res.feed || []);
    if (res.kitchen_plan) setMealPlan(res.kitchen_plan);
  };

  useEffect(() => {
    loadFeed().catch(() => {});
  }, []);

  const simulateDelay = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/careops/checkin", {
        actor: "School Van #4 (Aarav)",
        message: "Aarav school pickup van stuck in Outer Ring Road traffic",
        delay_minutes: 22,
      });
      setFeed(res.feed || []);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const generateMeal = async () => {
    setBusy(true);
    try {
      const items = ingredientsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await apiPost<any>("/api/kitchen/plan", { ingredients: items });
      setMealPlan(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleFridgePhoto = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("image", file);
      const res = await apiPostForm<any>("/api/kitchen/scan-fridge", fd);
      setMealPlan(res);
      await refreshAll();
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-5">
      {/* Caregiver Check-In Audit */}
      <div>
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-orange-300">
            <Users className="h-4 w-4" />
            CareOps — Human-in-the-Loop Caregiver Audit (Zero-Noise AMBER Routing)
          </div>
          <button
            onClick={simulateDelay}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-amber-500 disabled:opacity-50"
          >
            <Clock className="h-3.5 w-3.5" />
            Simulate 22m Pickup Delay → Neighbor Handoff
          </button>
        </div>

        <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
          {feed.map((item) => (
            <div
              key={item.id}
              className={`rounded-xl border p-2.5 text-xs ${
                item.severity === "AMBER"
                  ? "border-amber-500/40 bg-amber-950/25"
                  : "border-slate-800 bg-slate-900/70"
              }`}
            >
              <div className="flex items-center justify-between">
                <strong className="text-white">{item.actor}</strong>
                <span className="font-mono text-[10px] text-slate-400">
                  {item.time} • {item.status}
                </span>
              </div>
              <p className="mt-1 text-slate-300">{item.message}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Fridge-to-Table Dual Diet Engine */}
      <div className="border-t border-slate-800 pt-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-300">
            <UtensilsCrossed className="h-4 w-4" />
            Fridge-to-Table Dual-Generation Meal Planner (Grandma T2DM + Aarav Peanut Allergy)
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25">
              <Camera className="h-3.5 w-3.5" />
              Upload Fridge Photo (Vision)
              <input type="file" accept="image/*" onChange={handleFridgePhoto} className="hidden" />
            </label>
            <button
              onClick={generateMeal}
              disabled={busy}
              className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {busy ? "Planning..." : "Generate Shared Dual-Diet Meal"}
            </button>
          </div>
        </div>

        <input
          value={ingredientsText}
          onChange={(e) => setIngredientsText(e.target.value)}
          className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 outline-none focus:border-emerald-500"
          placeholder="Enter fridge ingredients (comma-separated)..."
        />

        {mealPlan && (
          <div className="space-y-3 text-xs">
            {/* Prominent Blocked Allergen Callout when peanut/allergen detected */}
            {(mealPlan.allergen_alert || (mealPlan.allergen_removed && mealPlan.allergen_removed.length > 0)) && (
              <div
                data-testid="careops-allergen-callout"
                className="rounded-xl border-2 border-rose-500/70 bg-rose-950/55 px-3.5 py-2.5 text-xs font-extrabold text-rose-100 shadow"
              >
                {mealPlan.allergen_alert ||
                  `⚠️ Blocked Allergen Detected: ${mealPlan.allergen_removed.join(", ")} (Excluded for Aarav)`}
              </div>
            )}

            {/* Detected Ingredients Chip List */}
            {(mealPlan.detected_ingredients || []).length > 0 && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Detected Ingredients ({mealPlan.detected_ingredients.length})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {mealPlan.detected_ingredients.map((ing: string, idx: number) => {
                    const isBlocked = (mealPlan.allergen_removed || []).includes(ing);
                    return (
                      <span
                        key={`${ing}-${idx}`}
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          isBlocked
                            ? "border border-rose-500/50 bg-rose-500/20 text-rose-200 line-through"
                            : "border border-emerald-500/35 bg-emerald-500/15 text-emerald-200"
                        }`}
                      >
                        {ing}
                      </span>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-3">
              <div className="text-[11px] font-semibold uppercase text-cyan-300">1 Shared Family Base Meal</div>
              <div className="mt-0.5 text-sm font-bold text-white">{mealPlan.shared_base_meal}</div>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded-xl border border-amber-500/30 bg-slate-900/80 p-3">
                <div className="font-bold text-amber-300">{mealPlan.grandma_adaptation?.target}</div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                  {(mealPlan.grandma_adaptation?.modifications || []).map((m: string, i: number) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
              <div className="rounded-xl border border-sky-500/30 bg-slate-900/80 p-3">
                <div className="font-bold text-sky-300">{mealPlan.child_adaptation?.target}</div>
                <div className="mt-1 flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-1 text-[11px] font-semibold text-emerald-300">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {mealPlan.child_adaptation?.allergen_check}
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-300">
                  {(mealPlan.child_adaptation?.modifications || []).map((m: string, i: number) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
