"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ChevronDown,
  Download,
  Film,
  HeartHandshake,
  HeartPulse,
  Loader2,
  LogOut,
  PhoneCall,
  QrCode,
  Settings,
  Zap,
} from "lucide-react";
import { apiGet } from "@/lib/api";
import { AuthProfile, clearAuthSession, getAuthProfile, hydrateTokenFromQuery } from "@/lib/auth";
import { resolvePersonaDisplay } from "@/lib/persona";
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
  const [moreOpen, setMoreOpen] = useState(false);
  const [exportingDossier, setExportingDossier] = useState(false);
  const [profile, setProfile] = useState<AuthProfile | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setProfile(getAuthProfile());
    hydrateTokenFromQuery().then((p) => {
      if (p) setProfile(p);
    });
  }, []);

  useEffect(() => {
    if (!moreOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [moreOpen]);

  const handleExportDossierPdf = async () => {
    setMoreOpen(false);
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
    setMoreOpen(false);
    stopAllVoice();
    clearAuthSession();
    router.push("/");
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          {/* Left: Clean Brand Identity + Family Name */}
          <Link href="/parent" className="flex items-center gap-3 text-left min-w-0">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-[#0F766E] text-white shadow-sm">
              <HeartHandshake className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-lg font-bold tracking-tight text-slate-900">KutumbOS</span>
                <span
                  data-testid="active-family-badge"
                  className="truncate rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700"
                >
                  {profile?.family_name || "Sharma Family (Kanuru)"}
                </span>
              </div>
              <p className="truncate text-xs text-slate-500">
                {(() => {
                  const p = resolvePersonaDisplay(profile || familyOverview, familyOverview?.members);
                  return p.circleSubtitle;
                })()}
              </p>
            </div>
          </Link>

          {/* Right: Compact X-Ray Toggle + [⚙ More ▾] + [🔴 Emergency ICE] */}
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setXrayMode(!xrayMode)}
              data-testid="header-xray-toggle-btn"
              title="Open Live Developer X-Ray & Inter-Agent Communication Stream"
              className={`hidden items-center gap-1 rounded-full border px-3 py-2 text-xs font-bold shadow-xs transition sm:flex ${
                xrayMode
                  ? "border-slate-900 bg-slate-900 text-cyan-300"
                  : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
              }`}
            >
              <Zap className="h-3.5 w-3.5 text-amber-500" />
              <span>X-Ray</span>
            </button>
            {/* Consolidated More Menu */}
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                onClick={() => setMoreOpen((v) => !v)}
                data-testid="header-more-btn"
                className="flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition hover:border-slate-300 hover:bg-slate-50"
              >
                {exportingDossier ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-[#0F766E]" />
                ) : (
                  <Settings className="h-3.5 w-3.5 text-slate-500" />
                )}
                <span>More</span>
                <ChevronDown className={`h-3.5 w-3.5 text-slate-400 transition ${moreOpen ? "rotate-180" : ""}`} />
              </button>

              {moreOpen && (
                <div
                  data-testid="header-more-menu"
                  className="absolute right-0 mt-2 w-64 overflow-hidden rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl"
                >
                  <button
                    type="button"
                    onClick={handleExportDossierPdf}
                    disabled={exportingDossier}
                    data-testid="export-dossier-pdf-btn"
                    className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <Download className="h-4 w-4 text-[#0F766E]" />
                    <span>Export Family Dossier (PDF)</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setMoreOpen(false);
                      setPairOpen(true);
                    }}
                    data-testid="pair-devices-btn"
                    className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-semibold text-slate-800 hover:bg-slate-50"
                  >
                    <QrCode className="h-4 w-4 text-[#0F766E]" />
                    <span>Pair Family Devices (QR)</span>
                  </button>

                  <div className="my-1 border-t border-slate-100" />
                  <div className="px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Preview Device Views
                  </div>

                  <Link
                    href="/amma"
                    onClick={() => setMoreOpen(false)}
                    data-testid="preview-amma-link"
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                  >
                    <PhoneCall className="h-4 w-4 text-[#0F766E]" />
                    <div>
                      <div>{resolvePersonaDisplay(profile || familyOverview, familyOverview?.members).elderKioskLabel}</div>
                      <div className="text-[10px] font-normal text-slate-500">/amma · Elder Voice OS</div>
                    </div>
                  </Link>

                  <Link
                    href="/aarav"
                    onClick={() => setMoreOpen(false)}
                    data-testid="preview-aarav-link"
                    className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                  >
                    <Film className="h-4 w-4 text-amber-600" />
                    <div>
                      <div>{resolvePersonaDisplay(profile || familyOverview, familyOverview?.members).childKioskLabel}</div>
                      <div className="text-[10px] font-normal text-slate-500">/aarav · Stories &amp; StudyBuddy</div>
                    </div>
                  </Link>

                  <div className="my-1 border-t border-slate-100" />

                  <button
                    type="button"
                    onClick={() => {
                      setMoreOpen(false);
                      setXrayMode(!xrayMode);
                    }}
                    data-testid="xray-toggle-btn"
                    className="flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left text-xs font-semibold text-slate-800 hover:bg-slate-50"
                  >
                    <span className="flex items-center gap-2.5">
                      <Zap className="h-4 w-4 text-amber-600" />
                      <span>Dev / Judge Mode</span>
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        xrayMode ? "bg-slate-900 text-cyan-300" : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      {xrayMode ? "ON" : "OFF"}
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={handleSignOut}
                    data-testid="sign-out-btn"
                    className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-semibold text-rose-700 hover:bg-rose-50"
                  >
                    <LogOut className="h-4 w-4" />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>

            {/* Emergency ICE — Red, Alone, Highest Visual Hierarchy */}
            <button
              type="button"
              onClick={() => setIceOpen(true)}
              data-testid="header-emergency-ice-btn"
              className="flex items-center gap-1.5 rounded-full bg-[#DC2626] px-4 py-2 text-xs font-extrabold text-white shadow-sm transition hover:bg-[#B91C1C]"
            >
              <HeartPulse className="h-4 w-4" />
              <span>Emergency ICE</span>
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
