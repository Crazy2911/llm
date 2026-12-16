"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Brain,
  CloudSun,
  FileKey2,
  Landmark,
  Loader2,
  Pill,
  RefreshCw,
  Sun,
  Volume2,
} from "lucide-react";
import { apiGet, mediaUrl } from "@/lib/api";
import { getIstTimeGreeting } from "@/lib/persona";
import { playManagedAudio, speakBrowserText, stopAllVoice } from "@/lib/tts";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

function iconForCategory(category: string, isAlert: boolean) {
  const low = category.toLowerCase();
  const cls = `h-4 w-4 shrink-0 ${isAlert ? "text-amber-600" : "text-[#0F766E]"}`;
  if (low.includes("med") || low.includes("మందు") || low.includes("दवा")) return <Pill className={cls} />;
  if (low.includes("lab") || low.includes("ల్యాబ్") || low.includes("लैब")) return <Activity className={cls} />;
  if (low.includes("vault") || low.includes("పాలసీ") || low.includes("पॉलिसी")) return <FileKey2 className={cls} />;
  if (low.includes("smriti") || low.includes("స్మృతి") || low.includes("स्मृति")) return <Brain className={cls} />;
  if (low.includes("weather") || low.includes("వాతావరణం") || low.includes("मौसम")) return <CloudSun className={cls} />;
  if (low.includes("scheme") || low.includes("పథకా") || low.includes("योजना")) return <Landmark className={cls} />;
  return isAlert ? <AlertTriangle className={cls} /> : <Sun className={cls} />;
}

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

  const highlights: any[] = briefing?.highlights || [];
  const alertCount = highlights.filter((h) => h.severity === "AMBER" || h.severity === "RED").length;
  const istTime = getIstTimeGreeting();
  const titleText =
    lang === "te"
      ? briefing?.time_slot === "evening"
        ? "సాయంత్రపు నివేదిక"
        : briefing?.time_slot === "afternoon"
        ? "మధ్యాహ్న నివేదిక"
        : "కుటుంబ నివేదిక"
      : lang === "hi"
      ? briefing?.time_slot === "evening"
        ? "शाम की जानकारी"
        : briefing?.time_slot === "afternoon"
        ? "दोपहर की जानकारी"
        : "परिवार जानकारी"
      : briefing?.briefing_title || istTime.briefingTitle;

  // Concise 1-line TL;DR (does NOT repeat the 6 cards word-for-word!)
  const tldr =
    lang === "te"
      ? alertCount > 0
        ? `ఈరోజు ${alertCount} అంశంపై దృష్టి అవసరం — మిగతావన్నీ సురక్షితం.`
        : "ఈరోజు కుటుంబం అంతా సురక్షితంగా ఉంది."
      : lang === "hi"
      ? alertCount > 0
        ? `आज ${alertCount} विषय पर ध्यान आवश्यक है — बाकी सब सामान्य है।`
        : "आज परिवार में सब कुछ सामान्य और सुरक्षित है।"
      : alertCount > 0
      ? `${alertCount} item${alertCount === 1 ? "" : "s"} need attention today — everything else is on track.`
      : "All daily checks clear across meds, weather, policies, and schemes.";

  return (
    <section
      data-testid="morning-briefing-card"
      className="rounded-3xl border border-slate-200/90 bg-white p-5 sm:p-6 shadow-xs space-y-4"
    >
      {/* Compact Header + 1-Line TL;DR + Listen Button */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-slate-100 text-[#0F766E]">
            <Sun className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <h2 className="text-base font-bold text-slate-900">{titleText}</h2>
            <p data-testid="briefing-spoken-summary" className="truncate text-xs text-slate-600">
              {tldr}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-full border border-slate-200 bg-slate-50 p-0.5 text-xs">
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
                className={`rounded-full px-3 py-1 font-semibold transition ${
                  lang === code ? "bg-[#0F766E] text-white" : "text-slate-600 hover:text-slate-900"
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
            className="inline-flex items-center gap-1.5 rounded-full bg-[#0F766E] px-3.5 py-1.5 text-xs font-bold text-white shadow-xs transition hover:bg-[#0D625C] disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Volume2 className="h-3.5 w-3.5" />}
            {speaking ? "Playing..." : "Listen"}
          </button>

          <button
            type="button"
            onClick={() => loadBriefing(lang, false)}
            className="rounded-full border border-slate-200 bg-white p-1.5 text-slate-500 hover:text-slate-800"
            title="Refresh Briefing"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {/* Scannable Cards: Neutral White/Gray for FYI, Amber STRICTLY for Real Alerts */}
      {highlights.length > 0 && (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {highlights.map((h: any, idx: number) => {
            const isAlert = h.severity === "AMBER" || h.severity === "RED";
            return (
              <div
                key={idx}
                className={`rounded-2xl border p-3.5 text-xs transition ${
                  isAlert
                    ? "border-amber-200 bg-amber-50/50"
                    : "border-slate-200/80 bg-slate-50/60"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-bold text-slate-900">
                    {iconForCategory(String(h.category || ""), isAlert)}
                    <span className="truncate">{h.category}</span>
                  </div>
                  {isAlert && (
                    <span className="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                      Attention
                    </span>
                  )}
                </div>
                <p className="mt-1.5 leading-relaxed text-slate-600">{h.text}</p>
              </div>
            );
          })}
        </div>
      )}

      {/* Collapsed 1-Line Citation Strip by Default */}
      {briefing?.rag_grounding && (
        <GroundedAnswer
          data={briefing.rag_grounding}
          defaultExpanded={false}
          title="Cited Daily Care Guidance"
        />
      )}
    </section>
  );
}
