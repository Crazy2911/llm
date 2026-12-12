"use client";

import { Brain, FileDown, Sparkles } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { mediaUrl } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";

export function CognitiveChart() {
  const kathaHistory = useKutumbStore((s) => s.kathaHistory);
  const selectedMonth = useKutumbStore((s) => s.selectedMonth);
  const setSelectedMonth = useKutumbStore((s) => s.setSelectedMonth);
  const triggerDomino = useKutumbStore((s) => s.triggerDomino);
  const runningDomino = useKutumbStore((s) => s.runningDomino);

  const assessments = kathaHistory.assessments || [];
  const forecastPoints = kathaHistory.forecast?.points || [];
  const hasMonth6 = assessments.some((a) => Number(a.month) >= 6);

  const observedData = assessments
    .filter((a) => Number(a.month) <= selectedMonth)
    .map((a) => ({
      label: `M${a.month}`,
      month: a.month,
      z: Number(a.z_composite || 0),
      pauseRatio: Number(((a.metrics?.pause_to_speech_ratio || 0) * 10).toFixed(2)),
      rqa: Number(((a.metrics?.rqa_recurrence_rate || 0) * 10).toFixed(2)),
      z_forecast: null as number | null,
      upper_95: null as number | null,
      lower_95: null as number | null,
      title: a.title,
    }));

  const projData = forecastPoints.map((fp: any) => ({
    label: fp.label,
    month: fp.month,
    z: null as number | null,
    pauseRatio: null as number | null,
    rqa: null as number | null,
    z_forecast: Number(fp.z_forecast),
    upper_95: Number(fp.upper_95),
    lower_95: Number(fp.lower_95),
    title: "6-Month Trajectory Forecast",
  }));

  const chartData = [...observedData, ...projData];

  const latestVisible = assessments
    .filter((a) => Number(a.month) <= selectedMonth)
    .slice(-1)[0];

  const handleMonthChange = (m: number) => {
    setSelectedMonth(m);
    if (m === 6 && !hasMonth6 && runningDomino === null) {
      triggerDomino(2);
    }
  };

  return (
    <div className="glass-card rounded-2xl p-4" data-testid="cognitive-chart-card">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-violet-400" />
          <div>
            <h2 className="text-sm font-bold text-white">
              KathaPulse Cognitive Biomarkers + 6-Month Trajectory Forecast ({kathaHistory.forecast?.engine || "Chronos / Holt-Winters"})
            </h2>
            <p className="text-[11px] text-amber-300/90">{kathaHistory.disclaimer}</p>
          </div>
        </div>
        <a
          href={mediaUrl("/api/kathapulse/brief.pdf")}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-1.5 rounded-lg border border-violet-400/40 bg-violet-500/20 px-3 py-1.5 text-xs font-semibold text-violet-200 hover:bg-violet-500/30"
        >
          <FileDown className="h-3.5 w-3.5" />
          Neurologist Brief PDF
        </a>
      </div>

      {/* Longitudinal Scrubber Slider */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 px-3.5 py-2.5">
        <div className="flex min-w-[220px] flex-1 items-center gap-3">
          <span className="whitespace-nowrap text-xs font-semibold text-slate-300">
            Timeline Scrubber: <strong className="text-cyan-300">Month 1 → Month {selectedMonth}</strong> + 6-Mo Projection
          </span>
          <input
            type="range"
            min={1}
            max={6}
            step={1}
            value={selectedMonth}
            onChange={(e) => handleMonthChange(Number(e.target.value))}
            className="w-full accent-violet-500"
            data-testid="month-scrubber"
          />
        </div>
        {!hasMonth6 && (
          <button
            onClick={() => handleMonthChange(6)}
            disabled={runningDomino !== null}
            className="flex items-center gap-1 rounded-lg bg-violet-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Trigger Month 6 Cliff
          </button>
        )}
      </div>

      <div className="h-[230px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
            <defs>
              <linearGradient id="zFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#a855f7" stopOpacity={0.42} />
                <stop offset="95%" stopColor="#a855f7" stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="projBand" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.25} />
                <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.03} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
            <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 10 }} />
            <YAxis tick={{ fill: "#94a3b8", fontSize: 10 }} domain={[-0.6, "auto"]} />
            <Tooltip
              contentStyle={{
                backgroundColor: "#0f172a",
                borderColor: "#334155",
                borderRadius: 10,
                fontSize: 11,
              }}
            />
            <ReferenceLine
              y={2.2}
              stroke="#ef4444"
              strokeDasharray="4 4"
              label={{ value: "Acute Cliff (2.2σ)", fill: "#fca5a5", fontSize: 10, position: "insideTopRight" }}
            />
            <Area
              type="monotone"
              dataKey="z"
              name="Observed Z-Score (σ)"
              stroke="#a855f7"
              strokeWidth={2.5}
              fill="url(#zFill)"
              connectNulls
            />
            <Area
              type="monotone"
              dataKey="upper_95"
              name="95% Upper Confidence Band"
              stroke="#22d3ee"
              strokeDasharray="2 3"
              strokeWidth={1}
              fill="url(#projBand)"
              connectNulls
            />
            <Line
              type="monotone"
              dataKey="z_forecast"
              name="6-Mo Forecast (Chronos/HW)"
              stroke="#22d3ee"
              strokeDasharray="5 4"
              strokeWidth={2.5}
              dot={{ r: 3 }}
              connectNulls
            />
            <Line
              type="monotone"
              dataKey="lower_95"
              name="95% Lower Confidence Band"
              stroke="#0ea5e9"
              strokeDasharray="2 3"
              strokeWidth={1}
              dot={false}
              connectNulls
            />
            <Line
              type="monotone"
              dataKey="rqa"
              name="RQA Recurrence (×10)"
              stroke="#f59e0b"
              strokeWidth={1.8}
              dot={{ r: 2.5 }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {latestVisible && (
        <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-5">
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2">
            <div className="text-[10px] text-slate-400">Z-Composite</div>
            <div
              className={`text-sm font-bold ${
                latestVisible.z_composite > 2.2 ? "text-rose-400" : "text-violet-300"
              }`}
            >
              {Number(latestVisible.z_composite).toFixed(2)}σ
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2">
            <div className="text-[10px] text-slate-400">Pause Ratio</div>
            <div className="text-sm font-bold text-cyan-300">
              {Number(latestVisible.metrics?.pause_to_speech_ratio || 0).toFixed(2)}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2">
            <div className="text-[10px] text-slate-400">Pre-Noun Latency</div>
            <div className="text-sm font-bold text-sky-300">
              {Number(latestVisible.metrics?.mean_pre_noun_latency || 0).toFixed(2)}s
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2">
            <div className="text-[10px] text-slate-400">MATTR Diversity</div>
            <div className="text-sm font-bold text-emerald-300">
              {Number(latestVisible.metrics?.mattr || 0).toFixed(2)}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2">
            <div className="text-[10px] text-slate-400">RQA Recurrence</div>
            <div className="text-sm font-bold text-amber-300">
              {Number(latestVisible.metrics?.rqa_recurrence_rate || 0).toFixed(3)}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
