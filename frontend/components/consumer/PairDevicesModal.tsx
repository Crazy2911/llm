"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { QRCodeSVG } from "qrcode.react";
import { Check, Copy, ExternalLink, Film, PhoneCall, QrCode, X } from "lucide-react";
import { getAuthProfile, getAuthToken, loginJudgeDemo } from "@/lib/auth";
import { resolvePersonaDisplay } from "@/lib/persona";
import { useKutumbStore } from "@/lib/store";

interface Props {
  open: boolean;
  onClose: () => void;
}

export function PairDevicesModal({ open, onClose }: Props) {
  const familyOverview = useKutumbStore((s) => s.familyOverview);
  const profile = getAuthProfile();
  const persona = resolvePersonaDisplay(profile || familyOverview, familyOverview?.members);
  const [baseUrl, setBaseUrl] = useState("http://localhost:3000");
  const [familyToken, setFamilyToken] = useState<string>("");
  const [copiedPath, setCopiedPath] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      setBaseUrl(window.location.origin);
    }
    if (!open) return;
    const existing = getAuthToken();
    if (existing) {
      setFamilyToken(existing);
    } else {
      // Auto-mint a signed family demo token so QR codes ALWAYS bypass any login wall on phones
      loginJudgeDemo()
        .then(({ token }) => setFamilyToken(token))
        .catch(() => {});
    }
  }, [open]);

  if (!open) return null;

  const cleanBase = baseUrl.replace(/\/$/, "");
  const tokenSuffix = familyToken ? `?token=${encodeURIComponent(familyToken)}` : "";
  const ammaUrl = `${cleanBase}/amma/${tokenSuffix}`;
  const aaravUrl = `${cleanBase}/aarav/${tokenSuffix}`;

  const copyLink = (url: string, key: string) => {
    navigator.clipboard?.writeText(url).catch(() => {});
    setCopiedPath(key);
    setTimeout(() => setCopiedPath(null), 1800);
  };

  return (
    <div
      data-testid="pair-devices-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
    >
      <div className="warm-card w-full max-w-2xl rounded-3xl bg-white p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-50 text-[#2E7D5B]">
              <QrCode className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-[#1F2937]">Pair Family Devices (QR Codes)</h2>
              <p className="text-xs text-[#6B7280]">
                Scan on {persona.elderName}&apos;s smartphone or {persona.childName || "family"}&apos;s tablet to launch their dedicated, PIN-locked screen.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            data-testid="close-pair-modal-btn"
            className="rounded-xl p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Editable Base URL for LAN Wi-Fi / HTTPS Amplify Stage Demo */}
        <div className="mt-4 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3">
          <label className="block text-[11px] font-semibold text-[#4B5563]">
            Pairing Base URL (replace localhost with your Wi-Fi IP or Amplify HTTPS URL to scan from a phone)
          </label>
          <input
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-[#DDD6CA] bg-white px-3 py-2 font-mono text-xs text-[#1F2937] outline-none focus:border-[#2E7D5B]"
          />
        </div>

        {/* Two Isolated Device Cards */}
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
          {/* Amma's Kiosk Device */}
          <div className="flex flex-col items-center rounded-2xl border border-[#E6DFD3] bg-[#FFFDF9] p-5 text-center">
            <div className="flex items-center gap-2 text-sm font-bold text-[#1F2937]">
              <PhoneCall className="h-4 w-4 text-[#2E7D5B]" />
              {persona.elderKioskLabel} (/amma)
            </div>
            <p className="mt-0.5 text-[11px] text-[#6B7280]">
              Zero-reading voice kiosk · EN / HI / TE
            </p>
            <div className="my-4 rounded-2xl border border-[#ECE7DF] bg-white p-3 shadow-sm">
              <QRCodeSVG value={ammaUrl} size={148} fgColor="#1F2937" bgColor="#FFFFFF" />
            </div>
            <div className="flex w-full items-center gap-2">
              <button
                onClick={() => copyLink(ammaUrl, "amma")}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#E5DFD5] bg-white py-2 text-xs font-semibold text-[#374151] hover:bg-[#F5F2EC]"
              >
                {copiedPath === "amma" ? <Check className="h-3.5 w-3.5 text-[#2E7D5B]" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedPath === "amma" ? "Copied!" : "Copy Link"}
              </button>
              <Link
                href="/amma"
                onClick={onClose}
                data-testid="pair-open-amma-link"
                className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#2E7D5B] py-2 text-xs font-semibold text-white hover:bg-[#24664A]"
              >
                Open <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          {/* Aarav's Kiosk Device */}
          <div className="flex flex-col items-center rounded-2xl border border-[#E6DFD3] bg-[#FFFDF9] p-5 text-center">
            <div className="flex items-center gap-2 text-sm font-bold text-[#1F2937]">
              <Film className="h-4 w-4 text-[#D97706]" />
              {persona.childKioskLabel} (/aarav)
            </div>
            <p className="mt-0.5 text-[11px] text-[#6B7280]">
              Child-safe picture cinema &amp; KidsFit
            </p>
            <div className="my-4 rounded-2xl border border-[#ECE7DF] bg-white p-3 shadow-sm">
              <QRCodeSVG value={aaravUrl} size={148} fgColor="#1F2937" bgColor="#FFFFFF" />
            </div>
            <div className="flex w-full items-center gap-2">
              <button
                onClick={() => copyLink(aaravUrl, "aarav")}
                className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#E5DFD5] bg-white py-2 text-xs font-semibold text-[#374151] hover:bg-[#F5F2EC]"
              >
                {copiedPath === "aarav" ? <Check className="h-3.5 w-3.5 text-[#2E7D5B]" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedPath === "aarav" ? "Copied!" : "Copy Link"}
              </button>
              <Link
                href="/aarav"
                onClick={onClose}
                data-testid="pair-open-aarav-link"
                className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#D97706] py-2 text-xs font-semibold text-white hover:bg-[#B45309]"
              >
                Open <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </div>

        <p className="mt-4 text-center text-[11px] text-[#6B7280]">
          Both family devices are locked cleanly with zero parent controls. Tap the corner lock icon and enter Parent PIN <strong className="text-[#1F2937]">1234</strong> to return here.
        </p>
      </div>
    </div>
  );
}
