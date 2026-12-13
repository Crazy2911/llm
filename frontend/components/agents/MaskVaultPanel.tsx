"use client";

import { useState } from "react";
import { Download, FileDown, Lock, ShieldCheck, Upload } from "lucide-react";
import { apiPost, apiPostForm } from "@/lib/api";

const SAMPLE_PII_TEXT =
  "Patient: Savitri Devi Sharma, Age 72F\nAadhaar: 4829 7310 6542 | PAN: ABZPS7291K\nPhone: +91 98480 55123 | Email: savitri.kanuru@example.com\nMRN: MRN-VJA-908412 | Address: Door 14-2-88, Kanuru, Vijayawada, AP 520007\nRx: Frusenex 40mg (Furosemide) once daily, Telma 40mg, Glycomet 500mg.";

export function MaskVaultPanel() {
  const [text, setText] = useState(SAMPLE_PII_TEXT);
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const runRedact = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/maskvault/redact", {
        text,
        include_sample_image: true,
      });
      setResult(res);
    } finally {
      setBusy(false);
    }
  };

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiPostForm<any>("/api/maskvault/redact-file", fd);
      setResult(res);
    } finally {
      setBusy(false);
    }
  };

  const downloadRedactedPng = () => {
    if (!result?.after_image_b64) return;
    const a = document.createElement("a");
    a.href = result.after_image_b64;
    a.download = "redacted_prescription.png";
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const downloadRedactedPdf = async () => {
    if (!result?.after_image_b64) return;
    const { jsPDF } = await import("jspdf");
    const img = new Image();
    img.src = result.after_image_b64;
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = () => reject(new Error("Image load failed"));
    });
    const landscape = img.naturalWidth > img.naturalHeight;
    const doc = new jsPDF({
      orientation: landscape ? "landscape" : "portrait",
      unit: "pt",
      format: "a4",
    });
    const pageW = doc.internal.pageSize.getWidth();
    const pageH = doc.internal.pageSize.getHeight();
    const margin = 32;
    const maxW = pageW - margin * 2;
    const maxH = pageH - margin * 2 - 28;
    const ratio = Math.min(maxW / img.naturalWidth, maxH / img.naturalHeight);
    const drawW = img.naturalWidth * ratio;
    const drawH = img.naturalHeight * ratio;
    doc.setFontSize(11);
    doc.text("KutumbOS MaskVault — PII-Redacted Document Copy", margin, margin);
    doc.addImage(result.after_image_b64, "PNG", margin, margin + 16, drawW, drawH);
    doc.save("redacted_prescription.pdf");
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-300">
          Intercepts every document, note, and prescription image BEFORE any external LLM call using Microsoft Presidio + Indian PII recognizers.
        </p>
        <div className="flex items-center gap-2">
          <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700">
            <Upload className="h-3.5 w-3.5" />
            Upload Prescription Image
            <input type="file" accept="image/*,.txt" onChange={handleFile} className="hidden" />
          </label>
          <button
            onClick={runRedact}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            <Lock className="h-3.5 w-3.5" />
            {busy ? "Redacting..." : "Run Zero-Leak Firewall"}
          </button>
        </div>
      </div>

      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={5}
        className="w-full rounded-xl border border-slate-700 bg-slate-950/90 p-3 font-mono text-xs text-slate-200 outline-none focus:border-emerald-500"
      />

      {result && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded-xl border border-rose-500/30 bg-rose-950/20 p-3">
              <div className="mb-1 text-xs font-bold text-rose-300">Raw Input (Never Sent to Cloud)</div>
              <pre className="whitespace-pre-wrap font-mono text-[11px] text-slate-300">
                {result.original_preview}
              </pre>
            </div>
            <div className="rounded-xl border border-emerald-500/40 bg-emerald-950/20 p-3">
              <div className="mb-1 flex items-center gap-1.5 text-xs font-bold text-emerald-300">
                <ShieldCheck className="h-3.5 w-3.5" />
                Redacted Payload ({result.entities_masked?.length || 0} Entities Masked)
              </div>
              <pre className="whitespace-pre-wrap font-mono text-[11px] text-emerald-100">
                {result.redacted_text}
              </pre>
            </div>
          </div>

          {result.pii_status && (
            <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-1 text-xs font-bold text-emerald-200">
              <ShieldCheck className="h-3.5 w-3.5" />
              {result.pii_status}
            </div>
          )}

          {result.before_image_b64 && result.after_image_b64 && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-2">
                <div className="mb-1.5 text-[11px] font-semibold text-rose-300">
                  Before — Raw Prescription Slip (PII Visible)
                </div>
                <img
                  src={result.before_image_b64}
                  alt="Before redaction"
                  className="w-full rounded-lg border border-slate-800"
                />
              </div>
              <div className="rounded-xl border border-emerald-500/40 bg-slate-950 p-2">
                <div className="mb-1.5 text-[11px] font-semibold text-emerald-300">
                  After — MaskVault Redacted Image (Rx Preserved)
                </div>
                <img
                  src={result.after_image_b64}
                  alt="After redaction"
                  className="w-full rounded-lg border border-emerald-500/30"
                />
                <div className="mt-2.5 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={downloadRedactedPng}
                    data-testid="download-redacted-png-btn"
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-emerald-500"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Redacted PNG
                  </button>
                  <button
                    type="button"
                    onClick={downloadRedactedPdf}
                    data-testid="download-redacted-pdf-btn"
                    className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-emerald-500/50 bg-emerald-950/60 px-3 py-1.5 text-[11px] font-bold text-emerald-200 hover:bg-emerald-900/60"
                  >
                    <FileDown className="h-3.5 w-3.5" />
                    Download Redacted PDF
                  </button>
                </div>
              </div>
            </div>
          )}

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
            <div className="mb-2 text-xs font-semibold text-slate-300">
              Local Ephemeral Re-Hydration Token Map (Browser-Only)
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(result.token_map || {}).map(([tok, val]) => (
                <span
                  key={tok}
                  className="rounded-lg border border-emerald-500/30 bg-slate-950 px-2 py-1 font-mono text-[11px]"
                >
                  <strong className="text-emerald-300">{tok}</strong> →{" "}
                  <span className="text-slate-400">{String(val)}</span>
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
