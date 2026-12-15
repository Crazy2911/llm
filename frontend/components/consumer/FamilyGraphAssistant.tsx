"use client";

import { useState } from "react";
import { Loader2, MessageCircleHeart, Send, ShieldCheck } from "lucide-react";
import { apiPost } from "@/lib/api";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";

interface Props {
  isDemo: boolean;
  familyName: string;
}

export function FamilyGraphAssistant({ isDemo, familyName }: Props) {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<
    Array<{
      q: string;
      a: string;
      rag?: GroundedRAGPayload;
    }>
  >([]);

  const quickPrompts = isDemo
    ? [
        "What medicines should Amma take today and are any unsafe?",
        "What foods are safe for both Amma and Aarav tonight?",
        "Which government senior health schemes is Amma eligible for?",
      ]
    : [
        "Summarize my family's saved allergens and health conditions.",
        "What precautions should we keep in mind for tonight's dinner?",
        "Who are our saved caregivers and backup contacts?",
      ];

  const ask = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q || busy) return;
    setBusy(true);
    setQuestion("");
    try {
      const res = await apiPost<any>("/api/graph/ask", { question: q });
      setHistory((prev) => [
        { q, a: res.answer, rag: res },
        ...prev.slice(0, 3),
      ]);
    } catch {
      setHistory((prev) => [
        {
          q,
          a: "I could not reach your family care assistant right now. Please try again in a moment.",
        },
        ...prev.slice(0, 3),
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      data-testid="family-graph-assistant"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
            <MessageCircleHeart className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#1F2937]">Ask {familyName} Care Assistant</h3>
            <p className="text-xs text-[#6B7280]">
              Grounded strictly in your family&apos;s medications, allergens, alerts, and care notes
            </p>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-[#2E7D5B]">
          <ShieldCheck className="h-3.5 w-3.5" />
          Private &amp; Non-Diagnostic
        </span>
      </div>

      {/* Warm Suggestion Chips */}
      <div className="mt-4 flex flex-wrap gap-2">
        {quickPrompts.map((p) => (
          <button
            key={p}
            type="button"
            disabled={busy}
            onClick={() => ask(p)}
            className="rounded-full border border-[#E7E0D6] bg-[#FAF8F5] px-3.5 py-1.5 text-left text-xs font-medium text-[#374151] transition hover:border-[#2E7D5B]/50 hover:bg-emerald-50/60"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Input Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask();
        }}
        className="mt-4 flex gap-2"
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about medicines, allergies, meals, schemes, or recent alerts..."
          data-testid="family-assistant-input"
          className="flex-1 rounded-2xl border border-[#DDD5C7] bg-[#FAF8F5] px-4 py-3 text-sm text-[#1F2937] outline-none focus:border-[#2E7D5B] focus:bg-white"
        />
        <button
          type="submit"
          disabled={busy || !question.trim()}
          data-testid="family-assistant-send"
          className="inline-flex items-center gap-1.5 rounded-2xl bg-[#2E7D5B] px-5 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-[#24664A] disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          Ask
        </button>
      </form>

      {busy && (
        <div className="mt-4">
          <GroundedAnswer
            data={null}
            loading={true}
            streamingLabel="Searching Hybrid Qdrant + BM25 + FlashRank..."
          />
        </div>
      )}

      {/* Grounded Cited Answers with Confidence Heatmap & Source Proof Drawer */}
      {history.length > 0 && (
        <div className="mt-4 space-y-3" data-testid="family-assistant-answers">
          {history.map((item, idx) => (
            <div key={idx} className="space-y-2 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4">
              <div className="text-xs font-bold text-[#2E7D5B]">Q: {item.q}</div>
              {item.rag?.answer_sentences?.length ? (
                <GroundedAnswer data={item.rag} title="Verified Cited Answer" />
              ) : (
                <p className="text-sm leading-relaxed text-[#1F2937]">{item.a}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
