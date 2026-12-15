"use client";

import { useState } from "react";
import { SlidersHorizontal } from "lucide-react";

interface Props {
  beforeSrc: string;
  afterSrc: string;
  piiStatus?: string;
}

export function BeforeAfterSlider({ beforeSrc, afterSrc, piiStatus }: Props) {
  const [splitPct, setSplitPct] = useState(52);

  return (
    <div className="space-y-2" data-testid="maskvault-before-after-slider">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="inline-flex items-center gap-1.5 font-bold text-[#1F2937]">
          <SlidersHorizontal className="h-3.5 w-3.5 text-[#2E7D5B]" />
          Interactive MaskVault Redaction Slider
        </span>
        <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 font-semibold text-[#2E7D5B]">
          {piiStatus || "Drag slider to inspect Before vs. PII-Blurred"}
        </span>
      </div>

      <div className="relative overflow-hidden rounded-2xl border border-[#DDD5C7] bg-[#111827] select-none">
        {/* Base Layer: After (Redacted) */}
        <img
          src={afterSrc}
          alt="PII-redacted document"
          className="block max-h-72 w-full object-contain"
        />

        {/* Clipped Top Layer: Before (Original) */}
        <div
          className="pointer-events-none absolute inset-0 overflow-hidden"
          style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)` }}
        >
          <img
            src={beforeSrc}
            alt="Original document before MaskVault"
            className="block h-full max-h-72 w-full object-contain"
          />
        </div>

        {/* Vertical Divider Line */}
        <div
          className="pointer-events-none absolute inset-y-0 w-0.5 bg-emerald-400 shadow-[0_0_10px_rgba(16,185,129,0.9)]"
          style={{ left: `${splitPct}%` }}
        />

        <span className="pointer-events-none absolute left-2.5 top-2.5 rounded-full bg-black/70 px-2.5 py-0.5 text-[10px] font-bold text-amber-200">
          Original (Before)
        </span>
        <span className="pointer-events-none absolute right-2.5 top-2.5 rounded-full bg-emerald-600/90 px-2.5 py-0.5 text-[10px] font-bold text-white">
          MaskVault Blurred (After)
        </span>
      </div>

      <div className="flex items-center gap-3 px-1">
        <span className="text-[10px] font-semibold text-[#6B7280]">Original</span>
        <input
          type="range"
          min={0}
          max={100}
          value={splitPct}
          onChange={(e) => setSplitPct(Number(e.target.value))}
          aria-label="Before and after PII redaction slider"
          className="h-1.5 flex-1 cursor-ew-resize accent-[#2E7D5B]"
        />
        <span className="text-[10px] font-semibold text-[#2E7D5B]">PII Redacted</span>
      </div>
    </div>
  );
}
