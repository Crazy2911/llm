"use client";

import { useEffect, useState } from "react";
import { Loader2, RefreshCw, Sun, Volume2 } from "lucide-react";
import { apiGet, mediaUrl } from "@/lib/api";
import { playManagedAudio, speakBrowserText, stopAllVoice } from "@/lib/tts";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

export function MorningBriefingCard() {
  const [lang, setLang] = useState<"en" | "te" | "hi">("en");
  const [briefing, setBriefing] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  const loadBriefing = async (targetLang = lang, withAudio = false) => {
    setLoading(true);
    try {
      const res = await apiGet<any>(`/api/briefing/daily?lang=${targetLang}&audio=${withAudio}`);
      setBriefing(res);
      if (withAudio && res?.spoken_summary) {
        stopAllVoice();
        setSpeaking(true);
        const bcp = targetLang === "te" ? "te-IN" : targetLang === "hi" ? "hi-IN" : "en-IN";
        if (res.audio_url) {
          playManagedAudio(mediaUrl(res.audio_url), res.spoken_summary, bcp);
        } else {
          speakBrowserText(res.spoken_summary, bcp);
        }
        setTimeout(() => setSpeaking(false), 3500);
      }
    } catch {
      // ignore gracefully
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBriefing(lang, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang]);

  return (
    <section
      data-testid="morning-briefing-card"
      className="warm-card rounded-3xl border border-[#F3E2B8] bg-gradient-to-br from-[#FFFDF7] via-white to-[#F0F9F4] p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#FEF3C7] text-[#D97706]">
            <Sun className="h-6 w-6" />
          </div>
          <div>
            <h2 className="text-base font-bold text-[#1F2937]">
              Proactive Morning Family Briefing
            </h2>
            <p className="text-xs text-[#6B7280]">
              Daily 7:30 AM sweep across doses, refills, labs, policy renewals, weather &amp; schemes
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-full border border-[#E7E0D6] bg-white p-0.5 text-xs">
            {(
              [
                ["en", "EN"],
                ["te", "తెలుగు"],
                ["hi", "हिन्दी"],
              ] as const
            ).map(([code, lbl]) => (
              <button
                key={code}
                type="button"
                data-testid={`briefing-lang-${code}`}
                onClick={() => {
                  setLang(code);
                  loadBriefing(code, false);
                }}
                className={`rounded-full px-3 py-1 font-bold transition ${
                  lang === code ? "bg-[#2E7D5B] text-white" : "text-[#4B5563] hover:text-[#1F2937]"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={() => loadBriefing(lang, true)}
            data-testid="briefing-audio-btn"
            className="inline-flex items-center gap-1.5 rounded-full bg-[#2E7D5B] px-3.5 py-1.5 text-xs font-bold text-white shadow-sm hover:bg-[#24664A] disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Volume2 className="h-3.5 w-3.5" />}
            {speaking ? "Playing..." : "Listen (Edge-TTS)"}
          </button>

          <button
            type="button"
            onClick={() => loadBriefing(lang, false)}
            className="rounded-full border border-[#E7E0D6] bg-white p-1.5 text-[#4B5563] hover:text-[#1F2937]"
            title="Refresh Briefing"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {briefing?.spoken_summary && (
        <div
          data-testid="briefing-spoken-summary"
          className="mt-4 rounded-2xl border border-[#F3E2B8] bg-white px-4 py-3 text-xs font-semibold leading-relaxed text-[#1F2937]"
        >
          {briefing.spoken_summary}
        </div>
      )}

      {briefing?.highlights?.length > 0 && (
        <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {briefing.highlights.map((h: any, idx: number) => (
            <div
              key={idx}
              className={`rounded-2xl border p-3 text-xs ${
                h.severity === "AMBER"
                  ? "border-[#FDE68A] bg-[#FFFBEB]"
                  : "border-[#D1E7DD] bg-[#F0F9F4]/60"
              }`}
            >
              <div className="font-bold text-[#1F2937]">{h.category}</div>
              <p className="mt-1 text-[#4B5563] leading-relaxed">{h.text}</p>
            </div>
          ))}
        </div>
      )}

      {briefing?.rag_grounding && (
        <div className="mt-4">
          <GroundedAnswer
            data={briefing.rag_grounding}
            title="Cited Daily Care Guidance"
            showTrace={false}
          />
        </div>
      )}
    </section>
  );
}
