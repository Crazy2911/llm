"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileHeart,
  FileText,
  Loader2,
  Receipt,
  ShieldCheck,
  Sparkles,
  Upload,
  UtensilsCrossed,
} from "lucide-react";
import { apiPostForm } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";
import { BeforeAfterSlider } from "@/components/consumer/BeforeAfterSlider";

type SmartHint = "auto" | "prescription" | "lab_report" | "hospital_bill" | "fridge_photo" | "policy_vault" | "textbook";

const ROUTE_DISPLAY_NAMES: Record<string, string> = {
  dischargeshield: "Prescription & Medicine Safety",
  prescription: "Prescription & Medicine Safety",
  lab_report: "LabPulse Biomarker Analyzer",
  billaudit: "Hospital Bill Auditor",
  hospital_bill: "Hospital Bill Auditor",
  fridge: "CareOps Fridge Meal Planner",
  fridge_photo: "CareOps Fridge Meal Planner",
  policy_vault: "KutumbVault Policy Analyzer",
  insurance_vault: "KutumbVault Policy Analyzer",
  textbook: "StudyBuddy Textbook Indexer",
};

export function SmartDropzoneCard() {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const setActiveAgentModal = useKutumbStore((s) => s.setActiveAgentModal);

  const [hint, setHint] = useState<SmartHint>("auto");
  const [busy, setBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [output, setOutput] = useState<{
    routed_to: string;
    classification_reason: string;
    result: any;
  } | null>(null);

  const processFile = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("hint", hint);
      const res = await apiPostForm<any>("/api/smart-scan", fd);
      setOutput(res);
      await refreshAll();
    } catch (err: any) {
      setError(err?.message || "Could not analyze file. Please try another PDF or photo.");
    } finally {
      setBusy(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) processFile(f);
    e.target.value = "";
  };

  const handleDrop = (e: React.DragEvent<HTMLLabelElement>) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) processFile(f);
  };

  const downloadRedactedPng = (dataUrl: string) => {
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = "redacted_prescription.png";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  const downloadRedactedPdf = async (dataUrl: string) => {
    const { jsPDF } = await import("jspdf");
    const img = new Image();
    img.src = dataUrl;
    await new Promise<void>((resolve) => {
      img.onload = () => resolve();
      img.onerror = () => resolve();
    });
    const landscape = img.width > img.height;
    const pdf = new jsPDF({ orientation: landscape ? "landscape" : "portrait", unit: "pt", format: "a4" });
    const pw = pdf.internal.pageSize.getWidth();
    const ph = pdf.internal.pageSize.getHeight();
    const margin = 32;
    const maxW = pw - margin * 2;
    const maxH = ph - margin * 2 - 24;
    const ratio = Math.min(maxW / Math.max(1, img.width), maxH / Math.max(1, img.height));
    const drawW = img.width * ratio;
    const drawH = img.height * ratio;
    pdf.setFontSize(11);
    pdf.text("KutumbOS MaskVault — Privacy-Redacted Document", margin, 26);
    pdf.addImage(dataUrl, "PNG", (pw - drawW) / 2, 40, drawW, drawH);
    pdf.save("redacted_prescription.pdf");
  };

  const downloadDisputeLetter = (letterText: string) => {
    const blob = new Blob([letterText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "kutumbos_cited_hospital_dispute_letter.txt";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <section
      data-testid="smart-dropzone-card"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
              <Sparkles className="h-4 w-4" />
            </span>
            <h2 className="text-lg font-bold text-[#1F2937]">Smart Document &amp; Fridge Dropzone</h2>
          </div>
          <p className="mt-1 text-xs text-[#6B7280]">
            Drop any prescription, hospital discharge PDF, medical bill, or fridge photo — automatically masked for privacy and routed to the right specialist.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ["auto", "Auto-Route"],
              ["prescription", "Prescription"],
              ["lab_report", "Lab Report"],
              ["hospital_bill", "Hospital Bill"],
              ["fridge_photo", "Fridge Photo"],
              ["policy_vault", "Policy / Vault"],
              ["textbook", "Textbook"],
            ] as const
          ).map(([k, lbl]) => (
            <button
              key={k}
              type="button"
              onClick={() => setHint(k)}
              className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                hint === k
                  ? "bg-[#2E7D5B] text-white shadow-sm"
                  : "border border-[#E7E0D6] bg-[#FAF8F5] text-[#4B5563] hover:border-[#2E7D5B]/40"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      {/* Dropzone */}
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        data-testid="smart-dropzone-input-label"
        className={`mt-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-8 text-center transition ${
          dragOver
            ? "border-[#2E7D5B] bg-emerald-50/70"
            : "border-[#DDD5C7] bg-[#FAF8F5] hover:border-[#2E7D5B]/60 hover:bg-emerald-50/30"
        }`}
      >
        {busy ? (
          <>
            <Loader2 className="h-8 w-8 animate-spin text-[#2E7D5B]" />
            <div className="mt-2 text-sm font-semibold text-[#1F2937]">
              Protecting private IDs &amp; analyzing your upload...
            </div>
          </>
        ) : (
          <>
            <div className="flex items-center gap-3 text-[#2E7D5B]">
              <FileHeart className="h-6 w-6" />
              <Upload className="h-7 w-7" />
              <UtensilsCrossed className="h-6 w-6 text-[#D97706]" />
            </div>
            <div className="mt-2.5 text-sm font-bold text-[#1F2937]">
              Drop a PDF or photo here, or tap to choose a file
            </div>
            <p className="mt-1 text-xs text-[#6B7280]">
              Supports Prescriptions · Discharge PDFs · Hospital Bills · Indian Fridge Photos
            </p>
          </>
        )}
        <input
          type="file"
          accept=".pdf,image/*,.png,.jpg,.jpeg,.webp"
          onChange={handleFileChange}
          className="hidden"
          disabled={busy}
        />
      </label>

      {error && (
        <div className="mt-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#991B1B]">
          {error}
        </div>
      )}

      {/* Routed Output Card */}
      {output && (
        <div
          data-testid="smart-dropzone-result"
          className="mt-4 space-y-3 rounded-2xl border border-[#E7E0D6] bg-[#FAF8F5] p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-bold text-[#2E7D5B]">
              <CheckCircle2 className="h-4 w-4" />
              Routed to {ROUTE_DISPLAY_NAMES[output.routed_to] || output.routed_to}
              <span className="font-normal text-[#6B7280]">· {output.classification_reason}</span>
            </div>
            {(output.routed_to === "dischargeshield" ||
              output.routed_to === "prescription" ||
              output.routed_to === "billaudit" ||
              output.routed_to === "hospital_bill" ||
              output.routed_to === "fridge" ||
              output.routed_to === "fridge_photo") && (
              <button
                type="button"
                onClick={() =>
                  setActiveAgentModal(
                    output.routed_to === "dischargeshield" || output.routed_to === "prescription"
                      ? "dischargeshield"
                      : output.routed_to === "billaudit" || output.routed_to === "hospital_bill"
                      ? "sarkarihaq"
                      : "careops"
                  )
                }
                className="text-xs font-semibold text-[#2E7D5B] underline"
              >
                Open Full Details
              </button>
            )}
          </div>

          {output.result?.error && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs font-semibold text-amber-950">
              {output.result.error}
            </div>
          )}

          {/* 1. Prescription / Discharge result + Interactive MaskVault Before/After Slider */}
          {(output.routed_to === "dischargeshield" || output.routed_to === "prescription") && output.result && (
            <div className="space-y-3">
              <p className="text-sm font-semibold text-[#1F2937]">{output.result.summary}</p>
              {output.result.synced_to_member && (
                <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-[#166534]">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Auto-synced medications &amp; conditions to {output.result.synced_to_member}&apos;s profile
                </div>
              )}
              {(output.result.duplicate_salts || []).map((d: any, i: number) => (
                <div
                  key={i}
                  className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#991B1B]"
                >
                  <div className="font-bold">
                    Duplicate Medicine Salt: {d.generic_salt} ({d.home_brand} + {d.discharge_brand})
                  </div>
                  <p className="mt-1">{d.action}</p>
                </div>
              ))}
              {output.result.redaction?.after_image_b64 && (
                <div className="rounded-xl border border-[#E7E0D6] bg-white p-3">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[#1F2937]">
                      Privacy-Redacted Preview ({output.result.redaction.pii_status || "PII Blurred"})
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => downloadRedactedPng(output.result.redaction.after_image_b64)}
                        className="inline-flex items-center gap-1 rounded-lg bg-[#2E7D5B] px-2.5 py-1 text-[11px] font-bold text-white hover:bg-[#24664A]"
                      >
                        <Download className="h-3 w-3" />
                        Download Redacted PNG
                      </button>
                      <button
                        type="button"
                        onClick={() => downloadRedactedPdf(output.result.redaction.after_image_b64)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#2E7D5B] bg-white px-2.5 py-1 text-[11px] font-bold text-[#2E7D5B] hover:bg-emerald-50"
                      >
                        <FileText className="h-3 w-3" />
                        Download Redacted PDF
                      </button>
                    </div>
                  </div>
                  {output.result.redaction?.before_image_b64 ? (
                    <BeforeAfterSlider
                      beforeSrc={output.result.redaction.before_image_b64}
                      afterSrc={output.result.redaction.after_image_b64}
                      piiStatus={output.result.redaction.pii_status}
                    />
                  ) : (
                    <img
                      src={output.result.redaction.after_image_b64}
                      alt="Redacted prescription preview"
                      className="max-h-56 w-full rounded-lg border border-[#ECE7DF] object-contain"
                    />
                  )}
                </div>
              )}
            </div>
          )}

          {/* 2. Hospital Bill Audit result */}
          {(output.routed_to === "billaudit" || output.routed_to === "hospital_bill") && output.result && (
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-bold text-[#1F2937]">
                <span className="flex items-center gap-1.5">
                  <Receipt className="h-4 w-4 text-[#D97706]" />
                  Bill Date: {output.result.bill_date || "Detected"} · Potential Savings: ₹
                  {(output.result.potential_savings_inr || 0).toLocaleString("en-IN")}
                </span>
                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs text-[#92400E]">
                    {(output.result.flagged_items || []).length} Flagged Item(s)
                  </span>
                  {output.result.dispute_letter && (
                    <button
                      type="button"
                      onClick={() => downloadDisputeLetter(output.result.dispute_letter)}
                      data-testid="download-dispute-letter-btn"
                      className="inline-flex items-center gap-1 rounded-full bg-[#2E7D5B] px-3 py-1 text-[11px] font-bold text-white hover:bg-[#24664A]"
                    >
                      <Download className="h-3 w-3" />
                      Cited Dispute Letter
                    </button>
                  )}
                </div>
              </div>
              {output.result.policy_coverage?.policy_title && (
                <div
                  data-testid="bill-policy-coverage-match"
                  className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-3.5 py-2.5 text-xs text-emerald-950"
                >
                  <div className="font-bold text-[#2E7D5B]">
                    Active Insurance Match: {output.result.policy_coverage.policy_title}
                    {output.result.policy_coverage.coverage_inr > 0
                      ? ` (Covered up to ₹${Number(output.result.policy_coverage.coverage_inr).toLocaleString("en-IN")})`
                      : ""}
                  </div>
                  <p className="mt-0.5 text-[11px] text-emerald-900">
                    {output.result.policy_coverage.coverage_summary}
                  </p>
                </div>
              )}
              {(output.result.flagged_items || []).slice(0, 5).map((f: any, idx: number) => (
                <div
                  key={idx}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs text-[#92400E]"
                >
                  <div>
                    <span className="font-bold">{f.description}</span>
                    <span className="ml-2 text-[11px]">({f.issue_type})</span>
                  </div>
                  <span className="font-bold">₹{Number(f.overcharge_inr || f.total || 0).toLocaleString("en-IN")}</span>
                </div>
              ))}
            </div>
          )}

          {/* 3. Fridge Meal Plan result */}
          {(output.routed_to === "fridge" || output.routed_to === "fridge_photo") && output.result && (
            <div className="space-y-2.5">
              <div className="text-sm font-bold text-[#1F2937]">{output.result.shared_base_meal}</div>
              {output.result.allergen_alert && (
                <div className="flex items-start gap-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs font-semibold text-[#991B1B]">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{output.result.allergen_alert}</span>
                </div>
              )}
              {Array.isArray(output.result.detected_ingredients) && (
                <div className="flex flex-wrap gap-1.5">
                  {output.result.detected_ingredients.map((item: string) => (
                    <span
                      key={item}
                      className="rounded-full border border-[#E7E0D6] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#374151]"
                    >
                      {item}
                    </span>
                  ))}
                </div>
              )}
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-xs">
                <div className="rounded-xl bg-white p-3 border border-[#ECE7DF]">
                  <div className="font-bold text-[#2E7D5B]">{output.result.grandma_adaptation?.target || "Elder Plate"}</div>
                  <p className="mt-1 text-[#4B5563]">{(output.result.grandma_adaptation?.modifications || []).join(" ")}</p>
                </div>
                <div className="rounded-xl bg-white p-3 border border-[#ECE7DF]">
                  <div className="font-bold text-[#D97706]">{output.result.child_adaptation?.target || "Kids Plate"}</div>
                  <p className="mt-1 text-[#4B5563]">{(output.result.child_adaptation?.modifications || []).join(" ")}</p>
                </div>
              </div>
            </div>
          )}

          {/* 4. Lab Report result */}
          {output.routed_to === "lab_report" && output.result && (
            <div className="space-y-2 text-xs text-[#1F2937]">
              <div className="font-bold text-[#2E7D5B]">
                Lab Report: {output.result.doc_name} ({output.result.extracted_rows?.length || output.result.current_upload?.biomarkers?.length || 0} biomarker reading(s))
              </div>
              {output.result.patient_mismatch_warning && (
                <div className="rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 font-semibold text-amber-950">
                  ⚠️ {output.result.patient_mismatch_warning}
                </div>
              )}
              <div className="flex flex-wrap gap-1.5">
                {(output.result.current_upload?.biomarkers || output.result.extracted_rows || []).map((b: any, i: number) => (
                  <span
                    key={i}
                    className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-[11px] font-bold text-[#1F2937]"
                  >
                    {b.test_name}: {b.value ?? b.result_value} {b.unit}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* 5. Insurance / Legal Vault result */}
          {(output.routed_to === "policy_vault" || output.routed_to === "insurance_vault") && output.result?.item && (
            <div className="space-y-2">
              <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-3 text-xs text-indigo-950">
                <div className="font-bold">
                  Saved to KutumbVault: {output.result.item.title} ({output.result.item.category})
                </div>
                <div className="mt-1 text-[11px]">
                  Expiry: {output.result.item.expiry_date || "Not listed"} · Cover:{" "}
                  {output.result.item.coverage_inr
                    ? `₹${Number(output.result.item.coverage_inr).toLocaleString("en-IN")}`
                    : "Check policy"}
                </div>
              </div>
              {!output.result.item.nominee ? (
                <div
                  data-testid="dropzone-missing-nominee-alert"
                  className="flex items-start gap-2 rounded-xl border-2 border-[#DC2626] bg-[#FEF2F2] px-3.5 py-2.5 text-xs font-bold text-[#991B1B]"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" />
                  <span>
                    NOMINEE MISSING — Action Needed: No registered nominee was found on this document. Add a nominee
                    with your insurer/bank and re-upload to clear this Red Alert.
                  </span>
                </div>
              ) : (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs font-semibold text-[#166534]">
                  ✓ Registered Nominee Verified: {output.result.item.nominee}
                </div>
              )}
            </div>
          )}

          {/* 6. School Textbook result */}
          {output.routed_to === "textbook" && output.result && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-950">
              <div className="font-bold">
                Indexed to StudyBuddy: {output.result.doc_name} ({output.result.chunks_indexed} chunks across{" "}
                {output.result.pages_parsed} page(s))
              </div>
              <div className="mt-0.5 text-[11px]">
                Ready for cited homework Q&amp;A and 5-question quizzes inside Kids Tablet → StudyBuddy Tutor.
              </div>
            </div>
          )}

          {/* Universal Inline Citations & Source Proof for Prescription / Bill / Fridge / Lab */}
          {output.result?.rag_grounding && (
            <GroundedAnswer
              data={output.result.rag_grounding}
              title="Verified Source Citations & Grounding Proof"
            />
          )}
        </div>
      )}
    </section>
  );
}
