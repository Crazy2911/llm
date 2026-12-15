"use client";

import { useState } from "react";
import {
  BookOpenCheck,
  CheckCircle2,
  GraduationCap,
  HelpCircle,
  Loader2,
  Send,
  Sparkles,
  Upload,
  XCircle,
} from "lucide-react";
import { apiPost, apiPostForm } from "@/lib/api";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";

interface QuizQuestion {
  question: string;
  options: string[];
  answer_index: number;
  explanation: string;
  citation: string;
}

export function StudyBuddyTab() {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [answerRag, setAnswerRag] = useState<GroundedRAGPayload | null>(null);

  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");

  const [quizLoading, setQuizLoading] = useState(false);
  const [quizQuestions, setQuizQuestions] = useState<QuizQuestion[]>([]);
  const [selectedAnswers, setSelectedAnswers] = useState<Record<number, number>>({});

  const askHomework = async (qOverride?: string) => {
    const q = (qOverride ?? question).trim();
    if (!q || asking) return;
    setAsking(true);
    try {
      const res = await apiPost<GroundedRAGPayload>("/api/studybuddy/ask", { question: q });
      setAnswerRag(res);
    } catch {
      setAnswerRag(null);
    } finally {
      setAsking(false);
    }
  };

  const handleUploadTextbook = async (file: File) => {
    setUploading(true);
    setUploadStatus("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiPostForm<{ doc_name: string; chunks_indexed: number; pages_parsed: number }>(
        "/api/studybuddy/upload",
        fd
      );
      setUploadStatus(`Uploaded "${res.doc_name}" (${res.pages_parsed} pages, ${res.chunks_indexed} chunks indexed)!`);
    } catch {
      setUploadStatus("Could not upload textbook right now.");
    } finally {
      setUploading(false);
    }
  };

  const generateQuiz = async () => {
    setQuizLoading(true);
    setSelectedAnswers({});
    try {
      const res = await apiPost<{ questions: QuizQuestion[] }>("/api/studybuddy/quiz", {
        topic: "Water Cycle, Plants, Balanced Diet, and Solar System",
      });
      setQuizQuestions(res.questions || []);
    } catch {
      setQuizQuestions([]);
    } finally {
      setQuizLoading(false);
    }
  };

  const score = quizQuestions.reduce((acc, q, idx) => {
    return acc + (selectedAnswers[idx] === q.answer_index ? 1 : 0);
  }, 0);

  return (
    <div data-testid="studybuddy-tab" className="space-y-6">
      {/* Textbook Upload + Quick NCERT Questions */}
      <section className="warm-card rounded-3xl border border-[#D1E7DD] bg-white p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-100 text-[#2E7D5B]">
              <GraduationCap className="h-7 w-7" />
            </div>
            <div>
              <h2 className="text-xl font-black text-[#1F2937]">StudyBuddy Textbook Tutor</h2>
              <p className="text-xs font-medium text-[#57534E]">
                Answers ONLY from your NCERT &amp; uploaded school chapters — never guesses off-syllabus!
              </p>
            </div>
          </div>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-2xl bg-[#2E7D5B] px-4 py-2.5 text-xs font-extrabold text-white shadow-sm hover:bg-[#24664A]">
            {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            Upload School Chapter (PDF)
            <input
              type="file"
              accept=".pdf,image/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleUploadTextbook(f);
                e.target.value = "";
              }}
            />
          </label>
        </div>

        {uploadStatus && (
          <div className="rounded-2xl bg-emerald-50 px-3.5 py-2 text-xs font-bold text-[#2E7D5B]">
            {uploadStatus}
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          {[
            "How does the Water Cycle make clouds and rain?",
            "What is chlorophyll and how do plants make food?",
            "Why is Earth called the Blue Planet?",
            "What is the stock price of Infosys today?",
          ].map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => {
                setQuestion(prompt);
                askHomework(prompt);
              }}
              className="rounded-full border border-[#E7E0D6] bg-[#FAF8F5] px-3.5 py-1.5 text-xs font-bold text-[#374151] hover:border-[#2E7D5B] hover:bg-emerald-50"
            >
              {prompt}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            askHomework();
          }}
          className="flex gap-2"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a homework question from your textbook..."
            data-testid="studybuddy-question-input"
            className="flex-1 rounded-2xl border-2 border-[#E7E0D6] bg-[#FAF8F5] px-4 py-3 text-sm font-medium text-[#1F2937] outline-none focus:border-[#2E7D5B] focus:bg-white"
          />
          <button
            type="submit"
            disabled={asking || !question.trim()}
            data-testid="studybuddy-ask-btn"
            className="inline-flex items-center gap-1.5 rounded-2xl bg-[#2E7D5B] px-5 py-3 text-sm font-black text-white hover:bg-[#24664A] disabled:opacity-50"
          >
            {asking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            Ask Tutor
          </button>
        </form>

        <GroundedAnswer
          data={answerRag}
          loading={asking}
          streamingLabel="Checking NCERT textbook pages..."
          title="Textbook-Cited Homework Answer"
        />
      </section>

      {/* Interactive 5-Question Cited Quiz */}
      <section className="warm-card rounded-3xl border border-[#F3E2B8] bg-white p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <BookOpenCheck className="h-6 w-6 text-[#D97706]" />
            <div>
              <h3 className="text-lg font-black text-[#1F2937]">5-Question Textbook Quiz</h3>
              <p className="text-xs text-[#57534E]">
                Every question &amp; explanation cites the exact NCERT chapter and page!
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={quizLoading}
            onClick={generateQuiz}
            data-testid="studybuddy-quiz-btn"
            className="inline-flex items-center gap-2 rounded-2xl bg-[#D97706] px-5 py-2.5 text-xs font-black text-white shadow-sm hover:bg-[#B45309] disabled:opacity-50"
          >
            {quizLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {quizQuestions.length ? "New 5-Question Quiz" : "Start 5-Question Quiz"}
          </button>
        </div>

        {quizQuestions.length > 0 && (
          <div className="space-y-4" data-testid="studybuddy-quiz-list">
            <div className="flex items-center justify-between rounded-2xl bg-[#FFFBEB] px-4 py-2.5 text-xs font-bold text-[#92400E]">
              <span>Answered: {Object.keys(selectedAnswers).length} / {quizQuestions.length}</span>
              <span>Score: {score} / {quizQuestions.length} ⭐</span>
            </div>

            {quizQuestions.map((q, idx) => {
              const picked = selectedAnswers[idx];
              const isAnswered = picked !== undefined;
              const isCorrect = picked === q.answer_index;

              return (
                <div
                  key={idx}
                  className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4 space-y-2.5"
                >
                  <div className="flex items-start gap-2 text-sm font-extrabold text-[#1F2937]">
                    <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" />
                    <span>
                      Q{idx + 1}. {q.question}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {q.options.map((opt, optIdx) => {
                      const chosen = picked === optIdx;
                      const rightOpt = optIdx === q.answer_index;
                      let cls = "border-[#E7E0D6] bg-white text-[#1F2937] hover:border-[#2E7D5B]";
                      if (isAnswered) {
                        if (rightOpt) cls = "border-[#2E7D5B] bg-emerald-50 text-[#14532D] font-bold";
                        else if (chosen) cls = "border-[#DC2626] bg-rose-50 text-[#991B1B]";
                      }
                      return (
                        <button
                          key={optIdx}
                          type="button"
                          onClick={() =>
                            setSelectedAnswers((prev) => ({ ...prev, [idx]: optIdx }))
                          }
                          className={`flex items-center justify-between rounded-xl border-2 px-3.5 py-2.5 text-left text-xs font-semibold transition ${cls}`}
                        >
                          <span>{opt}</span>
                          {isAnswered && rightOpt && <CheckCircle2 className="h-4 w-4 text-[#2E7D5B]" />}
                          {isAnswered && chosen && !rightOpt && <XCircle className="h-4 w-4 text-[#DC2626]" />}
                        </button>
                      );
                    })}
                  </div>

                  {isAnswered && (
                    <div className="rounded-xl bg-white px-3 py-2 text-xs text-[#374151] border border-[#ECE7DF]">
                      <strong className={isCorrect ? "text-[#2E7D5B]" : "text-[#D97706]"}>
                        {isCorrect ? "Awesome!" : "Good try!"}
                      </strong>{" "}
                      {q.explanation}{" "}
                      <span className="font-bold text-[#2E7D5B]">{q.citation}</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
