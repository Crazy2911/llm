"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Check, Pill, RefreshCw, X } from "lucide-react";
import { apiGet, apiPost } from "@/lib/api";

export function DoseTrackerCard() {
  const [data, setData] = useState<any>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = () => {
    apiGet<any>("/api/doses/today")
      .then((res) => setData(res))
      .catch(() => {});
  };

  useEffect(() => {
    load();
  }, []);

  const markDose = async (item: any, status: "taken" | "skipped") => {
    setBusyId(`${item.medication_id}-${item.slot}`);
    try {
      const res = await apiPost<any>("/api/doses/log", {
        medication_id: item.medication_id,
        member_id: item.member_id,
        med_name: item.brand_name,
        slot: item.slot,
        status,
      });
      if (res.today) setData(res.today);
    } finally {
      setBusyId(null);
    }
  };

  const handleRefill = async (medId: string) => {
    setBusyId(`refill-${medId}`);
    try {
      const res = await apiPost<any>("/api/doses/refill", { medication_id: medId, add_days: 30 });
      if (res.today) setData(res.today);
    } finally {
      setBusyId(null);
    }
  };

  const slots = ["Morning", "Afternoon", "Night"] as const;

  return (
    <section
      data-testid="dose-tracker-card"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
            <Pill className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-bold text-[#1F2937]">Today&apos;s Medication Dose &amp; Refill Checklist</h2>
            <p className="text-xs text-[#6B7280]">
              {data ? `${data.taken_doses}/${data.total_doses} taken (${data.adherence_pct}% adherence)` : "Loading schedule..."}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          className="rounded-full border border-[#E7E0D6] bg-[#FAF8F5] p-1.5 text-[#4B5563] hover:text-[#1F2937]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Low-Stock Refill Alerts (days_remaining <= 3) */}
      {(data?.refill_alerts || []).length > 0 && (
        <div className="mt-3 space-y-2" data-testid="refill-alerts-list">
          {data.refill_alerts.map((r: any) => (
            <div
              key={r.medication_id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 text-xs text-[#92400E]"
            >
              <span className="flex items-center gap-1.5 font-semibold">
                <AlertTriangle className="h-3.5 w-3.5 text-[#D97706]" />
                {r.message}
              </span>
              <button
                type="button"
                disabled={busyId === `refill-${r.medication_id}`}
                onClick={() => handleRefill(r.medication_id)}
                className="rounded-full bg-[#D97706] px-3 py-1 text-[11px] font-bold text-white hover:bg-[#B45309]"
              >
                +30d Refilled
              </button>
            </div>
          ))}
        </div>
      )}

      {!data || data.total_doses === 0 ? (
        <div className="mt-4 rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-5 text-center text-xs text-[#6B7280]">
          No active medications yet. Scan a prescription in <strong>Health &amp; Labs</strong> to auto-populate Morning/Afternoon/Night checklists here.
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
          {slots.map((slot) => {
            const items = data.checklist?.[slot] || [];
            return (
              <div key={slot} className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3.5">
                <div className="mb-2 text-xs font-bold uppercase tracking-wider text-[#2E7D5B]">{slot}</div>
                {items.length === 0 ? (
                  <p className="text-[11px] text-[#9CA3AF]">No doses scheduled</p>
                ) : (
                  <div className="space-y-2">
                    {items.map((it: any) => {
                      const key = `${it.medication_id}-${slot}`;
                      return (
                        <div key={key} className="rounded-xl border border-[#E7E0D6] bg-white p-2.5 text-xs">
                          <div className="flex items-start justify-between gap-1">
                            <div>
                              <div className="font-bold text-[#1F2937]">{it.brand_name}</div>
                              <div className="text-[10px] text-[#6B7280]">
                                {it.generic_salt} · {it.days_remaining}d left
                              </div>
                            </div>
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                                it.status === "taken"
                                  ? "bg-emerald-100 text-[#166534]"
                                  : it.status === "skipped"
                                  ? "bg-rose-100 text-[#991B1B]"
                                  : "bg-slate-100 text-[#4B5563]"
                              }`}
                            >
                              {it.status}
                            </span>
                          </div>
                          <div className="mt-2 flex gap-1.5">
                            <button
                              type="button"
                              disabled={busyId === key || it.status === "taken"}
                              onClick={() => markDose(it, "taken")}
                              data-testid={`dose-taken-btn-${key}`}
                              className={`flex flex-1 items-center justify-center gap-1 rounded-lg py-1 text-[10px] font-bold transition ${
                                it.status === "taken"
                                  ? "cursor-not-allowed border border-emerald-200 bg-emerald-50 text-[#166534]"
                                  : "bg-[#2E7D5B] text-white hover:bg-[#24664A] disabled:opacity-60"
                              }`}
                            >
                              <Check className="h-3 w-3" /> {it.status === "taken" ? "Taken Today" : "Taken"}
                            </button>
                            <button
                              type="button"
                              disabled={busyId === key || it.status === "skipped"}
                              onClick={() => markDose(it, "skipped")}
                              data-testid={`dose-skip-btn-${key}`}
                              className={`flex flex-1 items-center justify-center gap-1 rounded-lg border py-1 text-[10px] font-semibold transition ${
                                it.status === "skipped"
                                  ? "cursor-not-allowed border-rose-200 bg-rose-50 text-[#991B1B]"
                                  : "border-[#DDD5C7] bg-white text-[#6B7280] hover:bg-rose-50 hover:text-[#DC2626] disabled:opacity-60"
                              }`}
                            >
                              <X className="h-3 w-3" /> {it.status === "skipped" ? "Skipped" : it.status === "taken" ? "Undo" : "Skip"}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
