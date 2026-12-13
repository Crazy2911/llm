"use client";

import { useEffect, useState } from "react";
import { AlertOctagon, Download, FileCheck2, FileDown, Pill, Upload } from "lucide-react";
import { apiGet, apiPostForm } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";

export function DischargePanel() {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const [audit, setAudit] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [lang, setLang] = useState<"en-IN" | "te-IN" | "hi-IN">("en-IN");
  const [selectedPdf, setSelectedPdf] = useState<File | null>(null);
  const [selectedPillImg, setSelectedPillImg] = useState<File | null>(null);

  useEffect(() => {
    apiGet<{ audit: any }>("/api/discharge/latest")
      .then((res) => {
        if (res.audit) setAudit(res.audit);
      })
      .catch(() => {});
  }, []);

  const runSampleAudit = async () => {
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("use_sample", "true");
      if (selectedPillImg) fd.append("pill_image", selectedPillImg);
      const res = await apiPostForm<any>("/api/discharge/audit", fd);
      setAudit(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const runCustomUpload = async (pdfFile?: File | null, pillFile?: File | null) => {
    const pdfToUse = pdfFile !== undefined ? pdfFile : selectedPdf;
    const pillToUse = pillFile !== undefined ? pillFile : selectedPillImg;
    setBusy(true);
    try {
      const fd = new FormData();
      if (pdfToUse) {
        fd.append("pdf", pdfToUse);
        fd.append("use_sample", "false");
      } else {
        fd.append("use_sample", "true");
      }
      if (pillToUse) {
        fd.append("pill_image", pillToUse);
      }
      const res = await apiPostForm<any>("/api/discharge/audit", fd);
      setAudit(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleUploadPdf = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSelectedPdf(file);
    await runCustomUpload(file, selectedPillImg);
  };

  const handleUploadPillImage = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSelectedPillImg(file);
    await runCustomUpload(selectedPdf, file);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-300">
          MaskVault redacts PII → OCR extracts meds → openFDA + Indian brand-to-generic lookup catches silent salt duplicates.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
            <Upload className="h-3.5 w-3.5" />
            {selectedPdf ? `PDF: ${selectedPdf.name.slice(0, 14)}` : "Upload Discharge PDF"}
            <input type="file" accept=".pdf" onChange={handleUploadPdf} className="hidden" />
          </label>
          <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-violet-500/40 bg-violet-500/15 px-3 py-1.5 text-xs font-medium text-violet-200 hover:bg-violet-500/25">
            <Pill className="h-3.5 w-3.5" />
            {selectedPillImg ? `Photo: ${selectedPillImg.name.slice(0, 14)}` : "Upload Pill-Strip Photo"}
            <input type="file" accept="image/*" onChange={handleUploadPillImage} className="hidden" />
          </label>
          <button
            onClick={runSampleAudit}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-amber-500 disabled:opacity-50"
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            {busy ? "Auditing..." : "Audit Sample Discharge + Pill Strip"}
          </button>
        </div>
      </div>

      {audit && (
        <div className="space-y-4">
          {audit.duplicate_salts?.map((d: any, idx: number) => (
            <div
              key={idx}
              className="rounded-xl border-2 border-rose-500 bg-rose-950/50 p-3.5 text-xs text-rose-100"
            >
              <div className="flex items-center gap-2 text-sm font-extrabold text-rose-300">
                <AlertOctagon className="h-5 w-5" />
                SILENT DUPLICATE GENERIC SALT: {d.generic_salt} ({d.home_brand} + {d.discharge_brand})
              </div>
              <p className="mt-1.5">{d.action}</p>
              {d.openfda_warning && (
                <p className="mt-1.5 rounded-lg bg-slate-950/70 p-2 font-mono text-[11px] text-amber-200">
                  [{d.openfda_source}] {d.openfda_warning}
                </p>
              )}
            </div>
          ))}

          {/* Before / After Prescription Image Redaction */}
          {audit.redaction?.before_image_b64 && audit.redaction?.after_image_b64 && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-2">
                <div className="mb-1 text-[11px] font-semibold text-rose-300">
                  Original Prescription Slip (Before MaskVault)
                </div>
                <img src={audit.redaction.before_image_b64} alt="Raw Rx" className="w-full rounded-lg" />
              </div>
              <div className="rounded-xl border border-emerald-500/40 bg-slate-950 p-2">
                <div className="mb-1 text-[11px] font-semibold text-emerald-300">
                  MaskVault Redacted Preview (PII Blurred)
                </div>
                <img src={audit.redaction.after_image_b64} alt="Redacted Rx" className="w-full rounded-lg" />
                <div className="mt-2.5 flex flex-wrap gap-2">
                  <button
                    type="button"
                    data-testid="discharge-download-png-btn"
                    onClick={() => {
                      const a = document.createElement("a");
                      a.href = audit.redaction.after_image_b64;
                      a.download = "redacted_prescription.png";
                      document.body.appendChild(a);
                      a.click();
                      a.remove();
                    }}
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-emerald-500"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Redacted PNG
                  </button>
                  <button
                    type="button"
                    data-testid="discharge-download-pdf-btn"
                    onClick={async () => {
                      const { jsPDF } = await import("jspdf");
                      const img = new Image();
                      img.src = audit.redaction.after_image_b64;
                      await new Promise<void>((res, rej) => {
                        img.onload = () => res();
                        img.onerror = () => rej();
                      });
                      const doc = new jsPDF({
                        orientation: img.naturalWidth > img.naturalHeight ? "landscape" : "portrait",
                        unit: "pt",
                        format: "a4",
                      });
                      const pw = doc.internal.pageSize.getWidth();
                      const ph = doc.internal.pageSize.getHeight();
                      const m = 32;
                      const r = Math.min((pw - m * 2) / img.naturalWidth, (ph - m * 2 - 28) / img.naturalHeight);
                      doc.setFontSize(11);
                      doc.text("KutumbOS MaskVault — PII-Redacted Prescription", m, m);
                      doc.addImage(audit.redaction.after_image_b64, "PNG", m, m + 16, img.naturalWidth * r, img.naturalHeight * r);
                      doc.save("redacted_prescription.pdf");
                    }}
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-emerald-500/50 bg-emerald-950/60 px-3 py-1.5 text-[11px] font-bold text-emerald-200 hover:bg-emerald-900/60"
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    Download Redacted PDF
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Extracted Meds */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-white">
              <Pill className="h-4 w-4 text-violet-400" />
              Extracted Discharge Medications ({audit.extracted_medications?.length || 0})
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {(audit.extracted_medications || []).map((m: any, i: number) => (
                <div key={i} className="rounded-lg border border-slate-800 bg-slate-950 p-2 text-xs">
                  <div className="font-bold text-white">{m.brand_name}</div>
                  <div className="text-[11px] text-violet-300">Generic Salt: {m.generic_salt}</div>
                  <div className="text-[11px] text-slate-400">
                    {m.frequency} • {m.timing}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Vernacular Recovery Schedule */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-bold text-emerald-300">
                Vernacular Recovery Schedule (Injected into KathaPulse Call)
              </span>
              <div className="flex gap-1">
                {(["en-IN", "te-IN", "hi-IN"] as const).map((l) => (
                  <button
                    key={l}
                    onClick={() => setLang(l)}
                    className={`rounded px-2 py-0.5 text-[10px] font-bold ${
                      lang === l ? "bg-emerald-500 text-slate-950" : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {l === "en-IN" ? "English" : l === "te-IN" ? "తెలుగు" : "हिन्दी"}
                  </button>
                ))}
              </div>
            </div>
            <div className="space-y-1.5 text-xs">
              {(audit.vernacular_schedule?.[lang] || []).map((s: any, idx: number) => (
                <div key={idx} className="rounded-lg bg-slate-950/80 p-2">
                  <strong className="text-cyan-300">{s.slot}:</strong>{" "}
                  <span className="text-slate-200">{s.instruction}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
