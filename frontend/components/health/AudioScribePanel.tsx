"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, FileAudio, Loader2, Stethoscope, Upload } from "lucide-react";
import { apiPostForm } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

export function AudioScribePanel({ memberId }: { memberId: string }) {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const [transcript, setTranscript] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);

  const runScribe = async (audioFile?: File) => {
    setBusy(true);
    try {
      const fd = new FormData();
      if (audioFile) fd.append("audio", audioFile);
      if (transcript.trim()) fd.append("transcript", transcript.trim());
      fd.append("member_id", memberId);
      const res = await apiPostForm<any>("/api/scribe/consultation", fd);
      setResult(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      data-testid="audio-scribe-panel"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-violet-50 text-violet-700">
            <Stethoscope className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-[#1F2937]">Doctor-Visit Audio Scribe</h2>
            <p className="text-xs text-[#6B7280]">
              Upload clinic consultation audio (EN/TE/HI) or paste notes to extract dosage changes, follow-ups &amp; drug conflicts with timestamps
            </p>
          </div>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-violet-600 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-violet-500">
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
          Upload Clinic Audio
          <input
            type="file"
            accept="audio/*,.wav,.mp3,.webm,.m4a"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) runScribe(f);
              e.target.value = "";
            }}
            className="hidden"
            disabled={busy}
          />
        </label>
      </div>

      <div className="flex flex-wrap gap-2">
        <input
          value={transcript}
          onChange={(e) => setTranscript(e.target.value)}
          placeholder="Or paste doctor's spoken instructions (e.g., Stop Frusenex 40mg, continue Telma 40mg OD, repeat HbA1c in 6 weeks)..."
          className="flex-1 min-w-[240px] rounded-2xl border border-[#DDD5C7] bg-[#FAF8F5] px-4 py-2.5 text-xs text-[#1F2937] outline-none focus:border-[#2E7D5B] focus:bg-white"
        />
        <button
          type="button"
          disabled={busy}
          onClick={() => runScribe()}
          className="inline-flex items-center gap-1.5 rounded-2xl bg-[#2E7D5B] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#24664A] disabled:opacity-50"
        >
          <FileAudio className="h-3.5 w-3.5" />
          Extract &amp; Audit Visit
        </button>
      </div>

      {result && result.error && (
        <div className="rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-950">
          {result.error}
        </div>
      )}

      {result && !result.error && (
        <div className="space-y-3 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4 text-xs">
          <div className="font-bold text-[#1F2937]">{result.summary}</div>
          {((result.medications_updated || []).length > 0 || (result.medications_stopped || []).length > 0) && (
            <div
              data-testid="scribe-synced-meds-banner"
              className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 font-semibold text-[#166534]"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <span>Auto-synced with DoseGuard, Emergency ICE &amp; Elder Voice: </span>
                {(result.medications_stopped || []).length > 0 && (
                  <span>Stopped: {result.medications_stopped.join(", ")}. </span>
                )}
                {(result.medications_updated || []).length > 0 && (
                  <span>Updated: {result.medications_updated.join(", ")}.</span>
                )}
              </div>
            </div>
          )}
          {(result.drug_conflicts || []).map((c: string, i: number) => (
            <div key={i} className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 font-semibold text-[#991B1B]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{c}</span>
            </div>
          ))}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-xl bg-white p-3 border border-[#ECE7DF]">
              <div className="font-bold text-[#2E7D5B]">Dosage &amp; Medication Instructions</div>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[#4B5563]">
                {(result.dosage_changes || []).map((d: string, i: number) => (
                  <li key={i}>{d}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl bg-white p-3 border border-[#ECE7DF]">
              <div className="font-bold text-violet-700">Follow-Ups &amp; Tests</div>
              <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[#4B5563]">
                {(result.follow_ups || []).map((f: string, i: number) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            </div>
          </div>
          {result.rag_grounding && (
            <GroundedAnswer data={result.rag_grounding} title="Drug Monograph Safety Cross-Check" />
          )}
        </div>
      )}
    </section>
  );
}
