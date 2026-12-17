"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Download, ExternalLink, FileSearch, Globe, Landmark, Search, Upload } from "lucide-react";
import { apiGet, apiPost, apiPostForm } from "@/lib/api";
import { INDIAN_STATES } from "@/lib/auth";
import { useKutumbStore } from "@/lib/store";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

export function SarkariPanel() {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const [schemes, setSchemes] = useState<any[]>([]);
  const [ineligibleNotes, setIneligibleNotes] = useState<string[]>([]);
  const [showAllStates, setShowAllStates] = useState<boolean>(false);
  const [schemeRag, setSchemeRag] = useState<any>(null);
  const [billAudit, setBillAudit] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [liveRefreshNote, setLiveRefreshNote] = useState("");
  const [testAge, setTestAge] = useState<string>("68");
  const [testState, setTestState] = useState<string>("Andhra Pradesh");
  const [testRole, setTestRole] = useState<string>("elder");

  useEffect(() => {
    apiGet<{ schemes: any[]; ineligible_notes?: string[]; rag_grounding?: any }>("/api/sarkari/schemes")
      .then((res) => {
        setSchemes(res.schemes || []);
        setIneligibleNotes(res.ineligible_notes || []);
        if (res.rag_grounding) setSchemeRag(res.rag_grounding);
      })
      .catch(() => {});
    apiGet<{ bill_audit: any }>("/api/sarkari/bill-latest")
      .then((res) => {
        if (res.bill_audit) setBillAudit(res.bill_audit);
      })
      .catch(() => {});
  }, []);

  const runEligibilityFetch = async (ageVal: string, stateVal: string, roleVal: string, browseAll: boolean = false) => {
    setBusy(true);
    try {
      const qs = new URLSearchParams();
      if (browseAll) {
        qs.set("show_all", "true");
      } else {
        if (ageVal.trim()) qs.set("age", ageVal.trim());
        if (stateVal) qs.set("state", stateVal);
        if (roleVal) qs.set("role", roleVal);
      }
      const res = await apiGet<{ schemes: any[]; ineligible_notes?: string[] }>(`/api/sarkari/schemes?${qs.toString()}`);
      setSchemes(res.schemes || []);
      setIneligibleNotes(res.ineligible_notes || []);
      setShowAllStates(browseAll);
      setLiveRefreshNote(
        browseAll
          ? `Showing all ${(res.schemes || []).length} Central & State schemes across India.`
          : `Matched ${(res.schemes || []).length} eligible scheme(s) for Age ${ageVal} · ${roleVal} · ${stateVal}.`
      );
    } finally {
      setBusy(false);
    }
  };

  const checkAnyAgeEligibility = async () => {
    await runEligibilityFetch(testAge, testState, testRole, false);
  };

  const auditSampleBill = async () => {
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("use_sample", "true");
      const res = await apiPostForm<any>("/api/sarkari/bill-audit", fd);
      setBillAudit(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const uploadBill = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("bill", file);
      fd.append("use_sample", "false");
      const res = await apiPostForm<any>("/api/sarkari/bill-audit", fd);
      setBillAudit(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const refreshLivePortal = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/schemes/refresh-live", {});
      setLiveRefreshNote(
        `Indexed ${res.chars_indexed} chars from ${res.title} into Vector GraphRAG (top_score=${res.top_rerank_score}).`
      );
      const updated = await apiGet<{ schemes: any[] }>("/api/sarkari/schemes");
      setSchemes(updated.schemes || []);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* SarkariHaq Matched Schemes */}
      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-teal-300">
            <Landmark className="h-4 w-4" />
            SarkariHaq — Auto-Matched Government Schemes (Vector GraphRAG)
          </div>
          <button
            onClick={refreshLivePortal}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-lg border border-teal-500/40 bg-teal-500/15 px-3 py-1 text-xs font-semibold text-teal-200 hover:bg-teal-500/25 disabled:opacity-50"
          >
            <Globe className="h-3.5 w-3.5" />
            Refresh Live Govt Portal
          </button>
        </div>

        {/* Compact 1-Row "Check Any Age / Profile" Live Tester Bar */}
        <div
          data-testid="sarkari-age-tester"
          className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/90 p-2.5 text-xs"
        >
          <span className="font-bold text-teal-300">Check Any Age / Profile:</span>
          <input
            type="number"
            min={0}
            max={115}
            value={testAge}
            onChange={(e) => setTestAge(e.target.value)}
            placeholder="Age"
            className="w-20 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white outline-none focus:border-teal-400"
          />
          <select
            value={testState}
            onChange={(e) => {
              const nextSt = e.target.value;
              setTestState(nextSt);
              runEligibilityFetch(testAge, nextSt, testRole, false);
            }}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white outline-none focus:border-teal-400"
          >
            <option value="All India">All India</option>
            {INDIAN_STATES.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
          <select
            value={testRole}
            onChange={(e) => {
              const nextRole = e.target.value;
              setTestRole(nextRole);
              runEligibilityFetch(testAge, testState, nextRole, false);
            }}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-white outline-none focus:border-teal-400"
          >
            <option value="elder">Elder / Senior</option>
            <option value="child">Child / Student</option>
            <option value="caregiver">Caregiver / Parent</option>
          </select>
          <button
            type="button"
            onClick={checkAnyAgeEligibility}
            disabled={busy}
            data-testid="sarkari-check-eligibility-btn"
            className="flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1 text-xs font-bold text-white hover:bg-teal-500 disabled:opacity-50"
          >
            <Search className="h-3.5 w-3.5" />
            Check Eligibility
          </button>
          <button
            type="button"
            onClick={() => runEligibilityFetch(testAge, testState, testRole, !showAllStates)}
            disabled={busy}
            data-testid="sarkari-browse-all-btn"
            className={`rounded-lg border px-2.5 py-1 text-xs font-bold transition ${
              showAllStates
                ? "border-amber-400 bg-amber-500/20 text-amber-200"
                : "border-slate-700 bg-slate-900 text-slate-300 hover:border-teal-400"
            }`}
          >
            {showAllStates ? "Showing All India" : "Browse All States"}
          </button>
        </div>

        {liveRefreshNote && (
          <p className="mb-2 rounded-lg border border-emerald-500/30 bg-emerald-950/25 px-3 py-1.5 text-[11px] text-emerald-200">
            {liveRefreshNote}
          </p>
        )}
        {ineligibleNotes.length > 0 && !showAllStates && (
          <div
            data-testid="sarkari-ineligible-notes"
            className="mb-3 rounded-lg border border-amber-500/30 bg-amber-950/25 px-3 py-2 text-[11px] text-amber-200"
          >
            <strong className="text-amber-300">Filtered out by age/role eligibility in {testState}:</strong>{" "}
            {ineligibleNotes.join(" · ")}
          </div>
        )}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {schemes.map((s) => (
            <div key={s.id} className="rounded-xl border border-teal-500/30 bg-slate-900/80 p-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <h4 className="font-bold text-white">{s.title}</h4>
                <a
                  href={s.official_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-teal-300 hover:text-teal-200"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
              <div className="mt-1 inline-block rounded bg-teal-500/15 px-2 py-0.5 text-[10px] font-semibold text-teal-200">
                Eligible: {s.matched_member}
              </div>
              <p className="mt-1.5 text-slate-300">{s.benefit}</p>
              <ul className="mt-2 space-y-1 text-[11px] text-slate-400">
                {(s.checklist || []).slice(0, 3).map((step: string, i: number) => (
                  <li key={i} className="flex items-start gap-1.5">
                    <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-400" />
                    <span>{String(step).replace(/^[\s\-•*·]+/, "")}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>

      {/* BillAudit */}
      <div className="border-t border-slate-800 pt-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
            <FileSearch className="h-4 w-4" />
            BillAudit — Hospital Overcharge & Insurance Exclusion Auditor
          </div>
          <div className="flex items-center gap-2">
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
              <Upload className="h-3.5 w-3.5" />
              Upload Hospital Bill PDF
              <input type="file" accept=".pdf" onChange={uploadBill} className="hidden" />
            </label>
            <button
              onClick={auditSampleBill}
              disabled={busy}
              className="rounded-lg bg-teal-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-teal-500 disabled:opacity-50"
            >
              {busy ? "Auditing Bill..." : "Audit Sample Hospital Bill"}
            </button>
          </div>
        </div>

        {billAudit && (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
                <div className="text-[10px] text-slate-400">Total Billed</div>
                <div className="text-base font-bold text-white">
                  ₹{Number(billAudit.total_billed_inr).toLocaleString("en-IN")}
                </div>
              </div>
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/30 p-3">
                <div className="text-[10px] text-emerald-300">Potential Overcharge Recovery</div>
                <div className="text-base font-extrabold text-emerald-300">
                  ₹{Number(billAudit.potential_savings_inr).toLocaleString("en-IN")}
                </div>
              </div>
              <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-3">
                <div className="text-[10px] text-amber-300">Flags Detected</div>
                <div className="text-base font-bold text-amber-200">
                  {(billAudit.duplicates?.length || 0) + (billAudit.overcharges?.length || 0)} Issues
                </div>
              </div>
            </div>

            {billAudit.policy_coverage?.policy_title && (
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/30 px-3.5 py-2.5 text-xs text-emerald-100">
                <div className="font-bold text-emerald-300">
                  Insurance Policy Coverage Match: {billAudit.policy_coverage.policy_title}
                  {billAudit.policy_coverage.coverage_inr > 0
                    ? ` (Up to ₹${Number(billAudit.policy_coverage.coverage_inr).toLocaleString("en-IN")})`
                    : ""}
                </div>
                <p className="mt-0.5 text-[11px] text-emerald-200">
                  {billAudit.policy_coverage.coverage_summary}
                </p>
              </div>
            )}

            {/* Itemized Hospital Bill Table */}
            {(billAudit.line_items || []).length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/80">
                <table className="w-full text-left text-[11px]">
                  <thead className="border-b border-slate-800 bg-slate-900/90 text-slate-400">
                    <tr>
                      <th className="px-3 py-2">Date</th>
                      <th className="px-3 py-2">Line Item</th>
                      <th className="px-2 py-2 text-right">Qty</th>
                      <th className="px-2 py-2 text-right">Unit (₹)</th>
                      <th className="px-3 py-2 text-right">Total (₹)</th>
                      <th className="px-3 py-2">Audit Flag</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {billAudit.line_items.map((li: any, idx: number) => {
                      const isDup = (billAudit.duplicates || []).some(
                        (d: any) => d.item === li.description && d.date === li.date
                      );
                      const overMatch = (billAudit.overcharges || []).find(
                        (o: any) => o.item === li.description
                      );
                      const isOver = Boolean(overMatch);
                      return (
                        <tr
                          key={idx}
                          className={isDup || isOver ? "bg-rose-950/30 text-rose-100" : "text-slate-300"}
                        >
                          <td className="px-3 py-1.5 font-mono">{li.date}</td>
                          <td className="px-3 py-1.5 font-medium">{li.description}</td>
                          <td className="px-2 py-1.5 text-right">{li.qty}</td>
                          <td className="px-2 py-1.5 text-right">₹{li.unit_price}</td>
                          <td className="px-3 py-1.5 text-right font-semibold">₹{li.total}</td>
                          <td className="px-3 py-1.5">
                            {isDup ? (
                              <span className="rounded bg-rose-500/30 px-1.5 py-0.5 text-[10px] font-bold text-rose-200">
                                DUPLICATE
                              </span>
                            ) : isOver ? (
                              <span className="rounded bg-amber-500/30 px-1.5 py-0.5 text-[10px] font-bold text-amber-200">
                                {overMatch?.issue || "INFLATED CAP"}
                              </span>
                            ) : (
                              <span className="text-emerald-400">OK</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {[...(billAudit.duplicates || []), ...(billAudit.overcharges || [])].map(
              (f: any, idx: number) => (
                <div
                  key={idx}
                  className="rounded-xl border border-rose-500/30 bg-rose-950/25 p-2.5 text-rose-100"
                >
                  <strong className="text-rose-300">[{f.issue}]</strong> {f.item} — {f.explanation}
                </div>
              )
            )}

            {(billAudit.insurance_exclusions || []).map((ex: any, idx: number) => (
              <div
                key={idx}
                className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-2.5 text-amber-100"
              >
                <strong className="text-amber-300">{ex.clause}:</strong> {ex.plain_english}
              </div>
            ))}

            {billAudit.dispute_letter && (
              <button
                type="button"
                onClick={() => {
                  const blob = new Blob([billAudit.dispute_letter], { type: "text/plain;charset=utf-8" });
                  const u = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = u;
                  a.download = "kutumbos_cited_hospital_dispute_letter.txt";
                  document.body.appendChild(a);
                  a.click();
                  document.body.removeChild(a);
                  URL.revokeObjectURL(u);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-500"
              >
                <Download className="h-3.5 w-3.5" />
                Download Cited Hospital Dispute Letter
              </button>
            )}

            {billAudit.rag_grounding && (
              <GroundedAnswer
                data={billAudit.rag_grounding}
                dark
                title="Cited CGHS / PM-JAY Rate Caps & IRDAI List II Circulars"
              />
            )}
          </div>
        )}

        {schemeRag && (
          <div className="mt-4">
            <GroundedAnswer
              data={schemeRag}
              dark
              title="Cited Government Welfare Scheme Circulars"
            />
          </div>
        )}
      </div>
    </div>
  );
}
