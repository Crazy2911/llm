"use client";

import { useEffect, useState } from "react";
import { Brain, CheckCircle2, Edit3, Loader2, MoonStar, Sparkles } from "lucide-react";
import { apiGet, apiPost } from "@/lib/api";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";

interface CognitiveAlertPayload {
  total_logs: number;
  sundowning_count: number;
  repetition_clusters: Array<{ topic: string; count: number; severity: string }>;
  has_memory_care_flag: boolean;
  recent_logs: Array<{
    id: string;
    question_text: string;
    topic_key: string;
    is_sundowning: boolean;
    detail: string;
    created_at: string;
  }>;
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
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-violet-50 text-violet-700">
            <Brain className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-[#1F2937]">SmritiGuard — Dementia &amp; Memory Care</h2>
              {data?.has_memory_care_flag && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-extrabold text-amber-900">
                  Safe-Return QR Active on ICE Card
                </span>
              )}
            </div>
            <p className="text-xs text-[#6B7280]">
              Non-diagnostic repetition clusters, evening sundowning patterns &amp; caregiver de-escalation guide
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setEditorOpen(!editorOpen)}
            className="inline-flex items-center gap-1 rounded-full border border-violet-200 bg-violet-50 px-3 py-1.5 text-xs font-bold text-violet-800 hover:bg-violet-100"
          >
            <Edit3 className="h-3.5 w-3.5" />
            Update Memory Profile
          </button>
          {onOpenICE && (
            <button
              type="button"
              onClick={onOpenICE}
              className="rounded-full border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-bold text-[#B91C1C] hover:bg-rose-100"
            >
              Safe-Return QR
            </button>
          )}
        </div>
      </div>

      {savedMsg && (
        <div className="flex items-center gap-1.5 rounded-2xl bg-emerald-50 px-3 py-2 text-xs font-semibold text-[#2E7D5B]">
          <CheckCircle2 className="h-4 w-4" /> {savedMsg}
        </div>
      )}

      {editorOpen && (
        <div className="space-y-2 rounded-2xl border border-violet-200 bg-violet-50/50 p-4">
          <label className="block text-xs font-bold text-violet-950">
            Add Family Bios, Daily Routine &amp; Home Landmarks (indexed into [Family Memory Profile])
          </label>
          <textarea
            rows={3}
            value={profileText}
            onChange={(e) => setProfileText(e.target.value)}
            placeholder="e.g., Daughter Meera lives in Pune and calls at 8 PM. Home landmark: Near Lotus Park. Daily tea at 5 PM..."
            className="w-full rounded-xl border border-violet-200 bg-white p-2.5 text-xs text-[#1F2937] outline-none focus:border-violet-500"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEditorOpen(false)}
              className="rounded-xl px-3 py-1.5 text-xs font-semibold text-[#6B7280]"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={saving || !profileText.trim()}
              onClick={handleSaveProfile}
              className="inline-flex items-center gap-1.5 rounded-xl bg-violet-700 px-4 py-1.5 text-xs font-bold text-white hover:bg-violet-800 disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Index to Memory Vault
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <div className="text-xs text-[#6B7280]">Loading SmritiGuard cognitive insights...</div>
      ) : !data || data.total_logs === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-4 text-xs text-[#6B7280]">
          No repeated memory-anchor questions logged yet. Add a Family Memory Profile above to enable gentle &ldquo;Who / Where / What Next?&rdquo; reassurance on the Elder Kiosk.
        </div>
      ) : (
        <div className="space-y-3">
          {/* Metrics Row */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            <div className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3">
              <div className="text-[10px] font-bold uppercase text-[#6B7280]">Memory Check-Ins</div>
              <div className="mt-0.5 text-xl font-black text-[#1F2937]">{data.total_logs}</div>
            </div>
            <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-3">
              <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-amber-800">
                <MoonStar className="h-3 w-3" /> Evening Sundowning Events
              </div>
              <div className="mt-0.5 text-xl font-black text-amber-900">{data.sundowning_count}</div>
            </div>
            <div className="rounded-2xl border border-violet-200 bg-violet-50/70 p-3">
              <div className="text-[10px] font-bold uppercase text-violet-800">Repetition Clusters</div>
              <div className="mt-1 flex flex-wrap gap-1">
                {data.repetition_clusters.length > 0 ? (
                  data.repetition_clusters.map((c) => (
                    <span
                      key={c.topic}
                      className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-violet-900 border border-violet-200"
                    >
                      {c.topic.replace(/_/g, " ")} ×{c.count}
                    </span>
                  ))
                ) : (
                  <span className="text-xs font-semibold text-violet-700">Steady baseline</span>
                )}
              </div>
            </div>
          </div>

          {/* Recent Logs */}
          <div className="space-y-1.5">
            {data.recent_logs.slice(0, 3).map((l) => (
              <div
                key={l.id}
                className="flex items-start justify-between gap-2 rounded-xl border border-[#ECE7DF] bg-[#FAF8F5] px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-bold text-[#1F2937]">&ldquo;{l.question_text}&rdquo;</span>
                  <p className="text-[11px] text-[#4B5563]">{l.detail}</p>
                </div>
                {l.is_sundowning && (
                  <span className="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                    Sundowning
                  </span>
                )}
              </div>
            ))}
          </div>

          {/* Cited Caregiver De-escalation Guide */}
          {data.deescalation_guide && (
            <GroundedAnswer
              data={data.deescalation_guide}
              title="Cited Caregiver De-Escalation Guidance (Dementia Care Guide)"
            />
          )}
        </div>
      )}
    </section>
  );
}
