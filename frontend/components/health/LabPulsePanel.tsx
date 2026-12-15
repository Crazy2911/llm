"use client";

import { useEffect, useState } from "react";
import { Activity, FileText, Loader2, TrendingUp, Upload } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiGet, apiPostForm, mediaUrl } from "@/lib/api";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

interface Props {
  memberId: string;
  memberName: string;
}

export function LabPulsePanel({ memberId, memberName }: Props) {
  const [trends, setTrends] = useState<any>(null);
  const [selectedTest, setSelectedTest] = useState<string>("HbA1c");
  const [busy, setBusy] = useState(false);

  const loadTrends = () => {
    apiGet<any>(`/api/labs/trends/${memberId}`)
      .then((res) => {
        setTrends(res);
        if (res.series?.length && !res.series.some((s: any) => s.test_name === selectedTest)) {
          setSelectedTest(res.series[0].test_name);
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadTrends();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [memberId]);

  const handleUploadLab = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("member_id", memberId);
      const res = await apiPostForm<any>("/api/labs/upload", fd);
      if (res.trends) setTrends(res.trends);
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  const activeSeries = (trends?.series || []).find((s: any) => s.test_name === selectedTest) || trends?.series?.[0];

  return (
    <section
      data-testid="labpulse-panel"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-sky-50 text-sky-700">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-[#1F2937]">LabPulse Biomarker Trends — {memberName}</h2>
            <p className="text-xs text-[#6B7280]">
              Longitudinal lab tracking grounded in ICMR reference ranges + 1-Page Pre-Doctor Visit Brief PDF
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#2E7D5B]/35 bg-emerald-50 px-3.5 py-2 text-xs font-bold text-[#2E7D5B] hover:bg-emerald-100">
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
            Upload Lab PDF / Photo
            <input type="file" accept=".pdf,image/*" onChange={handleUploadLab} className="hidden" disabled={busy} />
          </label>
          <a
            href={mediaUrl(`/api/labs/doctor-brief/${memberId}`)}
            target="_blank"
            rel="noreferrer"
            data-testid="download-doctor-brief-pdf"
            className="inline-flex items-center gap-1.5 rounded-full bg-[#2E7D5B] px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-[#24664A]"
          >
            <FileText className="h-3.5 w-3.5" />
            1-Page Pre-Doctor Brief (PDF)
          </a>
        </div>
      </div>

      {!trends || (trends.series || []).length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-6 text-center text-xs text-[#6B7280]">
          No lab reports uploaded yet for {memberName}. Upload any blood/pathology PDF to plot chronological biomarker trends.
        </div>
      ) : (
        <>
          {/* Biomarker Selector Pills */}
          <div className="flex flex-wrap gap-2">
            {trends.series.map((s: any) => (
              <button
                key={s.test_name}
                type="button"
                onClick={() => setSelectedTest(s.test_name)}
                className={`rounded-2xl border px-3.5 py-2 text-left text-xs transition ${
                  activeSeries?.test_name === s.test_name
                    ? "border-[#2E7D5B] bg-emerald-50/80 shadow-sm"
                    : "border-[#E7E0D6] bg-[#FAF8F5] hover:border-[#2E7D5B]/40"
                }`}
              >
                <div className="font-bold text-[#1F2937]">{s.test_name}</div>
                <div className="mt-0.5 flex items-center gap-1.5">
                  <span className="font-mono font-extrabold text-[#2E7D5B]">
                    {s.latest_value} {s.unit}
                  </span>
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[9px] font-bold uppercase ${
                      s.status === "high" || s.status === "low"
                        ? "bg-rose-100 text-[#991B1B]"
                        : s.status === "borderline"
                        ? "bg-amber-100 text-[#92400E]"
                        : "bg-emerald-100 text-[#166534]"
                    }`}
                  >
                    {s.status}
                  </span>
                </div>
              </button>
            ))}
          </div>

          {/* Recharts Chronological Line Chart */}
          {activeSeries && (
            <div className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-bold text-[#1F2937]">
                  <TrendingUp className="h-4 w-4 text-[#2E7D5B]" />
                  {activeSeries.test_name} ({activeSeries.unit}) — {activeSeries.direction} ({activeSeries.delta >= 0 ? "+" : ""}
                  {activeSeries.delta})
                </span>
                <span className="text-[#6B7280]">{activeSeries.points.length} reading(s)</span>
              </div>
              <div className="h-48 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={activeSeries.points}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#6B7280" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#6B7280" }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="value"
                      stroke="#2E7D5B"
                      strokeWidth={3}
                      dot={{ r: 5, fill: "#2E7D5B" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {trends.rag_grounding && (
            <GroundedAnswer data={trends.rag_grounding} title="ICMR Lab Reference Interpretation" />
          )}
        </>
      )}
    </section>
  );
}
