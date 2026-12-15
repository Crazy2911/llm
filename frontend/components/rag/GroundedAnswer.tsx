"use client";

import { useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileText,
  Layers,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";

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
  defaultExpanded?: boolean;
}

export function GroundedAnswer({
  data,
  dark = false,
  title,
  showTrace = true,
  loading = false,
  streamingLabel,
  defaultExpanded = false,
}: Props) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [selectedSource, setSelectedSource] = useState<SourceCitation | null>(null);

  if (loading) {
    return (
      <div
        data-testid="grounded-answer-skeleton"
        className={`animate-pulse space-y-2 rounded-2xl border p-3.5 ${
          dark ? "border-slate-700 bg-slate-900/70" : "border-slate-200 bg-slate-50"
        }`}
      >
        <div className="flex items-center gap-2 text-xs font-semibold text-[#0F766E]">
          <Sparkles className="h-3.5 w-3.5 animate-spin" />
          <span>{streamingLabel || "Verifying sources via Hybrid RAG..."}</span>
        </div>
        <div className={`h-3 w-11/12 rounded ${dark ? "bg-slate-800" : "bg-slate-200"}`} />
        <div className={`h-3 w-8/12 rounded ${dark ? "bg-slate-800" : "bg-slate-200"}`} />
      </div>
    );
  }

  if (!data || (!data.answer_sentences?.length && !data.answer_text)) return null;

  const sentences = data.answer_sentences || [];
  const sources = data.sources || [];
  const trace = data.pipeline_trace;
  const isRefused = Boolean(trace?.refused);
  const sourceById = new Map<number, SourceCitation>(sources.map((s) => [s.id, s]));

  // Compact summary string for collapsed 1-line bar
  const uniqueDocNames = Array.from(new Set(sources.map((s) => s.doc_name))).slice(0, 2);
  const docPreview = uniqueDocNames.join(", ") + (sources.length > uniqueDocNames.length ? "…" : "");

  const heatmapStyle = (g: AnswerSentence["grounding"]) => {
    if (dark) {
      if (g === "high") return "border-l-teal-400 bg-slate-800/70 text-slate-100";
      if (g === "synthesized") return "border-l-amber-400 bg-amber-950/30 text-slate-100";
      return "border-l-rose-400 bg-rose-950/35 text-rose-100";
    }
    if (g === "high") return "border-l-[#0F766E] bg-slate-50 text-slate-800";
    if (g === "synthesized") return "border-l-amber-500 bg-amber-50/50 text-slate-800";
    return "border-l-rose-500 bg-rose-50/70 text-rose-900";
  };

  // Refusals always stay visible so the safety message is immediately readable
  const isOpen = expanded || isRefused;

  return (
    <>
      <div
        data-testid="grounded-answer-block"
        className={`rounded-2xl border text-xs transition ${
          dark
            ? "border-slate-700/80 bg-slate-900/80 text-slate-200"
            : isRefused
            ? "border-rose-200 bg-rose-50/40 text-slate-800"
            : "border-slate-200 bg-white text-slate-800"
        }`}
      >
        {/* Clean 1-Line Collapsible Summary Header (Default Collapsed on Consumer Views) */}
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          data-testid="grounded-answer-toggle"
          className="flex w-full items-center justify-between gap-2 px-3.5 py-2.5 text-left"
        >
          <div className="flex min-w-0 items-center gap-2">
            {isRefused ? (
              <ShieldAlert className="h-4 w-4 shrink-0 text-[#DC2626]" />
            ) : (
              <ShieldCheck className="h-4 w-4 shrink-0 text-[#0F766E]" />
            )}
            <span className="truncate font-semibold">
              {isRefused
                ? title || "Not found in indexed documents"
                : sources.length > 0
                ? `Grounded in ${sources.length} source${sources.length === 1 ? "" : "s"}${
                    docPreview ? ` — ${docPreview}` : ""
                  }`
                : title || "Verified Answer"}
            </span>
          </div>
          <div className="flex shrink-0 items-center gap-2 text-[11px] font-semibold text-slate-500">
            {!isOpen && trace?.latency_ms ? (
              <span className="hidden font-mono text-[10px] text-slate-400 sm:inline">
                {trace.latency_ms}ms
              </span>
            ) : null}
            <span className="inline-flex items-center gap-0.5 text-[#0F766E]">
              {isOpen ? "Hide" : "View proof"}
              {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            </span>
          </div>
        </button>

        {/* Expanded Evidence Body */}
        {isOpen && (
          <div className={`border-t px-3.5 pb-3.5 pt-3 ${dark ? "border-slate-800" : "border-slate-100"}`}>
            {title && !isRefused && (
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-bold text-slate-500">{title}</span>
                <div className="flex flex-wrap items-center gap-2.5 text-[10px] text-slate-500">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-[#0F766E]" />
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
            )}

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
                            className={`inline-flex items-center gap-0.5 rounded-full border px-2 py-0.5 text-[10px] font-bold transition ${
                              dark
                                ? "border-cyan-500/40 bg-cyan-500/20 text-cyan-200 hover:bg-cyan-500/35"
                                : "border-teal-200 bg-teal-50 text-[#0F766E] hover:bg-teal-100"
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
                        : "border-slate-200 bg-slate-50 text-slate-700 hover:border-[#0F766E]"
                    }`}
                  >
                    <FileText className="h-3 w-3 text-[#0F766E]" />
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
                  dark ? "border-slate-800 text-slate-400" : "border-slate-100 text-slate-500"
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
                {trace.refused && <span className="font-bold text-[#DC2626]">REFUSED (Low Grounding)</span>}
              </div>
            )}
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
            className="flex h-full w-full max-w-md flex-col overflow-y-auto bg-white p-6 text-slate-900 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-slate-200 pb-4">
              <div>
                <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-bold text-[#0F766E]">
                  <CheckCircle2 className="h-3 w-3" />
                  Verified Source #{selectedSource.id}
                </span>
                <h3 className="mt-2 text-base font-bold text-slate-900">{selectedSource.doc_name}</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Page {selectedSource.page} · {selectedSource.section}
                  {selectedSource.effective_date ? ` · Effective ${selectedSource.effective_date}` : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedSource(null)}
                className="rounded-xl p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-4 grid grid-cols-3 gap-2">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-center">
                <div className="text-[10px] font-semibold text-slate-500">Qdrant Dense</div>
                <div className="mt-1 font-mono text-sm font-extrabold text-[#0F766E]">
                  {selectedSource.dense_score.toFixed(3)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-center">
                <div className="text-[10px] font-semibold text-slate-500">BM25 Sparse</div>
                <div className="mt-1 font-mono text-sm font-extrabold text-amber-600">
                  {selectedSource.bm25_score.toFixed(2)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-center">
                <div className="text-[10px] font-semibold text-slate-500">FlashRank</div>
                <div className="mt-1 font-mono text-sm font-extrabold text-slate-800">
                  {(selectedSource.rerank_score * 100).toFixed(1)}%
                </div>
              </div>
            </div>

            <div className="mt-5">
              <div className="flex items-center justify-between text-xs font-bold uppercase tracking-wider text-slate-500">
                <span>Document Page Preview (Highlighted Proof)</span>
                <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-[#0F766E]">
                  Page {selectedSource.page}
                </span>
              </div>
              <div className="mt-2 overflow-hidden rounded-2xl border border-slate-200 bg-slate-50">
                <div className="flex items-center justify-between border-b border-slate-200 bg-white px-3.5 py-2 text-[11px] font-semibold text-slate-700">
                  <span className="truncate">{selectedSource.doc_name}</span>
                  <span className="shrink-0 text-[10px] text-slate-500">{selectedSource.section}</span>
                </div>
                <div className="p-4 text-xs leading-relaxed text-slate-800">
                  <p className="mb-2 select-none text-[10px] text-slate-400">
                    [... preceding verified section context — p.{selectedSource.page} ...]
                  </p>
                  <mark className="block whitespace-pre-wrap rounded-xl border border-amber-300/80 bg-amber-100/80 px-3 py-2.5 text-slate-900">
                    {selectedSource.snippet}
                  </mark>
                  <p className="mt-2 select-none text-[10px] text-slate-400">
                    [... end of retrieved chunk · corpus={selectedSource.corpus_type || "verified"} ...]
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-auto pt-6 text-[11px] text-slate-500">
              Scrubbed via MaskVault 2.0 (Presidio) prior to Qdrant indexing. Zero raw PII stored in vector memory.
            </div>
          </aside>
        </div>
      )}
    </>
  );
}
