"use client";

import { useEffect, useState } from "react";
import { Check, Loader2, Plus, ShieldAlert, X } from "lucide-react";
import { apiPatch } from "@/lib/api";
import {
  ALLERGEN_CHIPS,
  AuthProfile,
  CONDITION_CHIPS,
  FamilyMember,
  updateCachedProfile,
} from "@/lib/auth";
import { useKutumbStore } from "@/lib/store";

interface Props {
  open: boolean;
  onClose: () => void;
  members: FamilyMember[];
}

export function EditAllergensModal({ open, onClose, members }: Props) {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const [draft, setDraft] = useState<FamilyMember[]>([]);
  const [customTag, setCustomTag] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setDraft(members.map((m) => ({ ...m, allergens: [...(m.allergens || [])], conditions: [...(m.conditions || [])] })));
    }
  }, [open, members]);

  if (!open) return null;

  const toggle = (idx: number, field: "allergens" | "conditions", val: string) => {
    setDraft((prev) =>
      prev.map((m, i) => {
        if (i !== idx) return m;
        const has = m[field].includes(val);
        return {
          ...m,
          [field]: has ? m[field].filter((x) => x !== val) : [...m[field], val],
        };
      })
    );
  };

  const addCustom = (idx: number, id: string) => {
    const val = (customTag[id] || "").trim();
    if (!val) return;
    setDraft((prev) =>
      prev.map((m, i) =>
        i === idx && !m.allergens.includes(val) ? { ...m, allergens: [...m.allergens, val] } : m
      )
    );
    setCustomTag((prev) => ({ ...prev, [id]: "" }));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const res = await apiPatch<{ profile: AuthProfile }>("/api/family/members", {
        members: draft,
      });
      if (res?.profile) {
        updateCachedProfile(res.profile);
      }
      await refreshAll();
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      data-testid="edit-allergens-modal"
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-2xl rounded-3xl border border-slate-700 bg-[#0F172A] p-6 text-slate-100 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-rose-500/20 text-rose-300">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-extrabold text-white">Edit Family Allergens &amp; Dietary Conditions</h3>
              <p className="text-xs text-slate-400">
                Changes sync live to Fridge-to-Table meal safety checks and medication advisories.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 max-h-[55vh] space-y-3 overflow-y-auto pr-1">
          {draft.map((m, idx) => (
            <div key={m.id} className="space-y-2.5 rounded-2xl border border-slate-800 bg-slate-950/80 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-extrabold text-white">
                  {m.name} <span className="font-normal text-slate-400">(Age {m.age} · {m.role})</span>
                </span>
                <span className="text-[11px] text-slate-400">
                  {m.city}{m.state ? `, ${m.state}` : ""}
                </span>
              </div>

              <div>
                <div className="mb-1 text-[10px] font-bold uppercase text-rose-300">Allergens</div>
                <div className="flex flex-wrap gap-1.5">
                  {Array.from(new Set([...ALLERGEN_CHIPS, ...m.allergens])).map((alg) => {
                    const active = m.allergens.includes(alg);
                    return (
                      <button
                        key={alg}
                        type="button"
                        onClick={() => toggle(idx, "allergens", alg)}
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                          active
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

              <div>
                <div className="mb-1 text-[10px] font-bold uppercase text-amber-300">Health &amp; Dietary Conditions</div>
                <div className="flex flex-wrap gap-1.5">
                  {Array.from(new Set([...CONDITION_CHIPS, ...m.conditions])).map((cond) => {
                    const active = m.conditions.includes(cond);
                    return (
                      <button
                        key={cond}
                        type="button"
                        onClick={() => toggle(idx, "conditions", cond)}
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                          active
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

              <div className="flex gap-1.5">
                <input
                  value={customTag[m.id] || ""}
                  onChange={(e) => setCustomTag((prev) => ({ ...prev, [m.id]: e.target.value }))}
                  placeholder="Add custom allergen (e.g., Sesame, Eggplant)..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] text-white outline-none"
                />
                <button
                  type="button"
                  onClick={() => addCustom(idx, m.id)}
                  className="flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1.5 text-[11px] font-bold text-emerald-300 hover:bg-slate-700"
                >
                  <Plus className="h-3 w-3" /> Add
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-bold text-slate-300 hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={saving}
            data-testid="save-allergens-btn"
            className="flex items-center gap-1.5 rounded-xl bg-emerald-500 px-5 py-2 text-xs font-extrabold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
            Save Profile
          </button>
        </div>
      </div>
    </div>
  );
}
