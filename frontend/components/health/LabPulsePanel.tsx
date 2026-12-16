"use client";

import { useEffect, useState } from "react";
import { Activity, FileText, Loader2, TrendingUp, Upload } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiGet, apiPostForm, mediaUrl } from "@/lib/api";
import { GroundedAnswer } from "@/components/rag/GroundedAnswer";

interface MemberOption {
  id: string;
  name: string;
  role?: string;
}

interface Props {
  memberId: string;
  memberName: string;
  members?: MemberOption[];
}

export function LabPulsePanel({ memberId, memberName, members = [] }: Props) {
  const [selectedMemberId, setSelectedMemberId] = useState<string>(memberId);
  const [trends, setTrends] = useState<any>(null);
  const [selectedTest, setSelectedTest] = useState<string>("HbA1c");
  const [busy, setBusy] = useState(false);
  const [uploadResult, setUploadResult] = useState<any>(null);

  useEffect(() => {
    setSelectedMemberId(memberId);
  }, [memberId]);

  const activeMember = members.find((m) => m.id === selectedMemberId);
  const activeMemberName = activeMember?.name || memberName;

  const loadTrends = () => {
    apiGet<any>(`/api/labs/trends/${selectedMemberId}`)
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
  }, [selectedMemberId]);

  const handleUploadLab = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("member_id", selectedMemberId);
      const res = await apiPostForm<any>("/api/labs/upload", fd);
      setUploadResult(res);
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
            <h2 className="text-lg font-bold text-[#1F2937]">LabPulse Biomarker Trends — {activeMemberName}</h2>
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
            href={mediaUrl(`/api/labs/doctor-brief/${selectedMemberId}`)}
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

      {members.length > 1 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-semibold text-[#6B7280] mr-1">Viewing labs for:</span>
          {members.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => {
                setSelectedMemberId(m.id);
                setUploadResult(null);
              }}
              className={`rounded-full px-3 py-1 text-xs font-bold transition ${
                selectedMemberId === m.id
                  ? "bg-[#2E7D5B] text-white"
                  : "border border-[#E7E0D6] bg-[#FAF8F5] text-[#4B5563] hover:border-[#2E7D5B]"
              }`}
            >
              {m.name}
            </button>
          ))}
        </div>
      )}

      {uploadResult?.error && (
        <div
          data-testid="lab-upload-error"
          className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-semibold text-rose-900"
        >
          {uploadResult.error}
        </div>
      )}

      {uploadResult?.patient_mismatch_warning && (
        <div
          data-testid="lab-patient-mismatch-warning"
          className="rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-950"
        >
          ⚠️ {uploadResult.patient_mismatch_warning}
        </div>
      )}

      {uploadResult?.current_upload?.biomarkers?.length > 0 && (
        <div
          data-testid="lab-current-upload-card"
          className="rounded-2xl border border-teal-200 bg-teal-50/40 p-4 text-xs space-y-2"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-slate-900">
              Current Upload: {uploadResult.current_upload.doc_name}
              {uploadResult.current_upload.patient_name
                ? ` · Patient: ${uploadResult.current_upload.patient_name}`
                : ""}
            </span>
            {uploadResult.current_upload.report_date && (
              <span className="font-mono text-[11px] text-slate-500">
                Date: {uploadResult.current_upload.report_date}
              </span>
            )}
          </div>
          {(uploadResult.patient_mismatch_warning ||
            (trends?.series || []).some((s: any) => (s.points || []).length > 1)) && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {uploadResult.current_upload.biomarkers.map((b: any, i: number) => (
                <div
                  key={`${b.test_name}-${i}`}
                  className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-3 py-2"
                >
                  <div>
                    <div className="font-bold text-slate-900">{b.test_name}</div>
                    {b.reference_range && (
                      <div className="text-[10px] text-slate-500">Ref: {b.reference_range}</div>
                    )}
                  </div>
                  <div className="text-right">
                    <div className="font-mono font-extrabold text-[#0F766E]">
                      {b.result_value ?? b.value} {b.unit}
                    </div>
                    <div className="text-[10px] font-bold uppercase text-slate-500">{b.status}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {!trends || (trends.series || []).length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-6 text-center text-xs text-[#6B7280]">
          No lab reports uploaded yet for {activeMemberName}. Upload any blood/pathology PDF to plot chronological biomarker trends.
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
