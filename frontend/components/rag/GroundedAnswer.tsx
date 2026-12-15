"use client";

import { useState } from "react";
import { BookOpen, CheckCircle2, FileText, Layers, ShieldAlert, Sparkles, X } from "lucide-react";

export interface AnswerSentence {
  text: string;
  citation_ids: number[];
  grounding: "high" | "synthesized" | "refused";
}

export interface SourceCitation {
  id: number;
  doc_name: string;
  page: number;
  section: string;
  snippet: string;
  dense_score: number;
  bm25_score: number;
  rerank_score: number;
  corpus_type?: string;
  effective_date?: string;
}

export interface PipelineTrace {
  pii_scrubbed: number;
  chunks_searched: number;
  rewritten_queries: string[];
  latency_ms: number;
  refused: boolean;
  stages?: Array<{ stage: string; tool: string; detail: string; ms: number }>;
}

export interface GroundedRAGPayload {
  answer_sentences?: AnswerSentence[];
  sources?: SourceCitation[];
  pipeline_trace?: PipelineTrace;
  answer_text?: string;
  model_used?: string;
}

interface Props {
  data?: GroundedRAGPayload | null;
  dark?: boolean;
  title?: string;
  showTrace?: boolean;
  loading?: boolean;
  streamingLabel?: string;
}

export function GroundedAnswer({
  data,
  dark = false,
  title,
  showTrace = true,
  loading = false,
  streamingLabel,
}: Props) {
  const [selectedSource, setSelectedSource] = useState<SourceCitation | null>(null);

  if (loading) {
    return (
      <div
        data-testid="grounded-answer-skeleton"
        className={`animate-pulse space-y-2.5 rounded-2xl border p-4 ${
          dark ? "border-slate-700 bg-slate-900/70" : "border-[#E7E0D6] bg-white"
        }`}
      >
        <div className="flex items-center gap-2 text-xs font-semibold text-[#2E7D5B]">
          <Sparkles className="h-3.5 w-3.5 animate-spin" />
          <span>{streamingLabel || "Running Qdrant + BM25 + FlashRank hybrid retrieval..."}</span>
        </div>
        <div className={`h-3 w-11/12 rounded ${dark ? "bg-slate-800" : "bg-[#EFEAE2]"}`} />
        <div className={`h-3 w-9/12 rounded ${dark ? "bg-slate-800" : "bg-[#EFEAE2]"}`} />
        <div className="flex gap-2 pt-1">
          <div className={`h-5 w-20 rounded-full ${dark ? "bg-slate-800" : "bg-emerald-100/70"}`} />
          <div className={`h-5 w-24 rounded-full ${dark ? "bg-slate-800" : "bg-emerald-100/70"}`} />
        </div>
      </div>
    );
  }

  if (!data || (!data.answer_sentences?.length && !data.answer_text)) return null;

  const sentences = data.answer_sentences || [];
  const sources = data.sources || [];
  const trace = data.pipeline_trace;
  const sourceById = new Map<number, SourceCitation>(sources.map((s) => [s.id, s]));

  const heatmapStyle = (g: AnswerSentence["grounding"]) => {
    if (dark) {
      if (g === "high") return "border-l-emerald-400 bg-emerald-950/35 text-slate-100";
      if (g === "synthesized") return "border-l-amber-400 bg-amber-950/35 text-slate-100";
      return "border-l-rose-400 bg-rose-950/40 text-rose-100";
    }
    if (g === "high") return "border-l-emerald-500 bg-emerald-50/70 text-[#1F2937]";
    if (g === "synthesized") return "border-l-amber-500 bg-amber-50/75 text-[#1F2937]";
    return "border-l-rose-500 bg-rose-50/80 text-[#991B1B]";
  };

  return (
    <>
      <div
        data-testid="grounded-answer-block"
        className={`rounded-2xl border p-3.5 text-xs ${
          dark
            ? "border-slate-700/80 bg-slate-900/80 text-slate-200"
            : "border-[#E7E0D6] bg-white text-[#1F2937]"
        }`}
      >
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-bold">
            {trace?.refused ? (
              <ShieldAlert className="h-3.5 w-3.5 text-rose-500" />
            ) : (
              <Sparkles className="h-3.5 w-3.5 text-[#2E7D5B]" />
            )}
            <span>{title || (trace?.refused ? "Hallucination Refusal Gate" : "Grounded Cited Answer")}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[10px]">
            <span className="inline-flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              High Overlap
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-amber-500" />
              Synthesized
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-rose-500" />
              Refused
            </span>
          </div>
        </div>

        {/* Sentence-level Confidence Heatmap + Clickable Inline [Source N] Pills */}
        <div className="space-y-1.5">
          {sentences.map((s, idx) => (
            <div
              key={idx}
              className={`rounded-r-xl border-l-4 px-3 py-2 leading-relaxed ${heatmapStyle(s.grounding)}`}
            >
              <span>{s.text}</span>
              {s.citation_ids && s.citation_ids.length > 0 && (
                <span className="ml-1.5 inline-flex flex-wrap gap-1 align-middle">
                  {s.citation_ids.map((cid) => {
                    const src = sourceById.get(cid);
                    return (
                      <button
                        key={cid}
                        type="button"
                        data-testid={`source-pill-${cid}`}
                        onClick={() => src && setSelectedSource(src)}
                        className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[10px] font-bold transition ${
                          dark
                            ? "bg-cyan-500/20 text-cyan-200 hover:bg-cyan-500/35 border border-cyan-500/40"
                            : "bg-emerald-100 text-[#166534] hover:bg-emerald-200 border border-emerald-300/70"
                        }`}
                        title={src ? `${src.doc_name} (p.${src.page})` : `Source ${cid}`}
                      >
                        <BookOpen className="h-2.5 w-2.5" />
                        Source {cid}
                      </button>
                    );
                  })}
                </span>
              )}
            </div>
          ))}
        </div>

        {/* Compact Source Strip */}
        {sources.length > 0 && (
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            {sources.map((src) => (
              <button
                key={src.id}
                type="button"
                onClick={() => setSelectedSource(src)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[10px] font-semibold transition ${
                  dark
                    ? "border-slate-700 bg-slate-950/70 text-slate-300 hover:border-cyan-500/60"
                    : "border-[#E7E0D6] bg-[#FAF8F5] text-[#4B5563] hover:border-[#2E7D5B]"
                }`}
              >
                <FileText className="h-3 w-3 text-[#2E7D5B]" />
                <span>
                  [{src.id}] {src.doc_name.slice(0, 34)}
                  {src.doc_name.length > 34 ? "…" : ""} · p.{src.page}
                </span>
                <span className="font-mono text-[9px] opacity-75">
                  ({(src.rerank_score * 100).toFixed(0)}%)
                </span>
              </button>
            ))}
          </div>
        )}

        {/* Compact Pipeline Trace Footer */}
        {showTrace && trace && (
          <div
            className={`mt-2.5 flex flex-wrap items-center gap-3 border-t pt-2 text-[10px] ${
              dark ? "border-slate-800 text-slate-400" : "border-[#ECE7DF] text-[#6B7280]"
            }`}
          >
            <span className="inline-flex items-center gap-1">
              <Layers className="h-3 w-3" />
              Chunks: <strong>{trace.chunks_searched}</strong>
            </span>
            <span>
              PII Scrubbed: <strong>{trace.pii_scrubbed}</strong>
            </span>
            <span>
              Latency: <strong>{trace.latency_ms}ms</strong>
            </span>
            {trace.rewritten_queries?.length > 0 && (
              <span className="text-amber-600">
                Rewritten: <strong>{trace.rewritten_queries.length}x</strong>
              </span>
            )}
            {trace.refused && <span className="font-bold text-rose-500">REFUSED (Low Grounding)</span>}
          </div>
        )}
      </div>

      {/* Slide-Over Source Proof Drawer */}
      {selectedSource && (
        <div
          data-testid="source-proof-drawer"
          className="fixed inset-0 z-[70] flex justify-end bg-black/50 backdrop-blur-xs"
          onClick={() => setSelectedSource(null)}
        >
          <aside
            className="flex h-full w-full max-w-md flex-col bg-white p-6 text-[#1F2937] shadow-2xl overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[#ECE7DF] pb-4">
              <div>
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  <CheckCircle2 className="h-3 w-3" />
                  Verified Source #{selectedSource.id}
                </span>
                <h3 className="mt-2 text-base font-bold text-[#1F2937]">{selectedSource.doc_name}</h3>
                <p className="mt-0.5 text-xs text-[#6B7280]">
                  Page {selectedSource.page} · {selectedSource.section}
                  {selectedSource.effective_date ? ` · Effective ${selectedSource.effective_date}` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedSource(null)}
                className="rounded-xl p-1.5 text-[#6B7280] hover:bg-[#FAF8F5]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Hybrid Retrieval & Rerank Score Breakdown */}
            <div className="mt-4 grid grid-cols-3 gap-2">
              <div className="rounded-xl border border-[#ECE7DF] bg-[#FAF8F5] p-3 text-center">
                <div className="text-[10px] font-semibold text-[#6B7280]">Qdrant Dense</div>
                <div className="mt-1 font-mono text-sm font-extrabold text-[#2E7D5B]">
                  {selectedSource.dense_score.toFixed(3)}
                </div>
              </div>
              <div className="rounded-xl border border-[#ECE7DF] bg-[#FAF8F5] p-3 text-center">
                <div className="text-[10px] font-semibold text-[#6B7280]">BM25 Sparse</div>
                <div className="mt-1 font-mono text-sm font-extrabold text-[#D97706]">
                  {selectedSource.bm25_score.toFixed(2)}
                </div>
              </div>
              <div className="rounded-xl border border-[#ECE7DF] bg-[#FAF8F5] p-3 text-center">
                <div className="text-[10px] font-semibold text-[#6B7280]">FlashRank</div>
                <div className="mt-1 font-mono text-sm font-extrabold text-indigo-700">
                  {(selectedSource.rerank_score * 100).toFixed(1)}%
                </div>
              </div>
            </div>

            {/* Kotaemon-Style Inline Highlighted Document / PDF Page Preview */}
            <div className="mt-5">
              <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-[#6B7280]">
                <span>Document Page Preview (Highlighted Proof)</span>
                <span className="rounded bg-[#FAF8F5] px-2 py-0.5 font-mono text-[10px] text-[#2E7D5B]">
                  Page {selectedSource.page}
                </span>
              </div>
              <div className="mt-2 overflow-hidden rounded-2xl border border-[#DDD5C7] bg-[#FAF8F5] shadow-inner">
                <div className="flex items-center justify-between border-b border-[#E7E0D6] bg-white px-3.5 py-2 text-[11px] font-semibold text-[#374151]">
                  <span className="truncate">{selectedSource.doc_name}</span>
                  <span className="shrink-0 text-[10px] text-[#6B7280]">{selectedSource.section}</span>
                </div>
                <div className="p-4 text-xs leading-relaxed text-[#1F2937]">
                  <p className="mb-2 text-[10px] text-[#9CA3AF] select-none">
                    [... preceding verified section context — p.{selectedSource.page} ...]
                  </p>
                  <mark className="block rounded-xl border border-amber-300/80 bg-amber-100/80 px-3 py-2.5 text-[#1F2937] whitespace-pre-wrap">
                    {selectedSource.snippet}
                  </mark>
                  <p className="mt-2 text-[10px] text-[#9CA3AF] select-none">
                    [... end of retrieved chunk · corpus={selectedSource.corpus_type || "verified"} ...]
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-auto pt-6 text-[11px] text-[#6B7280]">
              Scrubbed via MaskVault 2.0 (Presidio) prior to Qdrant indexing. Zero raw PII stored in vector memory.
            </div>
          </aside>
        </div>
      )}
    </>
  );
}
