"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronDown, Download, Film, HeartHandshake, HeartPulse, Loader2, LogOut, PhoneCall, QrCode, Smartphone, Zap } from "lucide-react";
import { apiGet } from "@/lib/api";
import { AuthProfile, clearAuthSession, getAuthProfile, hydrateTokenFromQuery } from "@/lib/auth";
import { useKutumbStore } from "@/lib/store";
import { stopAllVoice } from "@/lib/tts";
import { PairDevicesModal } from "@/components/consumer/PairDevicesModal";
import { EmergencyICEModal } from "@/components/safety/EmergencyICEModal";

export function ParentHeader() {
  const router = useRouter();
  const xrayMode = useKutumbStore((s) => s.xrayMode);
  const setXrayMode = useKutumbStore((s) => s.setXrayMode);
  const familyOverview = useKutumbStore((s) => s.familyOverview);
  const [pairOpen, setPairOpen] = useState(false);
  const [iceOpen, setIceOpen] = useState(false);
  const [previewMenuOpen, setPreviewMenuOpen] = useState(false);
  const [exportingDossier, setExportingDossier] = useState(false);
  const [profile, setProfile] = useState<AuthProfile | null>(null);

  useEffect(() => {
    setProfile(getAuthProfile());
    hydrateTokenFromQuery().then((p) => {
      if (p) setProfile(p);
    });
  }, []);

  const handleExportDossierPdf = async () => {
    setExportingDossier(true);
    try {
      const dossier = await apiGet<any>("/api/rag/dossier");
      const { jsPDF } = await import("jspdf");
      const pdf = new jsPDF({ orientation: "portrait", unit: "pt", format: "a4" });
      const pageW = pdf.internal.pageSize.getWidth();
      let y = 44;
      const margin = 40;
      const maxW = pageW - margin * 2;

      const writeBlock = (text: string, size = 10, bold = false) => {
        pdf.setFont("helvetica", bold ? "bold" : "normal");
        pdf.setFontSize(size);
        const lines = pdf.splitTextToSize(text, maxW);
        for (const ln of lines) {
          if (y > 780) {
            pdf.addPage();
            y = 44;
          }
          pdf.text(ln, margin, y);
          y += size + 4;
        }
      };

      writeBlock(`KutumbOS Grounded Family Care Dossier — ${dossier.family_name}`, 15, true);
      writeBlock(`Generated: ${dossier.generated_at} | ${dossier.disclaimer}`, 9, false);
      y += 10;

      writeBlock("1. Audited Prescriptions & Clinical Safety", 12, true);
      if (dossier.discharge_audit?.summary) {
        writeBlock(dossier.discharge_audit.summary, 10, false);
        for (const d of dossier.discharge_audit.duplicate_salts || []) {
          writeBlock(`- DUPLICATE SALT (${d.generic_salt}): ${d.home_brand} + ${d.discharge_brand} — ${d.action}`, 9.5, false);
        }
      } else {
        writeBlock("No prescriptions audited yet.", 9.5, false);
      }
      y += 8;

      writeBlock("2. Flagged Hospital Bill Overcharges", 12, true);
      if (dossier.bill_audit) {
        writeBlock(
          `Invoice Date: ${dossier.bill_audit.bill_date || "N/A"} | Potential Savings: Rs ${Number(
            dossier.bill_audit.potential_savings_inr || 0
          ).toLocaleString("en-IN")}`,
          10,
          false
        );
        for (const f of dossier.bill_audit.flagged_items || []) {
          writeBlock(`- ${f.description} (${f.issue_type}): Rs ${f.overcharge_inr || f.total || 0}`, 9.5, false);
        }
      } else {
        writeBlock("No hospital bills audited yet.", 9.5, false);
      }
      y += 8;

      writeBlock("3. Matched Government Welfare Schemes", 12, true);
      for (const s of dossier.matched_schemes || []) {
        writeBlock(`- ${s.title || s.name}: ${s.benefit || s.match_reason || ""}`, 9.5, false);
      }
      y += 8;

      writeBlock("4. Numbered Source Bibliography (Hybrid Qdrant + BM25 + FlashRank)", 12, true);
      for (const b of dossier.bibliography || []) {
        writeBlock(`[${b.citation_num}] ${b.doc_name} (Page ${b.page}, ${b.section}) — ${b.snippet}`, 8.5, false);
      }

      pdf.save("kutumbos_grounded_family_dossier.pdf");
    } catch {
      // ignore export error gracefully
    } finally {
      setExportingDossier(false);
    }
  };

  const handleSignOut = () => {
    stopAllVoice();
    clearAuthSession();
    router.push("/");
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-[#ECE7DF] bg-[#FAF8F5]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          {/* Warm Parent Brand + Active Signed-In Family Badge */}
          <Link href="/parent" className="flex items-center gap-3 text-left">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#2E7D5B] text-white shadow-sm">
              <HeartHandshake className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-lg font-bold tracking-tight text-[#1F2937]">KutumbOS</span>
                <span
                  data-testid="active-family-badge"
                  className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-semibold text-[#2E7D5B]"
                >
                  {profile?.family_name || "Kanuru Demo Family"}
                </span>
              </div>
              <p className="text-xs text-[#6B7280]">
                {profile?.is_demo === false
                  ? `${profile.parent_name} · ${profile.city}${profile.state ? `, ${profile.state}` : ""} (${
                      profile.living_arrangement === "remote" ? "Remote Care" : "Same Home"
                    })`
                  : `${profile?.parent_name || "Rahul"} · Quiet circle of care for Amma & Aarav`}
              </p>
            </div>
          </Link>

          {/* Right Controls: Emergency ICE, Export Dossier, Pair Devices (QR), Device Preview, Demo & Telemetry */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setIceOpen(true)}
              data-testid="header-emergency-ice-btn"
              className="flex items-center gap-1.5 rounded-full bg-[#DC2626] px-3.5 py-2 text-xs font-extrabold text-white shadow-sm transition hover:bg-[#B91C1C]"
            >
              <HeartPulse className="h-3.5 w-3.5" />
              Emergency ICE
            </button>

            <button
              onClick={handleExportDossierPdf}
              disabled={exportingDossier}
              data-testid="export-dossier-pdf-btn"
              className="flex items-center gap-1.5 rounded-full border border-[#2E7D5B]/35 bg-white px-3.5 py-2 text-xs font-semibold text-[#2E7D5B] transition hover:bg-emerald-50 disabled:opacity-50"
            >
              {exportingDossier ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
              Export Family Dossier (PDF)
            </button>

            <button
              onClick={() => setPairOpen(true)}
              data-testid="pair-devices-btn"
              className="flex items-center gap-1.5 rounded-full border border-[#2E7D5B]/35 bg-emerald-50/80 px-3.5 py-2 text-xs font-semibold text-[#2E7D5B] transition hover:bg-emerald-100"
            >
              <QrCode className="h-3.5 w-3.5" />
              Pair Family Devices (QR)
            </button>

            {/* Subtle Preview Device View dropdown for solo laptop testing */}
            <div className="relative">
              <button
                onClick={() => setPreviewMenuOpen(!previewMenuOpen)}
                data-testid="preview-device-btn"
                className="flex items-center gap-1.5 rounded-full border border-[#DFD8CC] bg-white px-3.5 py-2 text-xs font-semibold text-[#4B5563] transition hover:border-[#2E7D5B]/40 hover:text-[#1F2937]"
              >
                <Smartphone className="h-3.5 w-3.5 text-[#6B7280]" />
                Preview Device View
                <ChevronDown className="h-3.5 w-3.5" />
              </button>
              {previewMenuOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-2xl border border-[#ECE7DF] bg-white p-1.5 shadow-xl">
                  <Link
                    href="/amma"
                    onClick={() => setPreviewMenuOpen(false)}
                    data-testid="preview-amma-link"
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-semibold text-[#1F2937] hover:bg-[#FAF8F5]"
                  >
                    <PhoneCall className="h-4 w-4 text-[#2E7D5B]" />
                    <div>
                      <div>Amma&apos;s Voice Kiosk</div>
                      <div className="text-[10px] font-normal text-[#6B7280]">/amma · PIN 1234 to exit</div>
                    </div>
                  </Link>
                  <Link
                    href="/aarav"
                    onClick={() => setPreviewMenuOpen(false)}
                    data-testid="preview-aarav-link"
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-xs font-semibold text-[#1F2937] hover:bg-[#FAF8F5]"
                  >
                    <Film className="h-4 w-4 text-[#D97706]" />
                    <div>
                      <div>Aarav&apos;s Storybook Cinema</div>
                      <div className="text-[10px] font-normal text-[#6B7280]">/aarav · PIN 1234 to exit</div>
                    </div>
                  </Link>
                </div>
              )}
            </div>

            <button
              onClick={() => setXrayMode(!xrayMode)}
              data-testid="xray-toggle-btn"
              className={`flex items-center gap-1.5 rounded-full border px-3.5 py-2 text-xs font-semibold transition ${
                xrayMode
                  ? "border-slate-800 bg-[#0F172A] text-cyan-300 shadow-md"
                  : "border-[#DFD8CC] bg-white text-[#4B5563] hover:border-[#2E7D5B]/50 hover:text-[#1F2937]"
              }`}
            >
              <Zap className={`h-3.5 w-3.5 ${xrayMode ? "text-amber-400" : "text-[#D97706]"}`} />
              Demo &amp; Telemetry
            </button>

            <button
              onClick={handleSignOut}
              data-testid="sign-out-btn"
              className="flex items-center gap-1.5 rounded-full border border-[#DFD8CC] bg-white px-3 py-2 text-xs font-semibold text-[#6B7280] transition hover:border-rose-300 hover:bg-rose-50 hover:text-[#DC2626]"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <PairDevicesModal open={pairOpen} onClose={() => setPairOpen(false)} />
      <EmergencyICEModal
        open={iceOpen}
        onClose={() => setIceOpen(false)}
        members={Array.isArray(familyOverview?.members) ? familyOverview.members : profile?.members || []}
        isDemo={familyOverview?.is_demo !== false}
      />
    </>
  );
}
