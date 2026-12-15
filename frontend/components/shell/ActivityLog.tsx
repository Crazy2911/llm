"use client";

import { useEffect, useRef, useState } from "react";
import { Filter, Terminal } from "lucide-react";
import { useKutumbStore } from "@/lib/store";

const SEV_STYLES: Record<string, string> = {
  RED: "border-l-rose-500 bg-rose-950/35",
  AMBER: "border-l-amber-400 bg-amber-950/30",
  GREEN: "border-l-teal-400 bg-teal-950/25",
  INFO: "border-l-slate-500 bg-slate-900/70",
};

function toolBadgeClass(tool: string): string {
  const low = tool.toLowerCase();
  if (low.includes("guardrail")) return "bg-teal-500/20 text-teal-200 border-teal-400/40";
  if (low.includes("rerank") || low.includes("crag") || low.includes("vector") || low.includes("qdrant"))
    return "bg-violet-500/20 text-violet-200 border-violet-400/40";
  if (low.includes("mcp:")) return "bg-sky-500/20 text-sky-200 border-sky-400/40";
  if (low.includes("presidio")) return "bg-emerald-500/20 text-emerald-200 border-emerald-500/40";
  if (low.includes("openfda")) return "bg-rose-500/20 text-rose-200 border-rose-500/40";
  if (low.includes("open-meteo") || low.includes("gdacs"))
    return "bg-cyan-500/20 text-cyan-200 border-cyan-500/40";
  return "bg-slate-700/60 text-slate-200 border-slate-600";
}

export function ActivityLog() {
  const events = useKutumbStore((s) => s.events);
  const [filterAgent, setFilterAgent] = useState<string>("ALL");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const agents = ["ALL", ...Array.from(new Set(events.map((e) => e.agent_name)))];
  const visible =
    filterAgent === "ALL" ? events : events.filter((e) => e.agent_name === filterAgent);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [visible.length]);

  return (
    <aside
      data-testid="activity-log"
      className="sticky top-[76px] flex h-[calc(100vh-100px)] flex-col overflow-hidden rounded-2xl border border-slate-700/80 bg-[#0F172A] shadow-lg"
    >
      <div className="flex items-center justify-between border-b border-slate-700/80 bg-slate-900/90 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-teal-500/15 text-teal-300">
            <Terminal className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-white">
              Live Agent Trace Log
            </h2>
            <p className="text-[11px] text-slate-400">
              {events.length} structured tool span{events.length === 1 ? "" : "s"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <Filter className="h-3.5 w-3.5 text-slate-400" />
          <select
            value={filterAgent}
            onChange={(e) => setFilterAgent(e.target.value)}
            className="rounded-lg border border-slate-600 bg-slate-800 px-2 py-1 text-xs font-medium text-slate-100 outline-none"
          >
            {agents.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3.5 text-xs">
        {visible.length === 0 ? (
          <div className="rounded-xl border border-slate-700/70 bg-slate-900/60 p-5 text-center text-xs text-slate-400">
            Waiting for live agent telemetry — click any demo trigger above to watch multi-agent spans fire.
          </div>
        ) : (
          visible.map((evt) => {
            const ts = evt.timestamp ? evt.timestamp.slice(11, 19) : "";
            return (
              <div
                key={evt.id}
                className={`rounded-xl border border-slate-700/70 border-l-4 p-3 transition ${
                  SEV_STYLES[evt.severity] || SEV_STYLES.INFO
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-white">{evt.agent_name}</span>
                  <span className="font-mono text-[11px] text-slate-400">{ts}</span>
                </div>

                <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                  <span
                    className={`inline-block rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold ${toolBadgeClass(
                      evt.tool_used
                    )}`}
                  >
                    {evt.tool_used}
                  </span>
                  {evt.severity === "RED" && (
                    <span className="rounded-md bg-rose-600 px-2 py-0.5 text-[10px] font-extrabold text-white">
                      RED ALERT
                    </span>
                  )}
                </div>

                <p className="mt-2 text-xs leading-relaxed text-slate-200">{evt.detail}</p>

                {(evt.trace_id || evt.model_tier || (typeof evt.latency_ms === "number" && evt.latency_ms > 0)) && (
                  <div className="mt-2 flex flex-wrap items-center gap-2.5 border-t border-slate-700/60 pt-1.5 font-mono text-[11px] text-slate-400">
                    {typeof evt.latency_ms === "number" && evt.latency_ms > 0 && (
                      <span className="text-teal-300">{evt.latency_ms.toFixed(0)}ms</span>
                    )}
                    {evt.model_tier && (
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300">
                        {evt.model_tier}
                      </span>
                    )}
                    {evt.trace_id && <span className="text-slate-500">#{evt.trace_id.slice(0, 8)}</span>}
                  </div>
                )}
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>
    </aside>
  );
}
