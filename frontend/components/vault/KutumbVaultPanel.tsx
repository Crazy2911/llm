"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  FileKey2,
  Loader2,
  Send,
  ShieldAlert,
  Upload,
} from "lucide-react";
import { apiGet, apiPost, apiPostForm } from "@/lib/api";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";

interface VaultItem {
  id: string;
  category: string;
  title: string;
  provider: string;
  policy_number: string;
  expiry_date: string;
  nominee: string;
  coverage_inr: number;
  doc_name: string;
  summary: string;
  days_left?: number;
}

interface VaultRadar {
  items: VaultItem[];
  expiring_within_30_days: VaultItem[];
  missing_nominee_alerts: VaultItem[];
}

const VAULT_CATEGORIES = [
  "Health Insurance",
  "Term Life Insurance",
  "Vehicle RC / Motor Insurance",
  "Property Deed",
  "EPFO / Bank Nominee",
];

export function KutumbVaultPanel() {
  const [radar, setRadar] = useState<VaultRadar>({
    items: [],
    expiring_within_30_days: [],
    missing_nominee_alerts: [],
  });
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [category, setCategory] = useState(VAULT_CATEGORIES[0]);
  const [uploadMsg, setUploadMsg] = useState("");

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [answerRag, setAnswerRag] = useState<GroundedRAGPayload | null>(null);

  const fetchRadar = async () => {
    setLoading(true);
    try {
      const res = await apiGet<VaultRadar>("/api/vault/expiries");
      setRadar(res);
    } catch {
      // ignore gracefully
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRadar();
  }, []);

  const handleUpload = async (file: File) => {
    setUploading(true);
    setUploadMsg("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("category", category);
      const res = await apiPostForm<{ item: VaultItem; pii_scrubbed: number; chunks_indexed: number }>(
        "/api/vault/upload",
        fd
      );
      const nomWarn = !res.item.nominee ? " — ⚠️ NOMINEE MISSING: Please register a nominee!" : "";
      setUploadMsg(
        `Indexed "${res.item.title}" (${res.chunks_indexed} chunks, ${res.pii_scrubbed} PII fields scrubbed)${nomWarn}`
      );
      await fetchRadar();
    } catch {
      setUploadMsg("Could not index document right now.");
    } finally {
      setUploading(false);
    }
  };

  const askVault = async (qOverride?: string) => {
    const q = (qOverride ?? question).trim();
    if (!q || asking) return;
    setAsking(true);
    try {
      const res = await apiPost<GroundedRAGPayload>("/api/vault/query", { question: q });
      setAnswerRag(res);
    } catch {
      setAnswerRag(null);
    } finally {
      setAsking(false);
    }
  };

  return (
    <section
      data-testid="kutumbvault-panel"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-700">
            <FileKey2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-[#1F2937]">KutumbVault — Insurance, Legal &amp; Nominee RAG</h2>
            <p className="text-xs text-[#6B7280]">
              30-day renewal radar, missing-nominee alerts, and cited policy clause Q&amp;A
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-full border border-[#DFD8CC] bg-[#FAF8F5] px-3 py-1.5 text-xs font-semibold text-[#374151]"
          >
            {VAULT_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#2E7D5B] px-4 py-2 text-xs font-bold text-white hover:bg-[#24664A]">
            {uploading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
            Upload Policy / Document
            <input
              type="file"
              accept=".pdf,image/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleUpload(f);
                e.target.value = "";
              }}
            />
          </label>
        </div>
      </div>

      {uploadMsg && (
        <div
          className={`rounded-2xl border px-3.5 py-2 text-xs font-bold ${
            uploadMsg.includes("NOMINEE MISSING")
              ? "border-[#DC2626] bg-[#FEF2F2] text-[#991B1B]"
              : "border-emerald-200 bg-emerald-50 text-[#2E7D5B]"
          }`}
        >
          {uploadMsg}
        </div>
      )}

      {/* 30-Day Renewal & Missing Nominee Radar Badges */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div
          data-testid="vault-expiry-radar"
          className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4"
        >
          <div className="flex items-center gap-1.5 text-xs font-extrabold text-amber-900">
            <CalendarClock className="h-4 w-4 text-[#D97706]" />
            30-Day Renewal Radar ({radar.expiring_within_30_days.length})
          </div>
          {radar.expiring_within_30_days.length === 0 ? (
            <p className="mt-1.5 text-xs text-amber-800/80">
              No policies expiring within the next 30 days.
            </p>
          ) : (
            <div className="mt-2 space-y-1.5">
              {radar.expiring_within_30_days.map((it) => (
                <div
                  key={it.id}
                  className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-xs shadow-sm"
                >
                  <div>
                    <div className="font-bold text-[#1F2937]">{it.title}</div>
                    <div className="text-[10px] text-[#6B7280]">
                      {it.provider} · Expires {it.expiry_date}
                    </div>
                  </div>
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-black text-amber-900">
                    {typeof it.days_left === "number" ? `${it.days_left}d left` : "Renew Soon"}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div
          data-testid="vault-nominee-radar"
          className="rounded-2xl border border-rose-200 bg-rose-50/70 p-4"
        >
          <div className="flex items-center gap-1.5 text-xs font-extrabold text-rose-900">
            <ShieldAlert className="h-4 w-4 text-[#DC2626]" />
            Missing-Nominee Alerts ({radar.missing_nominee_alerts.length})
          </div>
          {radar.missing_nominee_alerts.length === 0 ? (
            <p className="mt-1.5 text-xs text-rose-800/80">
              All indexed documents have a registered nominee.
            </p>
          ) : (
            <div className="mt-2 space-y-1.5">
              {radar.missing_nominee_alerts.map((it) => (
                <div
                  key={it.id}
                  className="flex items-center justify-between rounded-xl bg-white px-3 py-2 text-xs shadow-sm"
                >
                  <div>
                    <div className="font-bold text-[#1F2937]">{it.title}</div>
                    <div className="text-[10px] text-[#6B7280]">{it.category}</div>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2.5 py-0.5 text-[10px] font-black text-rose-800">
                    <AlertTriangle className="h-3 w-3" /> Nominee Missing
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Stored Vault Items List */}
      {loading ? (
        <div className="text-xs text-[#6B7280]">Loading family vault...</div>
      ) : radar.items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-5 text-center text-xs text-[#6B7280]">
          No policies or deeds uploaded yet. Upload a Health Insurance PDF, Motor RC, or EPFO statement above.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {radar.items.map((it) => (
            <div
              key={it.id}
              className={`rounded-2xl border p-3.5 text-xs ${
                !it.nominee ? "border-[#FCA5A5] bg-[#FEF2F2]/60" : "border-[#ECE7DF] bg-[#FAF8F5]"
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-indigo-700 border border-indigo-100">
                  {it.category}
                </span>
                {!it.nominee ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#DC2626] px-2 py-0.5 text-[10px] font-extrabold text-white">
                    <AlertTriangle className="h-3 w-3" /> Add Nominee
                  </span>
                ) : (
                  it.expiry_date && (
                    <span className="text-[10px] font-semibold text-[#6B7280]">Exp: {it.expiry_date}</span>
                  )
                )}
              </div>
              <div className="mt-1.5 font-bold text-[#1F2937]">{it.title}</div>
              <div className="mt-0.5 text-[11px] text-[#4B5563]">
                {it.provider} {it.policy_number ? `· #${it.policy_number}` : ""}
              </div>
              <div className="mt-1 text-[11px] text-[#6B7280]">
                Nominee:{" "}
                <strong className={it.nominee ? "text-[#2E7D5B]" : "text-[#DC2626]"}>
                  {it.nominee || "Missing — Action Needed"}
                </strong>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Cited Policy Clause Q&A */}
      <div className="space-y-2.5 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-extrabold text-[#1F2937]">Ask Your Policy &amp; Coverage Clauses</span>
          <div className="flex flex-wrap gap-1.5">
            {[
              "What is the room rent limit and cataract waiting period?",
              "Which consumables are non-payable under IRDAI exclusions?",
            ].map((sample) => (
              <button
                key={sample}
                type="button"
                onClick={() => {
                  setQuestion(sample);
                  askVault(sample);
                }}
                className="rounded-full border border-[#DFD8CC] bg-white px-2.5 py-1 text-[10px] font-semibold text-[#374151] hover:border-[#2E7D5B]"
              >
                {sample}
              </button>
            ))}
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            askVault();
          }}
          className="flex gap-2"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g., Does our health policy cover ICU room rent and pre-existing hypertension?"
            data-testid="vault-query-input"
            className="flex-1 rounded-xl border border-[#DDD5C7] bg-white px-3.5 py-2 text-xs text-[#1F2937] outline-none focus:border-[#2E7D5B]"
          />
          <button
            type="submit"
            disabled={asking || !question.trim()}
            data-testid="vault-query-btn"
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D5B] px-4 py-2 text-xs font-bold text-white hover:bg-[#24664A] disabled:opacity-50"
          >
            {asking ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
            Ask Vault
          </button>
        </form>

        <GroundedAnswer
          data={answerRag}
          loading={asking}
          streamingLabel="Searching policy PDFs & IRDAI clauses..."
          title="Verified Policy Clause Answer"
        />
      </div>
    </section>
  );
}
