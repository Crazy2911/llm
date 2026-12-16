"use client";

import { useEffect, useMemo, useState } from "react";
import { Brain, CheckCircle2, ChevronDown, ChevronRight, Edit3, Loader2, MoonStar, Sparkles } from "lucide-react";
import { apiGet, apiPost } from "@/lib/api";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";

interface CognitiveLog {
  id: string;
  question_text: string;
  topic_key: string;
  is_sundowning: boolean;
  detail: string;
  created_at: string;
}

interface CognitiveAlertPayload {
  total_logs: number;
  sundowning_count: number;
  repetition_clusters: Array<{ topic: string; topic_label?: string; count: number; severity: string }>;
  has_memory_care_flag: boolean;
  recent_logs: CognitiveLog[];
  deescalation_guide: GroundedRAGPayload | null;
}

interface Props {
  isDemo: boolean;
  onOpenICE?: () => void;
}

export function SmritiGuardParentCard({ isDemo, onOpenICE }: Props) {
  const [data, setData] = useState<CognitiveAlertPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [editorOpen, setEditorOpen] = useState(false);
  const [profileText, setProfileText] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");
  const [expandedGroupKey, setExpandedGroupKey] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiGet<CognitiveAlertPayload>("/api/smritiguard/alerts");
      setData(res);
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [isDemo]);

  // Group identical repeated questions into ONE scannable card with a counter + expand toggle
  const groupedLogs = useMemo(() => {
    const logs = data?.recent_logs || [];
    const map = new Map<
      string,
      {
        key: string;
        question: string;
        count: number;
        sundowningCount: number;
        entries: CognitiveLog[];
      }
    >();
    for (const l of logs) {
      const norm = (l.question_text || "").trim();
      const key = norm.toLowerCase();
      const existing = map.get(key);
      if (existing) {
        existing.count += 1;
        if (l.is_sundowning) existing.sundowningCount += 1;
        existing.entries.push(l);
      } else {
        map.set(key, {
          key,
          question: norm,
          count: 1,
          sundowningCount: l.is_sundowning ? 1 : 0,
          entries: [l],
        });
      }
    }
    return Array.from(map.values()).sort((a, b) => b.count - a.count);
  }, [data?.recent_logs]);

  const handleSaveProfile = async () => {
    if (!profileText.trim()) return;
    setSaving(true);
    setSavedMsg("");
    try {
      const res = await apiPost<{ chunks_indexed: number }>("/api/smritiguard/profile", {
        profile_text: profileText.trim(),
      });
      setSavedMsg(`Saved to [Family Memory Profile] (${res.chunks_indexed} chunks indexed).`);
      setProfileText("");
      setEditorOpen(false);
      await load();
    } finally {
      setSaving(false);
    }
  };

  return (
    <section
      data-testid="smritiguard-parent-card"
      className="rounded-3xl border border-slate-200/90 bg-white p-6 shadow-xs space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-slate-100 text-[#0F766E]">
            <Brain className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-slate-900">SmritiGuard — Memory Care</h2>
              {data?.has_memory_care_flag && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-bold text-amber-900">
                  Safe-Return QR Active
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500">
              Grouped repetition patterns, evening sundowning notes &amp; caregiver de-escalation
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setEditorOpen(!editorOpen)}
            className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Edit3 className="h-3.5 w-3.5 text-[#0F766E]" />
            Update Memory Profile
          </button>
          {onOpenICE && (
            <button
              type="button"
              onClick={onOpenICE}
              className="rounded-full border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-bold text-[#DC2626] hover:bg-rose-100"
            >
              Safe-Return QR
            </button>
          )}
        </div>
      </div>

      {savedMsg && (
        <div className="flex items-center gap-1.5 rounded-2xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-[#0F766E]">
          <CheckCircle2 className="h-4 w-4" /> {savedMsg}
        </div>
      )}

      {editorOpen && (
        <div className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-4">
          <label className="block text-xs font-bold text-slate-800">
            Add Family Bios, Daily Routine &amp; Home Landmarks (indexed into [Family Memory Profile])
          </label>
          <textarea
            rows={3}
            value={profileText}
            onChange={(e) => setProfileText(e.target.value)}
            placeholder="e.g., Daughter Meera lives in Pune and calls at 8 PM. Home landmark: Near Lotus Park..."
            className="w-full rounded-xl border border-slate-300 bg-white p-2.5 text-xs text-slate-900 outline-none focus:border-[#0F766E]"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEditorOpen(false)}
              className="rounded-xl px-3 py-1.5 text-xs font-semibold text-slate-500"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={saving || !profileText.trim()}
              onClick={handleSaveProfile}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F766E] px-4 py-1.5 text-xs font-bold text-white hover:bg-[#0D625C] disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Index to Memory Vault
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <div className="text-xs text-slate-500">Loading SmritiGuard cognitive insights...</div>
      ) : !data || data.total_logs === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-4 text-xs text-slate-500">
          No repeated memory-anchor questions logged yet. Add a Family Memory Profile above to enable calm &ldquo;Who / Where / What Next?&rdquo; reassurance on the Elder Kiosk.
        </div>
      ) : (
        <div className="space-y-3">
          {/* Compact Summary Metrics (White/Neutral + Amber strictly for Sundowning) */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-500">Memory Check-Ins</div>
              <div className="mt-0.5 text-xl font-black text-slate-900">{data.total_logs}</div>
            </div>
            <div
              className={`rounded-2xl border p-3 ${
                data.sundowning_count > 0
                  ? "border-amber-200 bg-amber-50/60"
                  : "border-slate-200 bg-slate-50/70"
              }`}
            >
              <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-amber-800">
                <MoonStar className="h-3 w-3" /> Evening Sundowning Events
              </div>
              <div className="mt-0.5 text-xl font-black text-amber-900">{data.sundowning_count}</div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
              <div className="text-[10px] font-bold uppercase text-slate-500">Repetition Clusters</div>
              <div className="mt-1 flex flex-wrap gap-1">
                {data.repetition_clusters.length > 0 ? (
                  data.repetition_clusters.map((c) => (
                    <span
                      key={c.topic}
                      className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-bold text-slate-700"
                    >
                      {c.topic_label || c.topic.replace(/_/g, " ")} ×{c.count}
                    </span>
                  ))
                ) : (
                  <span className="text-xs font-semibold text-slate-600">Steady baseline</span>
                )}
              </div>
            </div>
          </div>

          {/* Deduplicated / Grouped Repeated Question Cards */}
          <div className="space-y-2" data-testid="smritiguard-grouped-questions">
            {groupedLogs.slice(0, 4).map((grp) => {
              const isOpen = expandedGroupKey === grp.key;
              return (
                <div
                  key={grp.key}
                  className={`rounded-2xl border border-l-4 transition ${
                    grp.count >= 2 || grp.sundowningCount > 0
                      ? "border-slate-200 border-l-amber-500 bg-white"
                      : "border-slate-200 border-l-slate-300 bg-white"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setExpandedGroupKey(isOpen ? null : grp.key)}
                    className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-xs"
                  >
                    <div className="min-w-0">
                      <span className="font-bold text-slate-900">&ldquo;{grp.question}&rdquo;</span>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                        <span>Answered calmly citing [Family Memory Profile]</span>
                        {grp.sundowningCount > 0 && (
                          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                            {grp.sundowningCount} evening sundowning
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex shrink-0 items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-bold text-slate-700">
                      <span>
                        Asked {grp.count} {grp.count === 1 ? "time" : "times"}
                      </span>
                      {isOpen ? (
                        <ChevronDown className="h-3.5 w-3.5 text-slate-500" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5 text-slate-500" />
                      )}
                    </div>
                  </button>

                  {isOpen && (
                    <div className="border-t border-slate-100 bg-slate-50/60 px-4 py-2.5 space-y-1.5 text-[11px]">
                      {grp.entries.map((e) => (
                        <div key={e.id} className="flex items-center justify-between gap-2 text-slate-600">
                          <span className="truncate">{e.detail}</span>
                          <span className="shrink-0 font-mono text-[10px] text-slate-400">
                            {e.created_at ? e.created_at.slice(11, 16) : "Today"}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Collapsed 1-Line Citation Strip by Default */}
          {data.deescalation_guide && (
            <GroundedAnswer
              data={data.deescalation_guide}
              defaultExpanded={false}
              title="Cited Caregiver De-Escalation Guidance"
            />
          )}
        </div>
      )}
    </section>
  );
}
