"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";
import { BookOpen, Dumbbell, Film, GraduationCap, Heart, Loader2, Mic, Moon, Play, Sparkles, Volume2, X } from "lucide-react";
import { apiPost, mediaUrl } from "@/lib/api";
import { getAuthProfile, hydrateTokenFromQuery, type AuthProfile } from "@/lib/auth";
import { useKutumbStore } from "@/lib/store";
import { useEventStream } from "@/lib/useEventStream";
import { attachGlobalVoiceNavGuards, speakBrowserText, stopAllVoice } from "@/lib/tts";
import { ParentPinExitButton } from "@/components/kiosk/ParentPinModal";
import { StudyBuddyTab } from "@/components/aarav/StudyBuddyTab";

const VisionGuardPanel = dynamic(() => import("@/components/agents/VisionGuardPanel"), {
  ssr: false,
  loading: () => <div className="p-6 text-center text-sm text-[#4B5563]">Starting KidsFit Camera...</div>,
});

export function AaravKiosk() {
  useEventStream();

  const storybooks = useKutumbStore((s) => s.storybooks);
  const refreshAll = useKutumbStore((s) => s.refreshAll);

  const [activeMovieBook, setActiveMovieBook] = useState<any | null>(null);
  const [kidsTab, setKidsTab] = useState<"stories" | "study">("stories");
  const [kidsFitOpen, setKidsFitOpen] = useState(false);
  const [listening, setListening] = useState(false);
  const [renderingId, setRenderingId] = useState<string | null>(null);
  const [profile, setProfile] = useState<AuthProfile | null>(null);
  const [buddyMessage, setBuddyMessage] = useState(
    'Tap any picture to hear its name, or press the mic and say "Play story" or "Let\'s exercise"!'
  );
  const isDemo = profile ? profile.is_demo !== false : true;
  const childMember = profile?.members?.find((m) => m.role === "child");
  const childName = isDemo ? "Aarav" : childMember?.name || "Kids";
  const elderMember = profile?.members?.find((m) => m.role === "elder");
  const elderName = isDemo ? "Amma" : elderMember?.name || "Grandparent";
  const recRef = useRef<any>(null);
  const activeVideoRef = useRef<HTMLVideoElement | null>(null);

  const stopAllMediaHere = () => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    stopAllVoice();
    if (activeVideoRef.current) {
      try {
        activeVideoRef.current.pause();
        activeVideoRef.current.currentTime = 0;
      } catch {}
    }
    if (typeof document !== "undefined") {
      document.querySelectorAll("audio, video").forEach((el) => {
        const m = el as HTMLMediaElement;
        try {
          m.pause();
          m.currentTime = 0;
        } catch {}
      });
    }
  };

  useEffect(() => {
    setProfile(getAuthProfile());
    hydrateTokenFromQuery().then(() => setProfile(getAuthProfile())).catch(() => {});
    const detach = attachGlobalVoiceNavGuards();
    return () => {
      detach();
      stopAllMediaHere();
      try {
        recRef.current?.stop();
      } catch {}
    };
  }, []);

  const launchMovie = async (book: any) => {
    // Strictly cancel any active TTS & pause/reset all media refs so ONLY Amma's story plays (zero overlapping voices!)
    stopAllMediaHere();
    setKidsFitOpen(false);
    let target = book;
    if (!book.movie_url) {
      setRenderingId(book.id);
      setBuddyMessage(`Preparing ${book.title}...`);
      try {
        const res = await apiPost<any>("/api/cinema/generate", {
          story_id: book.id,
          mode: "hybrid",
          duration: "5s",
          trigger_luma: false,
        });
        await refreshAll();
        target = { ...book, movie_url: res.movie_url };
      } catch {
        // play voice narration fallback cleanly
      } finally {
        setRenderingId(null);
      }
    }
    stopAllMediaHere();
    setActiveMovieBook(target);
    setBuddyMessage(`Now playing: ${target.title}`);
  };

  const handleVoiceCommand = async (transcript: string) => {
    try {
      const res = await apiPost<any>("/api/voice/route-intent", {
        persona: "aarav",
        transcript,
        language: "en-IN",
      });
      setBuddyMessage(res.spoken_response);
      speakBrowserText(res.spoken_response, "en-IN");

      if (res.action === "START_KIDSFIT") {
        setActiveMovieBook(null);
        setKidsFitOpen(true);
      } else if ((res.action === "PLAY_STORY" || res.action === "PLAY_LATEST") && res.payload?.story_id) {
        const found = storybooks.find((b) => b.id === res.payload.story_id) || storybooks[0];
        if (found) {
          await launchMovie(found);
        }
      }
    } catch {
      setBuddyMessage("Oops! Tap the microphone and try saying that again!");
    }
  };

  const handleMicCompanion = () => {
    if (listening) {
      setListening(false);
      try {
        recRef.current?.stop();
      } catch {}
      return;
    }

    const SpeechRec =
      typeof window !== "undefined"
        ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
        : null;

    if (!SpeechRec) {
      // Headless/no-mic fallback: route "Play mango story" cleanly
      handleVoiceCommand("Play mango story");
      return;
    }

    try {
      const rec = new SpeechRec();
      rec.lang = "en-IN";
      rec.continuous = false;
      rec.interimResults = false;
      rec.onresult = (ev: any) => {
        const txt = ev.results?.[0]?.[0]?.transcript || "";
        setListening(false);
        if (txt.trim()) handleVoiceCommand(txt);
      };
      rec.onerror = () => setListening(false);
      rec.onend = () => setListening(false);
      recRef.current = rec;
      rec.start();
      setListening(true);
      setBuddyMessage('Listening! Say "Play mango story", "Play boat story", or "Let\'s exercise"!');
    } catch {
      setListening(false);
    }
  };

  return (
    <div
      data-testid="aarav-kiosk-screen"
      className="min-h-screen bg-gradient-to-b from-[#FEF9C3] via-[#FFFBEB] to-[#E0F2FE] pb-32 text-slate-900"
    >
      {/* Discreet Parent PIN Exit Lock (ONLY exit back to /parent) */}
      <ParentPinExitButton />

      <div className="mx-auto max-w-5xl space-y-7 px-4 py-7 sm:px-6">
        {/* Playful Illustrated Kids Header (Completely Distinct from Adult Dashboard) */}
        <header className="flex flex-wrap items-center justify-between gap-4 rounded-[32px] border-2 border-amber-300/80 bg-white/95 p-5 shadow-lg sm:p-6">
          <div className="flex items-center gap-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-3xl bg-gradient-to-br from-amber-400 to-orange-500 text-white shadow-md">
              <Moon className="h-9 w-9" />
            </div>
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-100 px-3 py-0.5 text-[11px] font-black text-sky-800">
                <Sparkles className="h-3.5 w-3.5 text-amber-500" />
                Kids Adventure Tablet
              </div>
              <h1 className="mt-1 text-2xl font-black tracking-tight text-slate-900 sm:text-3xl">
                {childName}&apos;s Storytime &amp; Study Club
              </h1>
              <p data-testid="aarav-buddy-message" className="mt-0.5 text-sm font-semibold text-slate-600">
                {buddyMessage}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="flex rounded-2xl bg-[#FAF8F5] p-1 border border-[#F3E2B8]">
              <button
                type="button"
                onClick={() => {
                  stopAllMediaHere();
                  setKidsFitOpen(false);
                  setKidsTab("stories");
                }}
                data-testid="aarav-tab-stories"
                className={`flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-black transition ${
                  kidsTab === "stories" && !kidsFitOpen
                    ? "bg-[#D97706] text-white shadow-sm"
                    : "text-[#57534E] hover:text-[#1F2937]"
                }`}
              >
                <BookOpen className="h-4 w-4" />
                Bedtime Stories
              </button>
              <button
                type="button"
                onClick={() => {
                  stopAllMediaHere();
                  setActiveMovieBook(null);
                  setKidsFitOpen(false);
                  setKidsTab("study");
                }}
                data-testid="aarav-tab-studybuddy"
                className={`flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-black transition ${
                  kidsTab === "study" && !kidsFitOpen
                    ? "bg-[#2E7D5B] text-white shadow-sm"
                    : "text-[#57534E] hover:text-[#1F2937]"
                }`}
              >
                <GraduationCap className="h-4 w-4" />
                StudyBuddy Tutor
              </button>
            </div>

            <button
              onClick={() => {
                stopAllMediaHere();
                setActiveMovieBook(null);
                setKidsFitOpen(!kidsFitOpen);
                if (!kidsFitOpen) {
                  speakBrowserText("Yay! Let's stretch and exercise together!", "en-IN");
                }
              }}
              data-testid="aarav-kidsfit-btn"
              className={`flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-extrabold shadow-sm transition ${
                kidsFitOpen
                  ? "bg-[#2E7D5B] text-white"
                  : "bg-[#FEF3C7] text-[#B45309] hover:bg-[#FDE68A]"
              }`}
            >
              <Dumbbell className="h-4 w-4" />
              {kidsFitOpen ? "Back to Stories" : "KidsFit Play!"}
            </button>
          </div>
        </header>

        {/* KidsFit Exercise View OR StudyBuddy Tutor OR Bedtime Stories */}
        {kidsFitOpen ? (
          <section className="warm-card rounded-3xl bg-[#0F172A] p-5 text-white">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 text-lg font-extrabold text-amber-300">
                <Sparkles className="h-5 w-5" />
                {childName}&apos;s Fun Stretch &amp; Posture Coach
              </div>
              <button
                onClick={() => setKidsFitOpen(false)}
                className="rounded-xl bg-slate-800 px-3 py-1.5 text-xs font-bold text-white"
              >
                Close
              </button>
            </div>
            <VisionGuardPanel />
          </section>
        ) : kidsTab === "study" ? (
          <StudyBuddyTab />
        ) : (
          <>
            {/* Active Bedtime Movie Cinema Player */}
            {activeMovieBook && (
              <section
                data-testid="aarav-active-cinema"
                className="warm-card overflow-hidden rounded-3xl border-2 border-[#D97706]/50 bg-[#111827] text-white shadow-2xl"
              >
                <div className="flex items-center justify-between bg-[#1F2937] px-5 py-3">
                  <div className="flex items-center gap-2">
                    <Film className="h-5 w-5 text-amber-300" />
                    <span className="text-base font-extrabold">{activeMovieBook.title}</span>
                    {activeMovieBook.has_real_voice && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-bold text-emerald-300">
                        <Heart className="h-3 w-3 fill-rose-400 text-rose-400" />
                        {elderName}&apos;s Real Voice
                      </span>
                    )}
                  </div>
                  <button
                    onClick={() => {
                      stopAllMediaHere();
                      setActiveMovieBook(null);
                    }}
                    className="rounded-xl bg-slate-700 p-1.5 text-white hover:bg-slate-600"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
                {activeMovieBook.movie_url ? (
                  <video
                    ref={activeVideoRef}
                    src={mediaUrl(activeMovieBook.movie_url)}
                    controls
                    autoPlay
                    playsInline
                    className="aspect-video w-full max-h-[420px] bg-black object-contain"
                  />
                ) : (
                  <div className="p-8 text-center">
                    <Volume2 className="mx-auto h-12 w-12 text-amber-300" />
                    <p className="mt-3 text-lg">{activeMovieBook.narration_text}</p>
                  </div>
                )}
              </section>
            )}

            {/* Generously Spaced Early-Reader Picture Cards */}
            {storybooks.length === 0 ? (
              <section className="warm-card rounded-[28px] bg-white p-10 text-center">
                <Moon className="mx-auto h-12 w-12 text-[#D97706]" />
                <h2 className="mt-3 text-xl font-extrabold text-[#1F2937]">
                  No bedtime stories recorded yet
                </h2>
                <p className="mx-auto mt-2 max-w-md text-sm text-[#57534E]">
                  Record a voice memory on the Elder Kiosk or Parent Dashboard and it will appear here as an illustrated bedtime movie!
                </p>
              </section>
            ) : (
            <section className="grid grid-cols-1 gap-6 sm:grid-cols-2">
              {storybooks.map((book) => {
                const cover = book.panels?.[0]?.image_url;
                const isRendering = renderingId === book.id;
                return (
                  <article
                    key={book.id}
                    data-testid={`aarav-picture-card-${book.id}`}
                    className="warm-card warm-card-hover overflow-hidden rounded-[28px] bg-white"
                  >
                    {/* Single tap on picture speaks the story title aloud! */}
                    <button
                      onClick={() => {
                        setBuddyMessage(`${book.title} — tap Play Movie to watch!`);
                        speakBrowserText(book.title, "en-IN");
                      }}
                      className="relative block w-full text-left focus:outline-none"
                    >
                      {cover && (
                        <img
                          src={mediaUrl(cover)}
                          alt={book.title}
                          className="aspect-[16/10] w-full object-cover"
                        />
                      )}
                      {book.has_real_voice && (
                        <span className="absolute left-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/95 px-3 py-1 text-xs font-extrabold text-[#2E7D5B] shadow">
                          <Heart className="h-3.5 w-3.5 fill-[#DC2626] text-[#DC2626]" />
                          {elderName}&apos;s Real Voice
                        </span>
                      )}
                      <span className="absolute bottom-3 right-3 rounded-full bg-black/55 px-3 py-1 text-xs font-bold text-white backdrop-blur">
                        <Volume2 className="mr-1 inline h-3.5 w-3.5" />
                        Tap Picture
                      </span>
                    </button>

                    <div className="flex items-center justify-between gap-3 p-5">
                      <h2 className="text-xl font-extrabold text-[#1F2937]">{book.title}</h2>
                      <button
                        onClick={() => launchMovie(book)}
                        disabled={isRendering}
                        data-testid={`aarav-play-btn-${book.id}`}
                        className="flex shrink-0 items-center gap-2 rounded-2xl bg-[#2E7D5B] px-5 py-3 text-sm font-black text-white shadow-md transition hover:bg-[#24664A] disabled:opacity-60"
                      >
                        {isRendering ? (
                          <Loader2 className="h-5 w-5 animate-spin" />
                        ) : (
                          <Play className="h-5 w-5 fill-white" />
                        )}
                        Play
                      </button>
                    </div>
                  </article>
                );
              })}
            </section>
            )}
          </>
        )}
      </div>

      {/* Big Friendly Fixed Bottom Voice Mic Companion */}
      <div className="fixed inset-x-0 bottom-5 z-40 flex justify-center px-4">
        <div className="flex items-center gap-2 rounded-full border-2 border-[#D97706]/40 bg-white/95 p-2 shadow-2xl backdrop-blur">
          <button
            onClick={handleMicCompanion}
            data-testid="aarav-voice-mic"
            className={`flex items-center gap-3 rounded-full px-7 py-4 text-base font-black text-white shadow-lg transition active:scale-95 ${
              listening
                ? "bg-[#DC2626] animate-pulse"
                : "bg-gradient-to-r from-[#D97706] to-[#EA580C] hover:brightness-105"
            }`}
          >
            <Mic className="h-6 w-6" />
            {listening ? `Listening to ${childName}...` : "Tap & Ask for a Story!"}
          </button>
          {isDemo && (
            <button
              onClick={() => handleVoiceCommand("Play mango story")}
              data-testid="aarav-quick-mango"
              className="hidden rounded-full bg-[#FEF3C7] px-4 py-3 text-xs font-extrabold text-[#92400E] hover:bg-[#FDE68A] sm:block"
            >
              &ldquo;Play Mango Story&rdquo;
            </button>
          )}
          <button
            onClick={() => handleVoiceCommand("Let's exercise")}
            data-testid="aarav-quick-exercise"
            className="hidden rounded-full bg-emerald-50 px-4 py-3 text-xs font-extrabold text-[#2E7D5B] hover:bg-emerald-100 sm:block"
          >
            &ldquo;Let&apos;s Exercise!&rdquo;
          </button>
        </div>
      </div>
    </div>
  );
}
