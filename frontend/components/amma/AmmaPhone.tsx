"use client";

import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  PhoneCall,
  PhoneOff,
  Pill,
  ShieldAlert,
  Upload,
  Volume2,
} from "lucide-react";
import { apiPost, apiPostForm, mediaUrl } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";
import { speakBrowserText, stopBrowserSpeech } from "@/lib/tts";

interface CapturedWord {
  word: string;
  start: number;
  end: number;
}

export function AmmaPhone() {
  const ammaPhone = useKutumbStore((s) => s.ammaPhone);
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const setPersona = useKutumbStore((s) => s.setPersona);

  const [lang, setLang] = useState<"en-IN" | "hi-IN" | "te-IN">(
    (ammaPhone.language as any) || "en-IN"
  );
  const [recording, setRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [storyTitle, setStoryTitle] = useState("Amma's Evening Story for Aarav");
  const [liveTranscript, setLiveTranscript] = useState("");
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [recordedDuration, setRecordedDuration] = useState<number>(0);
  const [waveBars, setWaveBars] = useState<number[]>([14, 22, 32, 20, 28, 36, 24, 18, 30, 22, 14]);
  const [statusNote, setStatusNote] = useState("");
  const [savedStoryId, setSavedStoryId] = useState<string | null>(null);

  const recognitionRef = useRef<any>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const recordStartMsRef = useRef<number>(0);
  const capturedWordsRef = useRef<CapturedWord[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const rafWaveRef = useRef<number | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);

  useEffect(() => {
    if (ammaPhone.language && ["en-IN", "hi-IN", "te-IN"].includes(ammaPhone.language)) {
      setLang(ammaPhone.language as any);
    }
  }, [ammaPhone.language]);

  useEffect(() => {
    return () => {
      cleanupAudioCapture();
      if (previewAudioUrl) URL.revokeObjectURL(previewAudioUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cleanupAudioCapture = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (rafWaveRef.current) {
      cancelAnimationFrame(rafWaveRef.current);
      rafWaveRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }
  };

  const subtitleText =
    ammaPhone.subtitles?.[lang] ||
    ammaPhone.current_prompt ||
    "Namaste Amma! Tap the big green button whenever you're ready to share tonight's bedtime story for Aarav.";

  const playPromptVoice = () => {
    if (ammaPhone.audio_url) {
      const audio = new Audio(mediaUrl(ammaPhone.audio_url));
      audio.play().catch(() => speakBrowserText(subtitleText, lang));
    } else {
      speakBrowserText(subtitleText, lang);
    }
  };

  const uploadAudioBlob = async (
    blob: Blob,
    filename: string,
    transcriptText: string,
    durationSec: number,
    words: CapturedWord[]
  ) => {
    setUploading(true);
    setStatusNote("Saving Amma's real voice & creating Aarav's bedtime movie...");
    try {
      const fd = new FormData();
      fd.append("audio", blob, filename);
      fd.append("title", storyTitle.trim() === "Amma's Evening Story for Aarav" ? "" : storyTitle.trim());
      fd.append("transcript", transcriptText);
      fd.append("language", lang);
      fd.append("duration_sec", String(Number(durationSec.toFixed(2))));
      if (words.length > 0) {
        fd.append("word_timestamps_json", JSON.stringify(words));
      }
      const res = await apiPostForm<any>("/api/kathapulse/story-audio", fd);
      setSavedStoryId(res.story_id || null);
      setStatusNote(
        `Saved Amma's real voice (${Number(res.audio_duration_sec || durationSec).toFixed(1)}s) → Ready on Aarav's Storybook Cinema!`
      );
      setRecordedBlob(null);
      if (previewAudioUrl) {
        URL.revokeObjectURL(previewAudioUrl);
        setPreviewAudioUrl(null);
      }
      setLiveTranscript("");
      await refreshAll();
    } catch (err: any) {
      setStatusNote(`Could not save recording: ${err?.message || "Please try again"}`);
    } finally {
      setUploading(false);
    }
  };

  const stopRecordingAndFinalize = () => {
    setRecording(false);
    try {
      recognitionRef.current?.stop();
    } catch {}
    const mr = mediaRecorderRef.current;
    if (mr && mr.state !== "inactive") {
      mr.stop();
    } else {
      cleanupAudioCapture();
    }
  };

  const toggleRecording = async () => {
    if (recording) {
      stopRecordingAndFinalize();
      return;
    }

    setSavedStoryId(null);
    setRecordedBlob(null);
    if (previewAudioUrl) {
      URL.revokeObjectURL(previewAudioUrl);
      setPreviewAudioUrl(null);
    }
    setLiveTranscript("");
    capturedWordsRef.current = [];
    chunksRef.current = [];
    setElapsedSec(0);

    let recorderStarted = false;
    try {
      if (navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined") {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaStreamRef.current = stream;

        const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : MediaRecorder.isTypeSupported("audio/webm")
          ? "audio/webm"
          : "";

        const mr = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
        mediaRecorderRef.current = mr;
        recordStartMsRef.current = performance.now();

        mr.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
        };
        mr.onstop = () => {
          const dur = Math.max(0.5, (performance.now() - recordStartMsRef.current) / 1000);
          const blob = new Blob(chunksRef.current, { type: mimeType || "audio/webm" });
          cleanupAudioCapture();
          setRecordedBlob(blob);
          setRecordedDuration(Number(dur.toFixed(2)));
          setPreviewAudioUrl(URL.createObjectURL(blob));
          setStatusNote(
            `Recorded ${dur.toFixed(1)}s of Amma's voice! Tap "Save Story for Aarav" below.`
          );
        };
        mr.start(250);
        recorderStarted = true;

        try {
          const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
          const actx = new AudioCtx();
          audioCtxRef.current = actx;
          const src = actx.createMediaStreamSource(stream);
          const analyser = actx.createAnalyser();
          analyser.fftSize = 64;
          src.connect(analyser);
          const dataArr = new Uint8Array(analyser.frequencyBinCount);
          const animate = () => {
            analyser.getByteFrequencyData(dataArr);
            const bars: number[] = [];
            for (let i = 0; i < 11; i++) {
              const v = dataArr[i + 1] || 0;
              bars.push(Math.max(8, Math.min(44, Math.round((v / 255) * 44))));
            }
            setWaveBars(bars);
            rafWaveRef.current = requestAnimationFrame(animate);
          };
          rafWaveRef.current = requestAnimationFrame(animate);
        } catch {}
      }
    } catch {
      setStatusNote(
        "Microphone unavailable — tap 'Upload Voice Clip' below to share a pre-recorded voice story!"
      );
      return;
    }

    if (!recorderStarted) {
      setStatusNote("Recording unavailable — use 'Upload Voice Clip' below instead.");
      return;
    }

    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (SpeechRecognition) {
      try {
        const rec = new SpeechRecognition();
        rec.lang = lang;
        rec.continuous = true;
        rec.interimResults = true;
        let seenWordCount = 0;
        rec.onresult = (event: any) => {
          let full = "";
          for (let i = 0; i < event.results.length; i++) {
            full += event.results[i][0].transcript + " ";
          }
          const clean = full.trim();
          setLiveTranscript(clean);
          const nowSec = Math.max(0.1, (performance.now() - recordStartMsRef.current) / 1000);
          const toks = clean.split(/\s+/).filter(Boolean);
          while (seenWordCount < toks.length) {
            const prevEnd =
              capturedWordsRef.current.length > 0
                ? capturedWordsRef.current[capturedWordsRef.current.length - 1].end
                : 0.1;
            const start = Math.max(prevEnd + 0.05, nowSec - 0.35);
            capturedWordsRef.current.push({
              word: toks[seenWordCount],
              start: Number(start.toFixed(3)),
              end: Number((start + 0.32).toFixed(3)),
            });
            seenWordCount += 1;
          }
        };
        rec.onerror = () => {};
        recognitionRef.current = rec;
        rec.start();
      } catch {}
    }

    setRecording(true);
    setStatusNote("Listening warmly... speak naturally in English, Hindi, or Telugu.");
    timerRef.current = setInterval(() => setElapsedSec((prev) => prev + 1), 1000);
  };

  const handleSaveRecorded = async () => {
    if (recordedBlob) {
      await uploadAudioBlob(
        recordedBlob,
        "amma_story.webm",
        liveTranscript,
        recordedDuration || Math.max(1, elapsedSec),
        capturedWordsRef.current
      );
    } else if (liveTranscript.trim()) {
      setUploading(true);
      try {
        await apiPost("/api/kathapulse/session", {
          title: storyTitle || "Amma's Evening Story",
          transcript: liveTranscript,
          language: lang,
          month: 6,
        });
        setStatusNote("Saved story for Aarav's Bedtime Cinema.");
        setLiveTranscript("");
        await refreshAll();
      } finally {
        setUploading(false);
      }
    }
  };

  const handleUploadClip = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSavedStoryId(null);

    const probedDur = await new Promise<number>((resolve) => {
      const tmpUrl = URL.createObjectURL(file);
      const audioEl = new Audio(tmpUrl);
      audioEl.onloadedmetadata = () => {
        const d = Number.isFinite(audioEl.duration) && audioEl.duration > 0 ? audioEl.duration : 5.0;
        URL.revokeObjectURL(tmpUrl);
        resolve(d);
      };
      audioEl.onerror = () => {
        URL.revokeObjectURL(tmpUrl);
        resolve(5.0);
      };
    });

    await uploadAudioBlob(
      file,
      file.name,
      liveTranscript ||
        "On a warm monsoon evening near the Krishna river in Vijayawada, golden lamps floated across the shimmering water while sparrows sang in the mango tree. Goodnight Aarav!",
      probedDur,
      []
    );
    e.target.value = "";
  };

  const answerWelfareOk = async () => {
    stopBrowserSpeech();
    await apiPost("/api/vision/welfare-response", {
      alert_id: ammaPhone.welfare_alert_id,
      responded_ok: true,
      transcript: "Yes, I am okay",
    });
    setStatusNote("Glad you are safe, Amma!");
    await refreshAll();
  };

  const dismissScamOverlay = async () => {
    await apiPost("/api/amma/clear-scam");
    await refreshAll();
  };

  const fmtTimer = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  return (
    <div className="mx-auto max-w-2xl space-y-5" data-testid="amma-phone-view">
      {/* Full-Screen High-Contrast Red SCAM CALL BLOCKED Shield */}
      {ammaPhone.scam_blocked && (
        <div
          data-testid="amma-scam-banner"
          className="rounded-[32px] border-4 border-[#DC2626] bg-[#DC2626] p-8 text-center text-white shadow-2xl"
        >
          <ShieldAlert className="mx-auto h-20 w-20 animate-bounce text-white" />
          <h2 className="mt-4 text-3xl font-black tracking-tight sm:text-4xl">
            SCAM CALL BLOCKED
          </h2>
          <p className="mt-3 text-lg font-medium leading-relaxed text-rose-50">
            {ammaPhone.scam_banner_text}
          </p>
          <button
            onClick={dismissScamOverlay}
            className="mt-6 rounded-2xl bg-white px-8 py-4 text-lg font-extrabold text-[#B91C1C] shadow-lg transition hover:bg-rose-50"
          >
            I Understand — Close Warning
          </button>
        </div>
      )}

      {/* Sunlit Warm Consumer Phone Frame */}
      <div className="warm-card rounded-[36px] border-2 border-[#E6DFD3] bg-gradient-to-b from-white via-[#FFFDF9] to-[#FAF6EE] p-6 sm:p-9">
        {/* Giant Language Selector Pills */}
        <div className="mb-7 flex flex-wrap items-center justify-center gap-2.5">
          {(
            [
              ["en-IN", "English"],
              ["hi-IN", "हिन्दी"],
              ["te-IN", "తెలుగు"],
            ] as const
          ).map(([code, label]) => (
            <button
              key={code}
              onClick={() => setLang(code)}
              className={`rounded-2xl px-6 py-3 text-base font-bold transition ${
                lang === code
                  ? "bg-[#2E7D5B] text-white shadow-md"
                  : "border border-[#E5DFD5] bg-white text-[#4B5563] hover:bg-[#F5F2EC]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Sunlit Audio Ripple + Voice Avatar */}
        <div className="flex flex-col items-center text-center">
          <div className="relative flex h-36 w-36 items-center justify-center">
            <div
              className={`absolute inset-0 rounded-full ${
                ammaPhone.welfare_check_active || recording
                  ? "bg-[#DC2626]/20 animate-pulse-ring"
                  : ammaPhone.ringing
                  ? "bg-[#2E7D5B]/20 animate-pulse-ring"
                  : "bg-[#2E7D5B]/10"
              }`}
            />
            <div
              className={`relative flex h-24 w-24 items-center justify-center rounded-full shadow-lg ${
                recording || ammaPhone.welfare_check_active
                  ? "bg-[#DC2626]"
                  : "bg-[#2E7D5B]"
              }`}
            >
              {recording ? (
                <Mic className="h-11 w-11 animate-pulse text-white" />
              ) : (
                <PhoneCall className="h-11 w-11 text-white" />
              )}
            </div>
          </div>

          <div className="mt-4 flex items-center gap-2">
            <span className="text-sm font-bold uppercase tracking-wider text-[#2E7D5B]">
              Daily Family Companion
            </span>
            {recording && (
              <span
                data-testid="live-rec-indicator"
                className="flex items-center gap-1.5 rounded-full bg-[#DC2626] px-3 py-0.5 text-xs font-extrabold text-white"
              >
                <span className="h-2 w-2 animate-ping rounded-full bg-white" />
                REC {fmtTimer(elapsedSec)}
              </span>
            )}
          </div>

          {/* Smooth Audio Ripple Bars */}
          <div className="my-4 flex h-12 items-end justify-center gap-1.5">
            {waveBars.map((h, i) => (
              <span
                key={i}
                className={`w-2 rounded-full transition-all duration-100 ${
                  recording
                    ? "bg-[#DC2626]"
                    : ammaPhone.ringing
                    ? "bg-[#2E7D5B] animate-pulse"
                    : "bg-[#D6CFC2]"
                }`}
                style={{ height: `${recording || ammaPhone.ringing ? h : 10}px` }}
              />
            ))}
          </div>

          {/* Large Calm Spoken Subtitles */}
          <div className="w-full rounded-3xl border border-[#EAE4DA] bg-white p-6 text-xl font-medium leading-relaxed text-[#1F2937] shadow-sm">
            {subtitleText}
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
            <button
              onClick={playPromptVoice}
              className="flex items-center gap-2 rounded-2xl border border-[#2E7D5B]/30 bg-emerald-50 px-5 py-2.5 text-sm font-bold text-[#2E7D5B] hover:bg-emerald-100"
            >
              <Volume2 className="h-4 w-4" />
              Listen Aloud
            </button>
            <label
              data-testid="upload-voice-clip-label"
              className="flex cursor-pointer items-center gap-2 rounded-2xl border border-[#D97706]/30 bg-amber-50 px-5 py-2.5 text-sm font-bold text-[#B45309] hover:bg-amber-100"
            >
              {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
              Upload Voice Clip (.wav / .mp3 / .webm)
              <input
                data-testid="upload-voice-clip-input"
                type="file"
                accept="audio/wav,audio/mpeg,audio/mp3,audio/webm,audio/ogg,.wav,.mp3,.webm,.ogg"
                onChange={handleUploadClip}
                disabled={uploading}
                className="hidden"
              />
            </label>
          </div>
        </div>

        {/* Giant Accessible Call Buttons */}
        {ammaPhone.welfare_check_active ? (
          <div className="mt-7 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <button
              onClick={answerWelfareOk}
              className="flex items-center justify-center gap-3 rounded-3xl bg-[#2E7D5B] py-6 text-xl font-black text-white shadow-lg hover:bg-[#24664A]"
            >
              <CheckCircle2 className="h-8 w-8" />
              YES, I AM OKAY
            </button>
            <button
              onClick={async () => {
                await apiPost("/api/vision/welfare-response", {
                  alert_id: ammaPhone.welfare_alert_id,
                  responded_ok: false,
                  transcript: "Need help immediately",
                });
                await refreshAll();
              }}
              className="flex items-center justify-center gap-3 rounded-3xl bg-[#DC2626] py-6 text-xl font-black text-white shadow-lg hover:bg-[#B91C1C]"
            >
              <PhoneOff className="h-8 w-8" />
              CALL RAHUL NOW
            </button>
          </div>
        ) : (
          <div className="mt-7 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <button
              onClick={toggleRecording}
              disabled={uploading}
              data-testid="amma-record-btn"
              className={`flex items-center justify-center gap-3 rounded-3xl py-6 text-xl font-black text-white shadow-lg transition disabled:opacity-60 ${
                recording
                  ? "bg-[#D97706] hover:bg-[#B45309]"
                  : "bg-[#2E7D5B] hover:bg-[#24664A]"
              }`}
            >
              {recording ? <MicOff className="h-7 w-7" /> : <Mic className="h-7 w-7" />}
              {recording ? "STOP RECORDING" : "SPEAK STORY"}
            </button>
            <button
              onClick={() => {
                if (recording) stopRecordingAndFinalize();
                stopBrowserSpeech();
                setStatusNote("Call paused. Rest well, Amma!");
              }}
              className="flex items-center justify-center gap-3 rounded-3xl bg-[#DC2626] py-6 text-xl font-black text-white shadow-lg hover:bg-[#B91C1C]"
            >
              <PhoneOff className="h-7 w-7" />
              END CALL
            </button>
          </div>
        )}

        {/* Captured Real Voice Preview + Save */}
        {(recordedBlob || liveTranscript) && (
          <div className="mt-6 space-y-3 rounded-3xl border border-[#C6E2D5] bg-[#F0F9F4] p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase text-[#2E7D5B]">
                Amma&apos;s Voice Recording {recordedDuration > 0 ? `(${recordedDuration.toFixed(1)}s)` : ""}
              </span>
              {recordedBlob && (
                <span className="rounded-full bg-[#2E7D5B] px-2.5 py-0.5 text-[11px] font-bold text-white">
                  Ready to Save
                </span>
              )}
            </div>
            <input
              value={storyTitle}
              onChange={(e) => setStoryTitle(e.target.value)}
              placeholder="Give this story a title for Aarav..."
              className="w-full rounded-xl border border-[#D6D0C4] bg-white px-3.5 py-2.5 text-sm text-[#1F2937] outline-none focus:border-[#2E7D5B]"
            />
            {previewAudioUrl && <audio controls src={previewAudioUrl} className="h-10 w-full" />}
            {liveTranscript && <p className="text-sm text-[#374151]">{liveTranscript}</p>}
            <button
              onClick={handleSaveRecorded}
              disabled={uploading}
              data-testid="save-voice-story-btn"
              className="flex w-full items-center justify-center gap-2 rounded-2xl bg-[#2E7D5B] py-3.5 text-sm font-extrabold text-white hover:bg-[#24664A] disabled:opacity-60"
            >
              {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Mic className="h-4 w-4" />}
              {uploading ? "Creating Bedtime Movie..." : "Save Story for Aarav's Cinema"}
            </button>
          </div>
        )}

        {statusNote && (
          <div className="mt-5 flex flex-wrap items-center justify-center gap-3 text-center">
            <p data-testid="amma-status-note" className="text-sm font-semibold text-[#2E7D5B]">
              {statusNote}
            </p>
            {savedStoryId && (
              <button
                onClick={() => setPersona("aarav")}
                data-testid="open-aarav-shelf-btn"
                className="rounded-2xl bg-[#D97706] px-4 py-2 text-xs font-extrabold text-white hover:bg-[#B45309]"
              >
                Watch on Aarav&apos;s Storybook Cinema →
              </button>
            )}
          </div>
        )}

        {/* Today's Simple Medicine & Hydration Reminders */}
        <div className="mt-8 border-t border-[#EAE4DA] pt-6">
          <div className="mb-3 flex items-center gap-2 text-sm font-bold text-[#B45309]">
            <Pill className="h-5 w-5" />
            Today&apos;s Medicine &amp; Water Reminders
          </div>
          <div className="space-y-2.5">
            {(ammaPhone.reminders || []).map((r, idx) => (
              <div
                key={idx}
                className="flex items-start gap-3 rounded-2xl border border-[#ECE7DF] bg-white p-4"
              >
                <span className="rounded-xl bg-amber-100 px-3 py-1 text-xs font-bold text-[#B45309]">
                  {r.time}
                </span>
                <span className="text-base text-[#1F2937]">{r.label}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
