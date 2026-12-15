"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  FlaskConical,
  Layers,
  Loader2,
  Play,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { apiGet, apiPost, apiPostForm } from "@/lib/api";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";
import { MedicalGraphVisualizer } from "@/components/rag/MedicalGraphVisualizer";

export function RAGLabPanel() {
  const [stats, setStats] = useState<any>(null);
  const [uploadQuestion, setUploadQuestion] = useState(
    "What key medications, charges, or eligibility rules are stated in this uploaded document?"
  );
  const [ingestBusy, setIngestBusy] = useState(false);
  const [ingestResult, setIngestResult] = useState<any>(null);

  const [compareQuestion, setCompareQuestion] = useState(
    "Why is taking Lasix 40mg and Frusenex 40mg together risky, and what CGHS/IRDAI billing rules protect seniors?"
  );
  const [compareBusy, setCompareBusy] = useState(false);
  const [compareResult, setCompareResult] = useState<any>(null);
  const [showBaselineSideBySide, setShowBaselineSideBySide] = useState(true);

  const [evalBusy, setEvalBusy] = useState(false);
  const [evalResult, setEvalResult] = useState<any>(null);
  const [refusalResult, setRefusalResult] = useState<GroundedRAGPayload | null>(null);
  const [refusalBusy, setRefusalBusy] = useState(false);

  const refreshStats = () => {
    apiGet<any>("/api/rag/stats")
      .then((s) => setStats(s))
      .catch(() => {});
  };

  useEffect(() => {
    refreshStats();
  }, []);

  const handleUnseenPdfUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIngestBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("question", uploadQuestion);
      const res = await apiPostForm<any>("/api/rag/ingest", fd);
      setIngestResult(res);
      refreshStats();
    } finally {
      setIngestBusy(false);
      e.target.value = "";
    }
  };

  const runCompare = async () => {
    if (!compareQuestion.trim()) return;
    setCompareBusy(true);
    try {
      const res = await apiPost<any>("/api/rag/compare", { question: compareQuestion.trim() });
      setCompareResult(res);
    } finally {
      setCompareBusy(false);
    }
  };

  const runRefusalTest = async () => {
    setRefusalBusy(true);
    try {
      const res = await apiPost<GroundedRAGPayload>("/api/rag/query", {
        question: "What is the exact quantum gravity telemetry formula for landing rockets on Europa in 2099?",
      });
      setRefusalResult(res);
    } finally {
      setRefusalBusy(false);
    }
  };

  const runFullRagasEval = async () => {
    setEvalBusy(true);
    try {
      const res = await apiPost<any>("/api/rag/evaluate", {});
      setEvalResult(res);
    } finally {
      setEvalBusy(false);
    }
  };

  const pipelineStages: Array<{ stage: string; tool: string; detail: string; ms: number }> =
    ingestResult?.grounded_answer?.pipeline_trace?.stages || ingestResult?.ingestion?.stages || [];

  return (
    <div className="space-y-6" data-testid="rag-lab-panel">
      {/* Live Qdrant + BM25 + FlashRank Index Banner */}
      <section className="warm-card flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-[#D1E7DD] bg-gradient-to-r from-[#F0F9F4] via-white to-[#FAF8F5] p-6">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#2E7D5B] text-white shadow-sm">
            <FlaskConical className="h-6 w-6" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-[#1F2937]">RAG Lab &amp; Live Evaluation Inspector</h2>
            <p className="text-xs text-[#4B5563]">
              Zero-PII MaskVault 2.0 → Qdrant Dense (gemini-embedding-001) + BM25 Sparse → RRF → FlashRank Reranker → Cited Grounded Answer
            </p>
          </div>
        </div>
        {stats && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-white px-3 py-1 font-bold text-[#2E7D5B] border border-[#D1E7DD]">
              {stats.qdrant_backend}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-[#374151] border border-[#E7E0D6]">
              {stats.total_chunks} Indexed Chunks ({stats.public_corpus_chunks} Curated · {stats.family_chunks} Family)
            </span>
          </div>
        )}
      </section>

      {/* 1. Live Unseen-PDF Dropzone & Pipeline X-Ray */}
      <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-[#1F2937]">
              Live Unseen-PDF Dropzone &amp; Pipeline X-Ray
            </h3>
            <p className="text-xs text-[#6B7280]">
              Upload any unseen PDF, image, or text file to watch Parse → PII Scrub → Chunk → Embed → Qdrant → Hybrid+RRF → Rerank → Cited Answer execute live.
            </p>
          </div>
          <label
            data-testid="rag-lab-upload-btn"
            className="inline-flex cursor-pointer items-center gap-2 rounded-2xl bg-[#2E7D5B] px-4 py-2.5 text-xs font-bold text-white shadow-sm hover:bg-[#24664A]"
          >
            {ingestBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            {ingestBusy ? "Ingesting & Querying..." : "Upload Any Unseen PDF / Image"}
            <input
              type="file"
              accept=".pdf,.txt,image/*"
              onChange={handleUnseenPdfUpload}
              disabled={ingestBusy}
              className="hidden"
            />
          </label>
        </div>

        <input
          value={uploadQuestion}
          onChange={(e) => setUploadQuestion(e.target.value)}
          placeholder="Ask a question to run immediately after ingesting the PDF..."
          className="w-full rounded-2xl border border-[#DDD5C7] bg-[#FAF8F5] px-4 py-2.5 text-xs text-[#1F2937] outline-none focus:border-[#2E7D5B] focus:bg-white"
        />

        {/* Animated Step-by-Step Pipeline X-Ray */}
        {pipelineStages.length > 0 && (
          <div className="space-y-3" data-testid="rag-pipeline-xray">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {pipelineStages.map((st, idx) => (
                <div
                  key={`${st.stage}-${idx}`}
                  className="rounded-2xl border border-[#D1E7DD] bg-[#F0F9F4]/80 p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-[#166534]">
                      {idx + 1}. {st.stage}
                    </span>
                    <span className="rounded-full bg-white px-2 py-0.5 font-mono text-[10px] font-bold text-[#2E7D5B]">
                      {st.ms}ms
                    </span>
                  </div>
                  <div className="mt-1 text-[10px] font-semibold text-[#4B5563]">{st.tool}</div>
                  <p className="mt-0.5 text-[11px] text-[#1F2937]">{st.detail}</p>
                </div>
              ))}
            </div>

            {ingestResult?.grounded_answer && (
              <GroundedAnswer
                data={ingestResult.grounded_answer}
                defaultExpanded={true}
                title={`Cited Answer over ${ingestResult.ingestion?.doc_name}`}
              />
            )}
          </div>
        )}
      </section>

      {/* 2. Baseline LLM vs. Grounded RAG Side-by-Side + Hallucination Refusal + RAGAS Scorecards */}
      <section className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Scale className="h-5 w-5 text-[#2E7D5B]" />
            <div>
              <h3 className="text-base font-bold text-[#1F2937]">
                Baseline LLM vs. Grounded Hybrid RAG &amp; RAGAS Evaluation
              </h3>
              <p className="text-xs text-[#6B7280]">
                Compare zero-context LLM output side-by-side against Qdrant + BM25 + FlashRank with live RAGAS judge scores.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowBaselineSideBySide(!showBaselineSideBySide)}
              className="rounded-full border border-[#DDD5C7] bg-[#FAF8F5] px-3 py-1.5 text-xs font-semibold text-[#374151]"
            >
              {showBaselineSideBySide ? "Side-by-Side: ON" : "Grounded Only"}
            </button>
            <button
              type="button"
              onClick={runRefusalTest}
              disabled={refusalBusy}
              data-testid="hallucination-refusal-test-btn"
              className="inline-flex items-center gap-1.5 rounded-full border border-rose-200 bg-rose-50 px-3.5 py-1.5 text-xs font-bold text-[#DC2626] hover:bg-rose-100 disabled:opacity-50"
            >
              {refusalBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldAlert className="h-3.5 w-3.5" />}
              Hallucination Refusal Test
            </button>
            <button
              type="button"
              onClick={runFullRagasEval}
              disabled={evalBusy}
              data-testid="run-ragas-eval-btn"
              className="inline-flex items-center gap-1.5 rounded-full bg-[#1F2937] px-4 py-1.5 text-xs font-bold text-white hover:bg-black disabled:opacity-50"
            >
              {evalBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              Run 5-Domain RAGAS Eval
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <input
            value={compareQuestion}
            onChange={(e) => setCompareQuestion(e.target.value)}
            className="flex-1 min-w-[260px] rounded-2xl border border-[#DDD5C7] bg-[#FAF8F5] px-4 py-2.5 text-xs text-[#1F2937] outline-none focus:border-[#2E7D5B] focus:bg-white"
          />
          <button
            type="button"
            onClick={runCompare}
            disabled={compareBusy}
            data-testid="compare-rag-btn"
            className="inline-flex items-center gap-1.5 rounded-2xl bg-[#2E7D5B] px-5 py-2.5 text-xs font-bold text-white hover:bg-[#24664A] disabled:opacity-50"
          >
            {compareBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Layers className="h-4 w-4" />}
            Compare Baseline vs. RAG
          </button>
        </div>

        {refusalResult && (
          <GroundedAnswer
            data={refusalResult}
            defaultExpanded={true}
            title="One-Click Hallucination Refusal Gate Verification (Out-of-Context Query)"
          />
        )}

        {compareResult && (
          <div className="space-y-4">
            {/* Live RAGAS Scorecard */}
            {compareResult.ragas_scores && (
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {[
                  ["Faithfulness", compareResult.ragas_scores.faithfulness],
                  ["Answer Relevancy", compareResult.ragas_scores.answer_relevancy],
                  ["Context Precision", compareResult.ragas_scores.context_precision],
                  ["Context Recall", compareResult.ragas_scores.context_recall],
                ].map(([lbl, val]) => (
                  <div
                    key={String(lbl)}
                    className="rounded-2xl border border-[#D1E7DD] bg-[#F0F9F4] p-3 text-center"
                  >
                    <div className="text-[11px] font-semibold text-[#4B5563]">{lbl}</div>
                    <div className="mt-1 text-xl font-black text-[#166534]">
                      {(Number(val) * 100).toFixed(1)}%
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className={`grid grid-cols-1 gap-4 ${showBaselineSideBySide ? "lg:grid-cols-2" : ""}`}>
              {showBaselineSideBySide && (
                <div className="rounded-2xl border border-[#FECACA] bg-[#FEF2F2]/60 p-4 text-xs">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-bold text-[#991B1B]">{compareResult.baseline?.model}</span>
                    <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-[#991B1B]">
                      0 Citations · Ungrounded
                    </span>
                  </div>
                  <p className="leading-relaxed text-[#4B5563]">{compareResult.baseline?.answer}</p>
                </div>
              )}

              <GroundedAnswer
                data={compareResult.grounded_rag}
                defaultExpanded={true}
                title="Grounded Hybrid RAG (Qdrant + BM25 + FlashRank)"
              />
            </div>
          </div>
        )}

        {/* 5-Domain RAGAS Suite Results */}
        {evalResult && (
          <div className="space-y-3 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4" data-testid="ragas-suite-results">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-bold text-[#1F2937]">
                <ShieldCheck className="h-4 w-4 text-[#2E7D5B]" />
                5-Domain RAGAS Benchmark Complete · Pass Rate:{" "}
                <span className="text-[#2E7D5B]">{(evalResult.aggregate.pass_rate * 100).toFixed(0)}%</span>
              </div>
              <div className="flex flex-wrap gap-3 font-mono text-[11px] text-[#374151]">
                <span>Faithfulness {(evalResult.aggregate.faithfulness * 100).toFixed(1)}%</span>
                <span>Relevancy {(evalResult.aggregate.answer_relevancy * 100).toFixed(1)}%</span>
                <span>Precision {(evalResult.aggregate.context_precision * 100).toFixed(1)}%</span>
                <span>Recall {(evalResult.aggregate.context_recall * 100).toFixed(1)}%</span>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-5">
              {(evalResult.cases || []).map((c: any) => (
                <div key={c.id} className="rounded-xl border border-[#E7E0D6] bg-white p-2.5 text-[11px]">
                  <div className="flex items-center justify-between gap-1 font-bold text-[#1F2937]">
                    <span className="truncate">{c.domain}</span>
                    <CheckCircle2 className={`h-3.5 w-3.5 shrink-0 ${c.passed ? "text-[#2E7D5B]" : "text-rose-500"}`} />
                  </div>
                  <div className="mt-1 text-[10px] text-[#6B7280]">
                    {c.refused ? "Refused Safely" : `${c.source_count} sources`} · {c.latency_ms}ms
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 3. Interactive Medical Knowledge Graph Visualizer */}
      <MedicalGraphVisualizer />
    </div>
  );
}
