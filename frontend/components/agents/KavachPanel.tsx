"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Mic, MicOff, ShieldAlert, Upload, Volume2 } from "lucide-react";
import { apiGet, apiPostForm, mediaUrl } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

export function KavachPanel({ consumerMode = false }: { consumerMode?: boolean } = {}) {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const [result, setResult] = useState<any>(null);
  const [transcript, setTranscript] = useState(
    consumerMode
      ? ""
      : "Dadi please help! Inspector Verma from CBI & Mumbai Police — Aarav is under digital arrest! Do not tell Rahul, transfer ₹50,000 via UPI and share the OTP immediately!"
  );
  const [busy, setBusy] = useState(false);
  const [recordingMic, setRecordingMic] = useState(false);
  const [micNote, setMicNote] = useState("");
  const [micLang, setMicLang] = useState<"auto" | "en-IN" | "te-IN" | "hi-IN">("auto");
  const mrRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const micRecRef = useRef<any>(null);
  const liveMicTranscriptRef = useRef<string>("");
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => {
    apiGet<{ result: any }>("/api/kavach/latest")
      .then((res) => {
        if (res.result) setResult(res.result);
      })
      .catch(() => {});
  }, []);

  const runScamShield = async () => {
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("use_sample", "true");
      fd.append("transcript", transcript);
      const res = await apiPostForm<any>("/api/kavach/analyze", fd);
      setResult(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleAudioUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("audio", file, file.name);
      fd.append("use_sample", "false");
      fd.append("transcript", transcript);
      const res = await apiPostForm<any>("/api/kavach/analyze", fd);
      setResult(res);
      await refreshAll();
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  const toggleLiveMic = async () => {
    if (recordingMic) {
      setRecordingMic(false);
      try {
        micRecRef.current?.stop();
      } catch {}
      mrRef.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      liveMicTranscriptRef.current = "";

      // Capture real live SpeechRecognition transcript (NEVER send hardcoded CBI script during live mic!)
      const SpeechRec =
        typeof window !== "undefined"
          ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
          : null;
      if (SpeechRec) {
        try {
          const rec = new SpeechRec();
          rec.lang = micLang === "auto" ? "en-IN" : micLang;
          rec.continuous = true;
          rec.interimResults = true;
          rec.onresult = (ev: any) => {
            const full = Array.from(ev.results)
              .map((r: any) => r[0]?.transcript || "")
              .join(" ")
              .trim();
            if (full) liveMicTranscriptRef.current = full;
          };
          rec.start();
          micRecRef.current = rec;
        } catch {
          micRecRef.current = null;
        }
      }

      const mr = new MediaRecorder(stream);
      mrRef.current = mr;
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.onstop = async () => {
        try {
          micRecRef.current?.stop();
        } catch {}
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        setBusy(true);
        try {
          const fd = new FormData();
          fd.append("audio", blob, "live_call.webm");
          fd.append("use_sample", "false");
          fd.append("language", micLang);
          // Strictly pass actual spoken transcript (empty triggers Whisper auto-detect on backend)
          fd.append("transcript", liveMicTranscriptRef.current.trim());
          const res = await apiPostForm<any>("/api/kavach/analyze", fd);
          setResult(res);
          await refreshAll();
        } finally {
          setBusy(false);
        }
      };
      mr.start();
      setRecordingMic(true);
      setMicNote("Recording live call audio — decoding to 16 kHz PCM + real speech transcription...");
    } catch {
      setMicNote("Microphone unavailable — upload a .wav/.mp3/.webm clip or use Simulate Scam Call.");
    }
  };

  const runTextCheck = async () => {
    if (!transcript.trim()) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("use_sample", "false");
      fd.append("language", micLang);
      fd.append("transcript", transcript.trim());
      const res = await apiPostForm<any>("/api/kavach/analyze", fd);
      setResult(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-300">
          {consumerMode
            ? "Record a suspicious call, upload an audio clip, or paste a call message in English, Telugu, or Hindi to check for phone scams."
            : "Dual-layer Deepfake Acoustic Spoof Analyzer (SciPy FFT / MFCC / jitter / HF vocoder ratio) + Gemini/Groq Social Engineering Classifier."}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {/* Compact Multilingual Pill Selector: Auto / English / తెలుగు / हिन्दी */}
          <div
            data-testid="kavach-lang-selector"
            className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 p-0.5 text-[11px]"
          >
            {(
              [
                ["auto", "Auto"],
                ["en-IN", "English"],
                ["te-IN", "తెలుగు"],
                ["hi-IN", "हिन्दी"],
              ] as const
            ).map(([code, lbl]) => (
              <button
                key={code}
                type="button"
                onClick={() => setMicLang(code)}
                className={`rounded-md px-2 py-1 font-bold transition ${
                  micLang === code
                    ? "bg-cyan-500 text-slate-950"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <button
            onClick={toggleLiveMic}
            disabled={busy}
            className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-bold ${
              recordingMic
                ? "border-amber-400 bg-amber-500 text-slate-950"
                : "border-cyan-500/40 bg-cyan-500/15 text-cyan-200 hover:bg-cyan-500/25"
            }`}
          >
            {recordingMic ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
            {recordingMic ? "Stop & Analyze Mic" : "Record Live Mic"}
          </button>
          <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
            <Upload className="h-3.5 w-3.5" />
            Upload Audio Clip
            <input type="file" accept="audio/*,.wav,.mp3,.webm" onChange={handleAudioUpload} className="hidden" />
          </label>
          {consumerMode ? (
            <button
              onClick={runTextCheck}
              disabled={busy || !transcript.trim()}
              className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <ShieldAlert className="h-4 w-4" />
              {busy ? "Checking..." : "Check Message"}
            </button>
          ) : (
            <button
              onClick={runScamShield}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
            >
              <ShieldAlert className="h-4 w-4" />
              {busy ? "Scanning Audio..." : "Simulate AI Voice-Clone Scam Call"}
            </button>
          )}
        </div>
      </div>
      {micNote && <p className="text-[11px] text-cyan-300">{micNote}</p>}

      <textarea
        value={transcript}
        onChange={(e) => setTranscript(e.target.value)}
        placeholder="Paste or type what the caller said (English, తెలుగు, हिन्दी, or Tenglish)..."
        rows={3}
        className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-xs text-slate-200 outline-none focus:border-rose-500"
      />

      {result && (
        <div className="space-y-3">
          <div
            className={`rounded-xl border-2 p-4 ${
              result.is_scam_blocked
                ? "border-rose-500 bg-rose-950/60"
                : "border-emerald-500/40 bg-emerald-950/30"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-base font-extrabold text-white">
                <AlertTriangle className={`h-5 w-5 ${result.is_scam_blocked ? "text-rose-400" : "text-emerald-400"}`} />
                {result.is_scam_blocked
                  ? "SCAM CALL BLOCKED — SIREN SENT TO AMMA'S PHONE"
                  : result.combined_risk < 25
                  ? "Low Risk / Safe — Natural Human Voice"
                  : "Moderate Caution — Review Call"}
              </div>
              <span
                className={`rounded-lg px-2.5 py-1 font-mono text-xs font-bold text-white ${
                  result.is_scam_blocked
                    ? "bg-rose-500"
                    : result.combined_risk < 25
                    ? "bg-emerald-600"
                    : "bg-amber-500"
                }`}
              >
                Combined Risk: {result.combined_risk}%
              </span>
            </div>

            {!consumerMode ? (
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Synthetic Voice Prob</div>
                  <div className="text-sm font-bold text-rose-300">
                    {result.synthetic_voice_probability}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Social Engineering</div>
                  <div className="text-sm font-bold text-amber-300">
                    {result.social_engineering_score}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">HF Vocoder Ratio</div>
                  <div className="text-sm font-bold text-cyan-300">
                    {result.acoustic_features?.hf_artifact_ratio}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Pitch Jitter</div>
                  <div className="text-sm font-bold text-violet-300">
                    {result.acoustic_features?.pitch_jitter_pct}%
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-2 text-xs text-slate-200">
                {result.is_scam_blocked
                  ? "Urgent warning: this call shows strong signs of phone fraud. Do not share OTPs, bank details, or transfer money."
                  : "This call looks safe. You can open Demo & X-Ray Controls in the header for acoustic telemetry."}
              </p>
            )}

            {result.audio_url && (
              <div className="mt-3 flex items-center gap-2 rounded-lg bg-slate-950/70 p-2">
                <Volume2 className="h-4 w-4 text-rose-300" />
                <span className="text-[11px] text-slate-300">Captured Synthetic Audio Clip:</span>
                <audio controls src={mediaUrl(result.audio_url)} className="h-8 flex-1" />
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
            <div className="mb-1.5 text-xs font-bold text-slate-200">Detected Fraud Tactics</div>
            <div className="flex flex-wrap gap-1.5">
              {(result.detected_tactics || []).map((t: string) => (
                <span
                  key={t}
                  className="rounded-full border border-rose-500/40 bg-rose-500/15 px-2.5 py-1 text-[11px] font-semibold text-rose-200"
                >
                  {t}
                </span>
              ))}
            </div>
          </div>

          {result.rag_grounding && (
            <GroundedAnswer
              data={result.rag_grounding}
              dark
              title="Cited MHA I4C / RBI Sachet / TRAI Cybercrime Advisories"
            />
          )}
        </div>
      )}
    </div>
  );
}
