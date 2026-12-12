"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Lock, X } from "lucide-react";

const DEFAULT_PARENT_PIN = "1234";

export function ParentPinExitButton() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [pin, setPin] = useState("");
  const [error, setError] = useState(false);

  const handleDigit = (d: string) => {
    if (pin.length >= 4) return;
    const next = pin + d;
    setPin(next);
    setError(false);
    if (next.length === 4) {
      if (next === DEFAULT_PARENT_PIN) {
        setOpen(false);
        setPin("");
        router.push("/parent");
      } else {
        setError(true);
        setTimeout(() => {
          setPin("");
        }, 450);
      }
    }
  };

  return (
    <>
      {/* Tiny discreet lock icon tucked in the top-right corner */}
      <button
        onClick={() => {
          setPin("");
          setError(false);
          setOpen(true);
        }}
        data-testid="kiosk-exit-lock"
        aria-label="Parent exit lock"
        title="Parent PIN required to exit"
        className="fixed right-3 top-3 z-40 flex h-9 w-9 items-center justify-center rounded-full border border-black/10 bg-white/70 text-slate-400 backdrop-blur transition hover:bg-white hover:text-slate-700"
      >
        <Lock className="h-4 w-4" />
      </button>

      {open && (
        <div
          data-testid="parent-pin-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
        >
          <div className="w-full max-w-xs rounded-3xl border border-[#ECE7DF] bg-white p-6 text-center shadow-2xl">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[#6B7280]">
                Parent Access
              </span>
              <button
                onClick={() => setOpen(false)}
                className="rounded-full p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <h3 className="mt-2 text-lg font-bold text-[#1F2937]">Enter 4-Digit Parent PIN</h3>
            <p className="mt-1 text-xs text-[#6B7280]">Return to Family Home (Default: 1234)</p>

            {/* PIN dots */}
            <div className="my-5 flex justify-center gap-3">
              {[0, 1, 2, 3].map((i) => (
                <span
                  key={i}
                  className={`h-4 w-4 rounded-full border-2 transition ${
                    error
                      ? "border-[#DC2626] bg-[#DC2626]"
                      : i < pin.length
                      ? "border-[#2E7D5B] bg-[#2E7D5B]"
                      : "border-[#D6D0C4] bg-transparent"
                  }`}
                />
              ))}
            </div>
            {error && (
              <p className="mb-3 text-xs font-semibold text-[#DC2626]">
                Incorrect PIN — try 1234
              </p>
            )}

            {/* Keypad */}
            <div className="grid grid-cols-3 gap-2.5">
              {["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "⌫"].map((key, idx) => {
                if (key === "") return <div key={idx} />;
                return (
                  <button
                    key={key}
                    data-testid={key === "⌫" ? "pin-backspace" : `pin-digit-${key}`}
                    onClick={() =>
                      key === "⌫" ? setPin((p) => p.slice(0, -1)) : handleDigit(key)
                    }
                    className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] py-3 text-lg font-bold text-[#1F2937] transition hover:bg-[#EFECE6]"
                  >
                    {key}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
