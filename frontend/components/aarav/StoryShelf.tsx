"use client";

import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  Download,
  Film,
  Heart,
  Loader2,
  Moon,
  Pause,
  Play,
  Sparkles,
  Square,
  Volume2,
  Wand2,
} from "lucide-react";
import { apiGet, apiPost, mediaUrl } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";
import { speakBrowserText, stopBrowserSpeech } from "@/lib/tts";

function formatSec(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function StoryShelf() {
  const storybooks = useKutumbStore((s) => s.storybooks);
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const familyOverview = useKutumbStore((s) => s.familyOverview);

  const [playingId, setPlayingId] = useState<string | null>(null);
  const [moviePlayingId, setMoviePlayingId] = useState<string | null>(null);
  const [isPaused, setIsPaused] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  // Per-card AI Cinema options (credit-safe: explicit user click only!)
  const [cinemaMode, setCinemaMode] = useState<"hybrid" | "multi_clip">("hybrid");
  const [lumaDuration, setLumaDuration] = useState<"5s" | "9s">("5s");
  const [generatingBookId, setGeneratingBookId] = useState<string | null>(null);
  const [cinemaStatus, setCinemaStatus] = useState<Record<string, string>>({});

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const videoRefs = useRef<Record<string, HTMLVideoElement | null>>({});

  useEffect(() => {
    return () => {
      stopBrowserSpeech();
      if (audioRef.current) audioRef.current.pause();
    };
  }, []);

  const stopAll = () => {
    stopBrowserSpeech();
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    Object.values(videoRefs.current).forEach((v) => {
      if (v) {
        v.pause();
        v.currentTime = 0;
      }
    });
    setPlayingId(null);
    setMoviePlayingId(null);
    setIsPaused(false);
    setCurrentTime(0);
    setDuration(0);
  };

  const togglePlayVoice = (book: any) => {
    const isRealVoice = Boolean(book.has_real_voice && book.recorded_audio_url);

    if (playingId === book.id && !moviePlayingId) {
      if (isRealVoice && audioRef.current) {
        if (audioRef.current.paused) {
          audioRef.current.play().catch(() => {});
          setIsPaused(false);
        } else {
          audioRef.current.pause();
          setIsPaused(true);
        }
        return;
      }
      stopAll();
      return;
    }

    stopAll();
    setPlayingId(book.id);
    setIsPaused(false);

    if (isRealVoice && audioRef.current) {
      audioRef.current.src = mediaUrl(book.recorded_audio_url);
      audioRef.current.currentTime = 0;
      setDuration(Number(book.audio_duration_sec || 0));
      audioRef.current.play().catch(() => {});
      return;
    }

    if (book.audio_url && !isRealVoice && audioRef.current) {
      audioRef.current.src = mediaUrl(book.audio_url);
      audioRef.current.play().catch(() => {
        speakBrowserText(book.narration_text, book.language || "en-IN", () => setPlayingId(null));
      });
    } else {
      speakBrowserText(book.narration_text, book.language || "en-IN", () => setPlayingId(null));
    }
  };

  const playAnimatedMovie = async (book: any) => {
    // If already playing this movie, toggle pause/resume
    if (moviePlayingId === book.id) {
      const vid = videoRefs.current[book.id];
      if (vid) {
        if (vid.paused) {
          vid.play().catch(() => {});
          if (book.has_real_voice && audioRef.current) audioRef.current.play().catch(() => {});
          setIsPaused(false);
        } else {
          vid.pause();
          if (book.has_real_voice && audioRef.current) audioRef.current.pause();
          setIsPaused(true);
        }
      }
      return;
    }

    stopAll();

    // If this story doesn't have a cached MP4 yet, render fast local Hybrid MP4 ($0 AWS cost) first!
    let targetBook = book;
    if (!book.movie_url) {
      setGeneratingBookId(book.id);
      setCinemaStatus((prev) => ({ ...prev, [book.id]: "Building animated bedtime movie..." }));
      try {
        let res = await apiPost<any>("/api/cinema/generate", {
          story_id: book.id,
          mode: "hybrid",
          duration: "5s",
          trigger_luma: false,
          async_render: true,
        });
        // Poll background FFmpeg stitching status cleanly until completed
        if (res.job_id && (res.status === "queued" || res.status === "running")) {
          for (let attempt = 0; attempt < 30; attempt++) {
            await new Promise((r) => setTimeout(r, 1200));
            const st = await apiGet<any>(`/api/cinema/status/${res.job_id}`);
            res = st;
            if (st.status === "completed" || st.status === "failed") break;
          }
        }
        await refreshAll();
        targetBook = { ...book, movie_url: res.movie_url, movie_duration_sec: res.duration_sec };
        setCinemaStatus((prev) => ({
          ...prev,
          [book.id]: res.movie_url ? `Ready (${res.duration_sec || 6}s animated MP4)` : res.detail || "Render finished",
        }));
      } catch (err: any) {
        setCinemaStatus((prev) => ({ ...prev, [book.id]: `Render note: ${err?.message}` }));
        setGeneratingBookId(null);
        return;
      } finally {
        setGeneratingBookId(null);
      }
    }

    setMoviePlayingId(targetBook.id);
    setPlayingId(targetBook.id);
    setIsPaused(false);

    // Sync <video> + Grandma's real voice <audio> cleanly on next paint
    setTimeout(() => {
      const vid = videoRefs.current[targetBook.id];
      if (vid) {
        vid.currentTime = 0;
        vid.muted = false;
        vid.play().catch(() => {
          vid.muted = true;
          vid.play().catch(() => {});
        });
      }
    }, 120);
  };

  const triggerLiveLumaVideo = async (book: any) => {
    setGeneratingBookId(book.id);
    const estCost = lumaDuration === "9s" ? (cinemaMode === "multi_clip" ? 20.25 : 6.75) : (cinemaMode === "multi_clip" ? 11.25 : 3.75);
    setCinemaStatus((prev) => ({
      ...prev,
      [book.id]: familyOverview?.use_aws
        ? `Submitting live Luma Ray2 (${lumaDuration}, est. $${estCost.toFixed(2)})...`
        : "Rendering local Hybrid Ken Burns cinema movie ($0.00 — enable USE_AWS=true for live Luma Ray2)...",
    }));
    try {
      const job = await apiPost<any>("/api/cinema/generate", {
        story_id: book.id,
        mode: cinemaMode,
        duration: lumaDuration,
        trigger_luma: Boolean(familyOverview?.use_aws),
      });
      if (job.status === "running" && job.job_id) {
        setCinemaStatus((prev) => ({
          ...prev,
          [book.id]: `Luma Ray2 rendering in progress (Job ${job.job_id})...`,
        }));
        const pollTimer = setInterval(async () => {
          try {
            const st = await apiGet<any>(`/api/cinema/job/${job.job_id}`);
            if (st.status === "completed") {
              clearInterval(pollTimer);
              setGeneratingBookId(null);
              setCinemaStatus((prev) => ({ ...prev, [book.id]: st.detail || "Movie ready!" }));
              await refreshAll();
            } else if (st.status === "failed") {
              clearInterval(pollTimer);
              setGeneratingBookId(null);
              setCinemaStatus((prev) => ({ ...prev, [book.id]: `Job note: ${st.detail}` }));
            }
          } catch {
            clearInterval(pollTimer);
            setGeneratingBookId(null);
          }
        }, 4000);
      } else {
        setGeneratingBookId(null);
        setCinemaStatus((prev) => ({ ...prev, [book.id]: job.detail || "Animated movie ready!" }));
        await refreshAll();
      }
    } catch (err: any) {
      setGeneratingBookId(null);
      setCinemaStatus((prev) => ({ ...prev, [book.id]: `Error: ${err?.message}` }));
    }
  };

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = Number(e.target.value);
    setCurrentTime(val);
    if (audioRef.current) audioRef.current.currentTime = val;
  };

  return (
    <div className="space-y-6" data-testid="aarav-storybook-view">
      <audio
        ref={audioRef}
        data-testid="real-voice-audio-element"
        preload="metadata"
        onLoadedMetadata={(e) => {
          const d = e.currentTarget.duration;
          if (Number.isFinite(d) && d > 0) setDuration(d);
        }}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onEnded={() => {
          setPlayingId(null);
          setIsPaused(false);
          setCurrentTime(0);
        }}
        className="hidden"
      />

      {/* Warm Whimsical Bedtime Cinema Hero */}
      <div className="warm-card rounded-3xl border border-[#F3E2B8] bg-gradient-to-r from-[#FFF8EB] via-[#FFFDF7] to-[#F3F0FF] p-6 sm:p-7">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#FEF3C7] text-[#D97706]">
              <Moon className="h-8 w-8" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-2xl font-extrabold text-[#1F2937]">
                  Aarav&apos;s Storybook Cinema
                </h2>
                <span className="rounded-full bg-[#FEF3C7] px-3 py-0.5 text-xs font-bold text-[#B45309]">
                  Bedtime · 8:30 PM
                </span>
              </div>
              <p className="mt-1 text-sm text-[#57534E]">
                Grandma&apos;s real voice stories from Vijayawada, lovingly turned into illustrated watercolor movies.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 rounded-2xl border border-[#F3E2B8] bg-white px-4 py-2 text-xs font-bold text-[#B45309] shadow-sm">
            <Sparkles className="h-4 w-4 text-[#D97706]" />
            {storybooks.length} Bedtime Stories Ready
          </div>
        </div>
      </div>

      {/* Storybook Cinema Cards */}
      <div className="space-y-6">
        {storybooks.map((book) => {
          const isRealVoice = Boolean(book.has_real_voice && book.recorded_audio_url);
          const isPlayingVoice = playingId === book.id && !moviePlayingId;
          const isPlayingMovie = moviePlayingId === book.id;
          const isGenerating = generatingBookId === book.id;
          const effDuration = duration || Number(book.audio_duration_sec || 0) || 1;
          const progressPct =
            isPlayingVoice && isRealVoice ? Math.min(100, (currentTime / effDuration) * 100) : 0;
          const activePanelIndex =
            isPlayingVoice && isRealVoice
              ? Math.min(3, Math.floor((currentTime / effDuration) * 3) + 1)
              : null;

          return (
            <article
              key={book.id}
              data-testid={`storybook-card-${book.id}`}
              className={`warm-card rounded-3xl p-5 sm:p-6 transition ${
                isRealVoice ? "border-[#2E7D5B]/40 ring-1 ring-[#2E7D5B]/15" : ""
              }`}
            >
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="rounded-2xl bg-amber-50 p-2.5 text-[#D97706]">
                    <BookOpen className="h-6 w-6" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-lg font-extrabold text-[#1F2937]">{book.title}</h3>
                      {isRealVoice ? (
                        <span
                          data-testid="ammas-real-voice-badge"
                          className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-[#2E7D5B]/30 px-2.5 py-0.5 text-[11px] font-bold text-[#2E7D5B]"
                        >
                          <Heart className="h-3 w-3 fill-[#DC2626] text-[#DC2626]" />
                          Amma&apos;s Real Voice
                          {book.audio_duration_sec ? ` (${Number(book.audio_duration_sec).toFixed(1)}s)` : ""}
                        </span>
                      ) : (
                        <span
                          data-testid="ai-narration-fallback-badge"
                          className="inline-flex items-center gap-1 rounded-full border border-[#E5DFD5] bg-[#FAF8F5] px-2.5 py-0.5 text-[10px] font-semibold text-[#6B7280]"
                        >
                          AI Narration Fallback
                        </span>
                      )}
                      {book.movie_url && (
                        <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[10px] font-bold text-indigo-700">
                          Animated Movie Ready
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[#6B7280]">
                      Told by <strong className="text-[#1F2937]">{book.narrated_by}</strong> · {book.date}
                    </p>
                  </div>
                </div>

                {/* Primary Consumer Controls */}
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => playAnimatedMovie(book)}
                    disabled={isGenerating}
                    data-testid={`play-movie-btn-${book.id}`}
                    className="flex items-center gap-2 rounded-2xl bg-[#2E7D5B] px-4 py-2.5 text-xs font-extrabold text-white shadow-sm transition hover:bg-[#24664A] disabled:opacity-60"
                  >
                    {isGenerating ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : isPlayingMovie && !isPaused ? (
                      <Pause className="h-4 w-4" />
                    ) : (
                      <Film className="h-4 w-4" />
                    )}
                    {isGenerating
                      ? "Preparing Movie..."
                      : isPlayingMovie && !isPaused
                      ? "Pause Bedtime Movie"
                      : "Play Animated Bedtime Movie"}
                  </button>

                  <button
                    onClick={() => togglePlayVoice(book)}
                    data-testid={isRealVoice ? "play-real-voice-btn" : `play-story-btn-${book.id}`}
                    className={`flex items-center gap-2 rounded-2xl border px-4 py-2.5 text-xs font-bold transition ${
                      isPlayingVoice && !isPaused
                        ? "border-[#DC2626] bg-[#DC2626] text-white"
                        : "border-[#E5DFD5] bg-[#FAF8F5] text-[#1F2937] hover:border-[#D97706]"
                    }`}
                  >
                    {isPlayingVoice && !isPaused ? (
                      isRealVoice ? <Pause className="h-3.5 w-3.5" /> : <Square className="h-3.5 w-3.5" />
                    ) : (
                      <Play className="h-3.5 w-3.5 text-[#D97706]" />
                    )}
                    {isRealVoice ? "Play Voice Only" : "Listen Aloud"}
                  </button>
                </div>
              </div>

              {/* Animated Bedtime Movie Player (<video> synced with Grandma's real voice) */}
              {book.movie_url && (
                <div
                  data-testid="storybook-movie-player"
                  className="mb-5 overflow-hidden rounded-2xl border border-[#E6E0D6] bg-[#111827] shadow-md"
                >
                  <video
                    ref={(el) => {
                      videoRefs.current[book.id] = el;
                    }}
                    src={mediaUrl(book.movie_url)}
                    controls
                    playsInline
                    onPlay={() => {
                      setMoviePlayingId(book.id);
                      setIsPaused(false);
                    }}
                    onPause={() => setIsPaused(true)}
                    onEnded={() => {
                      setMoviePlayingId(null);
                      setPlayingId(null);
                      setIsPaused(false);
                    }}
                    className="aspect-video w-full max-h-[380px] object-contain bg-black"
                  />
                  <div className="flex flex-wrap items-center justify-between gap-2 bg-[#1F2937] px-4 py-2 text-xs text-slate-200">
                    <span className="flex items-center gap-2">
                      <Film className="h-3.5 w-3.5 text-amber-300" />
                      {isRealVoice
                        ? "Animated Bedtime Movie · Synced with Amma's Real Voice"
                        : "Animated Bedtime Movie · Watercolor Cinema"}
                    </span>
                    <a
                      href={mediaUrl(book.movie_url)}
                      download={`${book.title.replace(/\s+/g, "_")}.mp4`}
                      className="flex items-center gap-1 font-semibold text-amber-300 hover:text-amber-200"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download MP4
                    </a>
                  </div>
                </div>
              )}

              {/* Live Progress Bar for Real Recorded Voice */}
              {isRealVoice && (
                <div
                  data-testid="real-voice-progress-bar"
                  className="mb-4 rounded-2xl border border-[#D1E7DD] bg-[#F0F9F4] px-4 py-3"
                >
                  <div className="mb-1.5 flex items-center justify-between text-[11px] font-semibold text-[#2E7D5B]">
                    <span>
                      {isPlayingVoice
                        ? `Playing Scene ${activePanelIndex} of 3 · ${isPaused ? "Paused" : "Amma Speaking"}`
                        : "Grandma's recorded voice synced to these 3 scenes"}
                    </span>
                    <span>
                      {formatSec(isPlayingVoice ? currentTime : 0)} /{" "}
                      {formatSec(isPlayingVoice ? effDuration : Number(book.audio_duration_sec || 0))}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={effDuration}
                    step={0.1}
                    value={isPlayingVoice ? currentTime : 0}
                    onChange={handleSeek}
                    disabled={!isPlayingVoice}
                    className="w-full accent-[#2E7D5B]"
                  />
                  <div className="mt-1 grid grid-cols-3 gap-1 text-center text-[10px] text-[#57534E]">
                    {[1, 2, 3].map((p) => (
                      <span
                        key={p}
                        className={`rounded py-0.5 ${
                          activePanelIndex === p ? "bg-[#2E7D5B] font-bold text-white" : ""
                        }`}
                      >
                        Scene {p} {activePanelIndex === p ? `(${progressPct.toFixed(0)}%)` : ""}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* 3 Illustrated Watercolor Panels */}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                {(book.panels || []).map((panel: any) => {
                  const isPanelActive = activePanelIndex === panel.panel_index;
                  return (
                    <div
                      key={panel.panel_index}
                      data-testid={`story-panel-${panel.panel_index}`}
                      className={`relative overflow-hidden rounded-2xl border bg-white transition-all duration-300 ${
                        isPanelActive
                          ? "scale-[1.02] border-[#2E7D5B] ring-2 ring-[#2E7D5B]/40 shadow-lg"
                          : "border-[#ECE7DF]"
                      }`}
                    >
                      {isPanelActive && (
                        <span className="absolute right-2.5 top-2.5 z-10 rounded-full bg-[#2E7D5B] px-2.5 py-0.5 text-[10px] font-extrabold text-white shadow">
                          NOW PLAYING
                        </span>
                      )}
                      <img
                        src={mediaUrl(panel.image_url)}
                        alt={panel.caption}
                        className="aspect-[5/3] w-full object-cover"
                      />
                      <div className="p-3 text-xs leading-relaxed text-[#374151]">
                        <span className="mr-1.5 font-bold text-[#D97706]">#{panel.panel_index}</span>
                        {panel.caption}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Story Transcript + Credit-Safe Optional Live AI Video Generator */}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] px-4 py-3 text-xs">
                <div className="flex items-start gap-2 text-[#4B5563] max-w-2xl">
                  <Volume2 className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
                  <p className="italic">&ldquo;{book.narration_text}&rdquo;</p>
                </div>

                {/* Credit-Protected Opt-In Live AI Video Control */}
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={cinemaMode}
                    onChange={(e) => setCinemaMode(e.target.value as any)}
                    className="rounded-lg border border-[#E5DFD5] bg-white px-2 py-1 text-[11px] font-medium text-[#374151]"
                  >
                    <option value="hybrid">Hybrid Cinema (Fast)</option>
                    <option value="multi_clip">Multi-Clip Chain (3 Scenes)</option>
                  </select>
                  <select
                    value={lumaDuration}
                    onChange={(e) => setLumaDuration(e.target.value as any)}
                    className="rounded-lg border border-[#E5DFD5] bg-white px-2 py-1 text-[11px] font-medium text-[#374151]"
                  >
                    <option value="5s">5s ($3.75 AWS)</option>
                    <option value="9s">9s ($6.75 AWS)</option>
                  </select>
                  <button
                    onClick={() => triggerLiveLumaVideo(book)}
                    disabled={isGenerating}
                    data-testid={`generate-luma-btn-${book.id}`}
                    className="flex items-center gap-1.5 rounded-xl border border-[#D97706]/40 bg-amber-50 px-3 py-1.5 text-[11px] font-bold text-[#B45309] hover:bg-amber-100 disabled:opacity-50"
                  >
                    <Wand2 className="h-3.5 w-3.5" />
                    Generate Live AI Video (Luma Ray2)
                  </button>
                </div>
              </div>

              {cinemaStatus[book.id] && (
                <p className="mt-2 text-xs font-semibold text-[#2E7D5B]">{cinemaStatus[book.id]}</p>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
