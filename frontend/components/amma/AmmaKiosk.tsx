"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  PhoneCall,
  Pill,
  ShieldAlert,
  Upload,
  Volume2,
} from "lucide-react";
import { apiPost, apiPostForm, mediaUrl } from "@/lib/api";
import { getAuthProfile, hydrateTokenFromQuery, type AuthProfile } from "@/lib/auth";
import { resolvePersonaDisplay } from "@/lib/persona";
import { useKutumbStore } from "@/lib/store";
import { useEventStream } from "@/lib/useEventStream";
import {
  attachGlobalVoiceNavGuards,
  playManagedAudio,
  registerVoiceAbortController,
  releaseVoiceAbortController,
  speakBrowserText,
  stopAllVoice,
} from "@/lib/tts";
import { ParentPinExitButton } from "@/components/kiosk/ParentPinModal";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";
import { SmritiGuardAmmaHelper } from "@/components/smritiguard/SmritiGuardAmmaHelper";

export function AmmaKiosk() {
  useEventStream();

  const ammaPhone = useKutumbStore((s) => s.ammaPhone);
  const familyOverview = useKutumbStore((s) => s.familyOverview);
  const refreshAll = useKutumbStore((s) => s.refreshAll);

  const [profile, setProfile] = useState<AuthProfile | null>(null);
  const persona = resolvePersonaDisplay(profile || familyOverview, familyOverview?.members);
  const honorific = persona.elderHonorific;
  const childForPrompt = persona.hasChild ? ` for ${persona.childName}` : "";

  const greetings: Record<"en-IN" | "hi-IN" | "te-IN", string> = {
    "en-IN": `Namaste ${honorific["en-IN"]}! Tap the big green circle and say: Tell a story, Read my medicines, Check the weather, or Call for help.`,
    "hi-IN": `नमस्ते ${honorific["hi-IN"]}! बड़े हरे गोले को दबाएँ और बोलें: कहानी सुनाओ, दवाई बताओ, मौसम बताओ, या मदद बुलाओ।`,
    "te-IN": `నమస్కారం ${honorific["te-IN"]}! పెద్ద ఆకుపచ్చ బటన్ నొక్కి చెప్పండి: కథ చెప్తాను, మందులు చెప్పు, వాతావరణం చెప్పు, లేదా సహాయం కావాలి.`,
  };

  const quickTiles = [
    {
      id: "story",
      label: { "en-IN": "Tell Story", "hi-IN": "कहानी सुनाएँ", "te-IN": "కథ చెప్పు" },
      transcript: {
        "en-IN": `Record a bedtime story${childForPrompt}`,
        "hi-IN": "कहानी सुनाना है",
        "te-IN": "కథ చెప్తాను",
      },
      icon: BookOpen,
      style: "bg-[#0F766E] hover:bg-[#0D625C] text-white border-[#0F766E]",
    },
    {
      id: "medicines",
      label: { "en-IN": "My Medicines", "hi-IN": "मेरी दवाई", "te-IN": "నా మందులు" },
      transcript: {
        "en-IN": "Read my medicines for today",
        "hi-IN": "आज की दवाई बताओ",
        "te-IN": "ఈరోజు మందులు చెప్పు",
      },
      icon: Pill,
      style: "bg-slate-800 hover:bg-slate-900 text-white border-slate-800",
    },
    {
      id: "help",
      label: { "en-IN": "Call for Help", "hi-IN": "मदद बुलाएँ", "te-IN": "సహాయం కావాలి" },
      transcript: {
        "en-IN": `Emergency help call ${persona.emergencyContactName} right now`,
        "hi-IN": `मदद चाहिए ${persona.emergencyContactName} को बुलाओ`,
        "te-IN": `సహాయం కావాలి ${persona.emergencyContactName} గారికి ఫోన్ చేయండి`,
      },
      icon: AlertTriangle,
      style: "bg-[#DC2626] hover:bg-[#B91C1C] text-white border-[#DC2626]",
    },
  ];

  const [lang, setLang] = useState<"en-IN" | "hi-IN" | "te-IN">("en-IN");
  const [greeted, setGreeted] = useState(false);
  const [listeningCmd, setListeningCmd] = useState(false);
  const [recordingStory, setRecordingStory] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [spokenText, setSpokenText] = useState(greetings["en-IN"]);
  const [activeAction, setActiveAction] = useState<string>("IDLE");
  const [voiceRagProof, setVoiceRagProof] = useState<GroundedRAGPayload | null>(null);

  const recRef = useRef<any>(null);
  const storyRecRef = useRef<any>(null);
  const cmdMediaRecRef = useRef<MediaRecorder | null>(null);
  const cmdStreamRef = useRef<MediaStream | null>(null);
  const cmdChunksRef = useRef<Blob[]>([]);
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const storyTranscriptRef = useRef<string>("");
  const startMsRef = useRef<number>(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    setProfile(getAuthProfile());
    hydrateTokenFromQuery().then((p) => {
      if (p) setProfile(p);
    }).catch(() => {});
    const detachNav = attachGlobalVoiceNavGuards();
    return () => {
      detachNav();
      stopAllVoice();
      if (timerRef.current) clearInterval(timerRef.current);
      try {
        recRef.current?.stop();
        storyRecRef.current?.stop();
      } catch {}
      if (streamRef.current) streamRef.current.getTracks().forEach((t) => t.stop());
      if (cmdStreamRef.current) cmdStreamRef.current.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const playAudible = (text: string, audioUrl?: string | null, l: "en-IN" | "hi-IN" | "te-IN" = lang) => {
    stopAllVoice();
    setSpokenText(text);
    if (audioUrl) {
      playManagedAudio(mediaUrl(audioUrl), text, l);
    } else {
      speakBrowserText(text, l);
    }
  };

  // Unlock browser autoplay on first tap and greet elder warmly
  const unlockAndGreet = (targetLang = lang) => {
    if (!greeted) {
      setGreeted(true);
      playAudible(greetings[targetLang], null, targetLang);
    }
  };

  const executeVoiceIntent = async (transcript: string, l = lang) => {
    stopAllVoice();
    setGreeted(true);
    const ctrl = registerVoiceAbortController();
    try {
      const res = await apiPost<any>(
        "/api/voice/route-intent",
        {
          persona: "amma",
          transcript,
          language: l,
          last_spoken: spokenText,
        },
        ctrl.signal
      );
      if (res.action === "CLARIFY_INTENT" && transcript.trim().length >= 3 && /\?|\b(medicine|scheme|policy|bill|how|what|why|when|where|diabetes|bp)\b/i.test(transcript)) {
        // Cross-Lingual Elder Voice RAG ONLY for genuine factual/document queries
        const ragResp = await apiPost<any>(
          "/api/voice/rag-ask",
          { question: transcript.trim(), language: l },
          ctrl.signal
        );
        setActiveAction("VOICE_RAG");
        setVoiceRagProof(ragResp.rag_grounding || null);
        playAudible(ragResp.spoken_response, ragResp.audio_url, l);
      } else {
        setVoiceRagProof(null);
        setActiveAction(res.action);
        playAudible(res.spoken_response, res.audio_url, l);
      }
      await refreshAll();
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        playAudible(`${honorific[l]}, please tap again gently.`, null, l);
      }
    } finally {
      releaseVoiceAbortController(ctrl);
    }
  };

  const executeVoiceAudioFallback = async (blob: Blob, l = lang) => {
    stopAllVoice();
    const ctrl = registerVoiceAbortController();
    try {
      const fd = new FormData();
      fd.append("audio", blob, "amma_cmd.webm");
      fd.append("persona", "amma");
      fd.append("language", l);
      fd.append("transcript", "");
      fd.append("last_spoken", spokenText);
      const res = await apiPostForm<any>("/api/voice/route-audio", fd, ctrl.signal);
      const resolvedTx = String(res.resolved_transcript || "").trim();
      if (res.action === "CLARIFY_INTENT" && resolvedTx.length >= 3 && /\?|\b(medicine|scheme|policy|bill|how|what|why|when|where|diabetes|bp)\b/i.test(resolvedTx)) {
        // Cross-Lingual Elder Voice RAG: Speak Telugu/Hindi -> Retrieve English -> Answer in Telugu/Hindi + Proof Card
        const ragResp = await apiPost<any>(
          "/api/voice/rag-ask",
          { question: resolvedTx, language: l },
          ctrl.signal
        );
        setActiveAction("VOICE_RAG");
        setVoiceRagProof(ragResp.rag_grounding || null);
        playAudible(ragResp.spoken_response, ragResp.audio_url, l);
      } else {
        setVoiceRagProof(null);
        setActiveAction(res.action);
        playAudible(res.spoken_response, res.audio_url, l);
      }
      await refreshAll();
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        playAudible("I didn't catch that, Amma. Please tap and try again.", null, l);
      }
    } finally {
      releaseVoiceAbortController(ctrl);
    }
  };

  // Giant Pulsing Tap & Speak Orb — routes real transcript (with Whisper audio fallback)
  const handleOrbTap = async () => {
    stopAllVoice();
    if (!greeted) {
      setGreeted(true);
      playAudible(greetings[lang], null, lang);
      return;
    }

    if (recordingStory) {
      stopStoryRecording();
      return;
    }

    if (listeningCmd) {
      setListeningCmd(false);
      try {
        recRef.current?.stop();
      } catch {}
      try {
        if (cmdMediaRecRef.current && cmdMediaRecRef.current.state !== "inactive") {
          cmdMediaRecRef.current.stop();
        }
      } catch {}
      return;
    }

    const SpeechRec =
      typeof window !== "undefined"
        ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
        : null;

    if (!SpeechRec) {
      // Fallback: record short audio clip for Whisper routing if SpeechRecognition is unavailable
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        cmdStreamRef.current = stream;
        cmdChunksRef.current = [];
        const mr = new MediaRecorder(stream);
        cmdMediaRecRef.current = mr;
        mr.ondataavailable = (ev) => {
          if (ev.data.size > 0) cmdChunksRef.current.push(ev.data);
        };
        mr.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          const blob = new Blob(cmdChunksRef.current, { type: "audio/webm" });
          if (blob.size > 200) {
            await executeVoiceAudioFallback(blob, lang);
          }
        };
        mr.start();
        setListeningCmd(true);
        setSpokenText("Listening warmly, Amma... tap again when finished!");
        return;
      } catch {
        await executeVoiceIntent("", lang);
        return;
      }
    }

    try {
      let heardTranscript = "";
      // Also capture short audio concurrently in case browser SpeechRecognition returns empty
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        cmdStreamRef.current = stream;
        cmdChunksRef.current = [];
        const mr = new MediaRecorder(stream);
        cmdMediaRecRef.current = mr;
        mr.ondataavailable = (ev) => {
          if (ev.data.size > 0) cmdChunksRef.current.push(ev.data);
        };
        mr.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          if (!heardTranscript.trim() && cmdChunksRef.current.length > 0) {
            const blob = new Blob(cmdChunksRef.current, { type: "audio/webm" });
            if (blob.size > 200) {
              await executeVoiceAudioFallback(blob, lang);
            }
          }
        };
        mr.start();
      } catch {
        // SpeechRecognition can still work without separate MediaRecorder
      }

      const rec = new SpeechRec();
      rec.lang = lang;
      rec.continuous = false;
      rec.interimResults = false;
      rec.onresult = (ev: any) => {
        const text = (ev.results?.[0]?.[0]?.transcript || "").trim();
        heardTranscript = text;
        setListeningCmd(false);
        try {
          if (cmdMediaRecRef.current && cmdMediaRecRef.current.state !== "inactive") {
            cmdMediaRecRef.current.stop();
          }
        } catch {}
        if (text) {
          executeVoiceIntent(text, lang);
        }
      };
      rec.onerror = () => {
        setListeningCmd(false);
        try {
          if (cmdMediaRecRef.current && cmdMediaRecRef.current.state !== "inactive") {
            cmdMediaRecRef.current.stop();
          }
        } catch {}
      };
      rec.onend = () => {
        setListeningCmd(false);
        try {
          if (cmdMediaRecRef.current && cmdMediaRecRef.current.state !== "inactive") {
            cmdMediaRecRef.current.stop();
          }
        } catch {}
      };
      recRef.current = rec;
      rec.start();
      setListeningCmd(true);
      setSpokenText(
        lang === "hi-IN"
          ? `सुन रही हूँ ${honorific["hi-IN"]}... बोलिए!`
          : lang === "te-IN"
          ? `వింటున్నాను ${honorific["te-IN"]}... చెప్పండి!`
          : `Listening warmly, ${honorific["en-IN"]}... speak now!`
      );
    } catch {
      setListeningCmd(false);
    }
  };

  const startStoryRecording = async () => {
    stopAllVoice();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      storyTranscriptRef.current = "";

      // Run browser SpeechRecognition alongside MediaRecorder to capture Amma's REAL spoken story
      const SpeechRec =
        typeof window !== "undefined"
          ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
          : null;
      if (SpeechRec) {
        try {
          const srec = new SpeechRec();
          srec.lang = lang;
          srec.continuous = true;
          srec.interimResults = true;
          srec.onresult = (ev: any) => {
            const full = Array.from(ev.results)
              .map((r: any) => r[0]?.transcript || "")
              .join(" ")
              .trim();
            if (full) storyTranscriptRef.current = full;
          };
          srec.start();
          storyRecRef.current = srec;
        } catch {
          storyRecRef.current = null;
        }
      }

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";
      const mr = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecRef.current = mr;
      startMsRef.current = performance.now();
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.onstop = async () => {
        if (timerRef.current) clearInterval(timerRef.current);
        try {
          storyRecRef.current?.stop();
        } catch {}
        stream.getTracks().forEach((t) => t.stop());
        const dur = Math.max(1.0, (performance.now() - startMsRef.current) / 1000);
        const blob = new Blob(chunksRef.current, { type: mimeType || "audio/webm" });
        await uploadRealVoice(blob, "amma_kiosk_story.webm", dur);
      };
      mr.start(250);
      setElapsedSec(0);
      setRecordingStory(true);
      timerRef.current = setInterval(() => setElapsedSec((s) => s + 1), 1000);
    } catch {
      playAudible(
        "Microphone is not connected here, Amma. You can upload a voice clip below.",
        null,
        lang
      );
    }
  };

  const stopStoryRecording = () => {
    setRecordingStory(false);
    try {
      storyRecRef.current?.stop();
    } catch {}
    if (mediaRecRef.current && mediaRecRef.current.state !== "inactive") {
      mediaRecRef.current.stop();
    }
  };

  const uploadRealVoice = async (blob: Blob, filename: string, durSec: number) => {
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("audio", blob, filename);
      // NEVER send hardcoded Vijayawada text or generic "Amma's Evening Story" — let Whisper + Nova Pro title it!
      fd.append("title", "");
      fd.append("transcript", storyTranscriptRef.current.trim());
      fd.append("language", lang);
      fd.append("duration_sec", String(Number(durSec.toFixed(2))));
      await apiPostForm("/api/kathapulse/story-audio", fd);
      const childLabel = persona.hasChild ? `${persona.childName}'s` : "your family's";
      playAudible(
        `Thank you ${honorific[lang]}! Your real voice bedtime movie is now ready on ${childLabel} storybook tablet!`,
        null,
        lang
      );
      setActiveAction("STORY_SAVED");
      await refreshAll();
    } finally {
      setUploading(false);
    }
  };

  const handleClipUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    storyTranscriptRef.current = "";
    await uploadRealVoice(file, file.name, 5.0);
    e.target.value = "";
  };

  const answerWelfareOk = async () => {
    stopAllVoice();
    await apiPost("/api/vision/welfare-response", {
      alert_id: ammaPhone.welfare_alert_id,
      responded_ok: true,
      transcript: "Yes, I am okay",
    });
    playAudible(`So glad you are safe, ${honorific[lang]}!`, null, lang);
    await refreshAll();
  };

  return (
    <div
      data-testid="amma-kiosk-screen"
      onClick={() => unlockAndGreet(lang)}
      className="min-h-screen bg-[#FAF8F5] px-4 py-6 text-[#111827] flex flex-col items-center justify-center"
    >
      {/* Discreet Parent PIN Exit Lock (ONLY exit back to /parent) */}
      <ParentPinExitButton />

      {/* Full-Screen High-Contrast Red SCAM CALL BLOCKED Shield */}
      {ammaPhone.scam_blocked && (
        <div
          data-testid="amma-scam-banner"
          className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#991B1B] p-8 text-center text-white"
        >
          <ShieldAlert className="h-24 w-24 animate-bounce text-white" />
          <h1 className="mt-5 text-4xl font-black tracking-tight sm:text-5xl">
            SCAM CALL BLOCKED
          </h1>
          <p className="mt-4 max-w-xl text-2xl font-semibold leading-relaxed text-rose-50">
            {ammaPhone.scam_banner_text}
          </p>
          <button
            onClick={async (e) => {
              e.stopPropagation();
              await apiPost("/api/amma/clear-scam");
              await refreshAll();
            }}
            className="mt-8 rounded-3xl bg-white px-10 py-5 text-2xl font-black text-[#991B1B] shadow-2xl"
          >
            I Understand
          </button>
        </div>
      )}

      <div className="w-full max-w-xl space-y-6">
        {/* Giant Language Switcher (High Contrast >7:1) */}
        <div className="flex justify-center gap-2.5">
          {(
            [
              ["en-IN", "English"],
              ["hi-IN", "हिन्दी"],
              ["te-IN", "తెలుగు"],
            ] as const
          ).map(([code, label]) => (
            <button
              key={code}
              onClick={(e) => {
                e.stopPropagation();
                setLang(code);
                setGreeted(true);
                playAudible(greetings[code], null, code);
              }}
              className={`rounded-2xl px-6 py-3 text-base font-extrabold transition ${
                lang === code
                  ? "bg-[#111827] text-white shadow-md"
                  : "border-2 border-[#111827]/20 bg-white text-[#111827]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Centerpiece: Giant Pulsing Tap & Speak Orb */}
        <div className="flex flex-col items-center text-center">
          <button
            onClick={(e) => {
              e.stopPropagation();
              handleOrbTap();
            }}
            data-testid="amma-voice-orb"
            className="group relative flex h-52 w-52 items-center justify-center rounded-full focus:outline-none"
          >
            <span
              className={`absolute inset-0 rounded-full ${
                recordingStory || listeningCmd
                  ? "bg-[#B91C1C]/25 animate-pulse-ring"
                  : "bg-[#14532D]/20 animate-pulse-ring"
              }`}
            />
            <span
              className={`relative flex h-44 w-44 flex-col items-center justify-center rounded-full shadow-2xl transition transform group-active:scale-95 ${
                recordingStory || listeningCmd
                  ? "bg-[#991B1B] text-white"
                  : "bg-[#14532D] text-white"
              }`}
            >
              {recordingStory ? (
                <MicOff className="h-14 w-14" />
              ) : (
                <Mic className={`h-14 w-14 ${listeningCmd ? "animate-pulse" : ""}`} />
              )}
              <span className="mt-2 text-lg font-black tracking-wide">
                {recordingStory
                  ? `STOP (${elapsedSec}s)`
                  : listeningCmd
                  ? "LISTENING..."
                  : "TAP & SPEAK"}
              </span>
            </span>
          </button>

          {/* Large High-Contrast Spoken Response Display */}
          <div
            data-testid="amma-spoken-display"
            className="mt-5 w-full rounded-3xl border-2 border-[#111827]/15 bg-white p-5 text-xl font-bold leading-relaxed text-[#111827] shadow-sm"
          >
            <div className="mb-1 flex items-center justify-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#14532D]">
              <Volume2 className="h-4 w-4" />
              {activeAction === "IDLE" ? "Voice Ready" : activeAction.replace("_", " ")}
            </div>
            {spokenText}
          </div>

          {/* Cross-Lingual English Source Proof Card (Speak Telugu/Hindi -> English Source Proof) */}
          {voiceRagProof && (
            <div className="mt-3 w-full text-left" data-testid="amma-crosslingual-proof">
              <GroundedAnswer
                data={voiceRagProof}
                title="Verified English Source Proof (Cross-Lingual Voice RAG)"
              />
            </div>
          )}
        </div>

        {/* Welfare Fall Check Override Buttons */}
        {ammaPhone.welfare_check_active && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <button
              onClick={(e) => {
                e.stopPropagation();
                answerWelfareOk();
              }}
              className="flex items-center justify-center gap-3 rounded-3xl bg-[#14532D] py-6 text-2xl font-black text-white shadow-xl"
            >
              <CheckCircle2 className="h-8 w-8" />
              YES, I&apos;M FINE
            </button>
            <button
              onClick={(e) => {
                e.stopPropagation();
                executeVoiceIntent(`Emergency help call ${persona.emergencyContactName}`, lang);
              }}
              className="flex items-center justify-center gap-3 rounded-3xl bg-[#991B1B] py-6 text-2xl font-black text-white shadow-xl"
            >
              <PhoneCall className="h-8 w-8" />
              CALL {persona.emergencyContactName.toUpperCase()}
            </button>
          </div>
        )}

        {/* Story Recorder Strip when RECORD_STORY triggered */}
        {activeAction === "RECORD_STORY" && (
          <div
            onClick={(e) => e.stopPropagation()}
            className="flex flex-wrap items-center justify-center gap-3 rounded-3xl border-2 border-[#14532D] bg-emerald-50 p-4"
          >
            <button
              onClick={() => (recordingStory ? stopStoryRecording() : startStoryRecording())}
              disabled={uploading}
              className="flex items-center gap-2 rounded-2xl bg-[#14532D] px-6 py-3.5 text-base font-black text-white"
            >
              {uploading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Mic className="h-5 w-5" />}
              {recordingStory ? `Stop & Send (${elapsedSec}s)` : "Start Recording Story"}
            </button>
            <label className="flex cursor-pointer items-center gap-2 rounded-2xl border-2 border-[#14532D] bg-white px-5 py-3.5 text-sm font-extrabold text-[#14532D]">
              <Upload className="h-4 w-4" />
              Upload Clip
              <input
                type="file"
                accept="audio/*,.wav,.mp3,.webm"
                onChange={handleClipUpload}
                className="hidden"
              />
            </label>
          </div>
        )}

        {/* 3 Oversized >7:1 High-Contrast Action Buttons (Zero Dashboard Clutter) */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {quickTiles.map((tile) => {
            const Icon = tile.icon;
            return (
              <button
                key={tile.id}
                data-testid={`amma-tile-${tile.id}`}
                onClick={(e) => {
                  e.stopPropagation();
                  executeVoiceIntent(tile.transcript[lang], lang);
                }}
                className={`flex flex-col items-center justify-center gap-3 rounded-3xl border-2 py-8 px-4 shadow-lg transition active:scale-95 ${tile.style}`}
              >
                <Icon className="h-12 w-12" />
                <span className="text-2xl font-black tracking-tight">{tile.label[lang]}</span>
              </button>
            );
          })}
        </div>

        {/* SmritiGuard Calm "Who / Where / What Next?" Memory Anchor Photo Cards */}
        <SmritiGuardAmmaHelper language={lang} onSpokenUpdate={setSpokenText} />
      </div>
    </div>
  );
}
