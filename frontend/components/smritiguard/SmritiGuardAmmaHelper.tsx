"use client";

import { useEffect, useState } from "react";
import { HeartHandshake, Loader2, Volume2 } from "lucide-react";
import { apiGet, apiPost, mediaUrl } from "@/lib/api";
import { playManagedAudio, speakBrowserText, stopAllVoice } from "@/lib/tts";

interface MemoryCard {
  id: string;
  category: string;
  title: string;
  subtitle: string;
  question: string;
  emoji: string;
}

interface Props {
  language: "en-IN" | "hi-IN" | "te-IN";
  onSpokenUpdate?: (text: string) => void;
}

export function SmritiGuardAmmaHelper({ language, onSpokenUpdate }: Props) {
  const [cards, setCards] = useState<MemoryCard[]>([]);
  const [askingId, setAskingId] = useState<string | null>(null);
  const [reassurance, setReassurance] = useState<{
    text: string;
    citation: string;
  } | null>(null);

  useEffect(() => {
    apiGet<{ cards: MemoryCard[] }>("/api/smritiguard/cards")
      .then((res) => setCards(res.cards || []))
      .catch(() => setCards([]));
  }, []);

  const askCard = async (card: MemoryCard) => {
    stopAllVoice();
    setAskingId(card.id);
    try {
      const res = await apiPost<{
        spoken_response: string;
        audio_url?: string | null;
        citation_label?: string;
      }>("/api/smritiguard/ask", {
        question: card.question,
        language,
      });
      const text = res.spoken_response || card.subtitle;
      setReassurance({
        text,
        citation: res.citation_label || "[Family Memory Profile]",
      });
      onSpokenUpdate?.(text);
      if (res.audio_url) {
        playManagedAudio(mediaUrl(res.audio_url), text, language);
      } else {
        speakBrowserText(text, language);
      }
    } catch {
      const fallback = `${card.title}: ${card.subtitle}`;
      setReassurance({ text: fallback, citation: "[Family Memory Profile]" });
      speakBrowserText(fallback, language);
    } finally {
      setAskingId(null);
    }
  };

  if (cards.length === 0) return null;

  return (
    <section
      data-testid="smritiguard-amma-helper"
      onClick={(e) => e.stopPropagation()}
      className="rounded-3xl border-2 border-[#7C3AED]/25 bg-white p-5 shadow-md space-y-4"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-violet-100 text-violet-800">
            <HeartHandshake className="h-6 w-6" />
          </div>
          <div>
            <h2 className="text-lg font-black text-[#111827]">
              {language === "te-IN"
                ? "ఎవరు / ఎక్కడ / తర్వాత ఏమిటి?"
                : language === "hi-IN"
                ? "कौन / कहाँ / आगे क्या?"
                : "Who · Where · What Next?"}
            </h2>
            <p className="text-xs font-semibold text-[#4B5563]">
              Tap any calm family card to hear gentle reassurance
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {cards.map((card) => {
          const busy = askingId === card.id;
          return (
            <button
              key={card.id}
              type="button"
              disabled={busy}
              data-testid={`smriti-card-${card.id}`}
              onClick={() => askCard(card)}
              className="flex items-start gap-3 rounded-2xl border-2 border-violet-200 bg-[#FAF7FF] p-4 text-left transition hover:border-violet-500 active:scale-[0.98]"
            >
              <span className="text-3xl leading-none" aria-hidden>
                {card.emoji}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-1">
                  <span className="rounded-full bg-violet-200/80 px-2 py-0.5 text-[10px] font-black uppercase text-violet-900">
                    {card.category}
                  </span>
                  {busy ? (
                    <Loader2 className="h-4 w-4 animate-spin text-violet-700" />
                  ) : (
                    <Volume2 className="h-4 w-4 text-violet-700" />
                  )}
                </div>
                <div className="mt-1 text-base font-black text-[#111827]">{card.title}</div>
                <div className="mt-0.5 text-xs font-medium text-[#4B5563]">{card.subtitle}</div>
              </div>
            </button>
          );
        })}
      </div>

      {reassurance && (
        <div
          data-testid="smriti-amma-reassurance"
          className="rounded-2xl border-2 border-emerald-200 bg-emerald-50 p-4 text-base font-bold text-[#14532D]"
        >
          <p>{reassurance.text}</p>
          <div className="mt-1.5 text-[11px] font-extrabold text-emerald-800">
            Verified from {reassurance.citation}
          </div>
        </div>
      )}
    </section>
  );
}
