"use client";

import { useEffect, useRef, useState } from "react";
import { Terminal, Filter } from "lucide-react";
import { useKutumbStore } from "@/lib/store";

const SEV_STYLES: Record<string, string> = {
  RED: "border-l-rose-500 bg-rose-500/10 text-rose-200",
  AMBER: "border-l-amber-400 bg-amber-500/10 text-amber-100",
  GREEN: "border-l-emerald-400 bg-emerald-500/10 text-emerald-100",
  INFO: "border-l-cyan-400 bg-slate-800/60 text-slate-200",
};

function toolBadgeClass(tool: string): string {
  const low = tool.toLowerCase();
  if (low.includes("guardrail")) return "bg-emerald-500/20 text-emerald-200 border-emerald-400/50";
  if (low.includes("rerank") || low.includes("crag") || low.includes("vector") || low.includes("titan"))
    return "bg-fuchsia-500/20 text-fuchsia-200 border-fuchsia-400/40";
  if (low.includes("mcp:")) return "bg-sky-500/20 text-sky-200 border-sky-400/40";
  if (low.includes("aws") || low.includes("bedrock")) return "bg-amber-500/20 text-amber-300 border-amber-500/40";
  if (low.includes("presidio")) return "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";
  if (low.includes("openfda")) return "bg-rose-500/20 text-rose-300 border-rose-500/40";
  if (low.includes("open-meteo") || low.includes("gdacs"))
    return "bg-cyan-500/20 text-cyan-300 border-cyan-500/40";
  if (low.includes("mediapipe")) return "bg-violet-500/20 text-violet-300 border-violet-500/40";
  return "bg-indigo-500/20 text-indigo-300 border-indigo-500/40";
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
      className="glass-card flex h-[calc(100vh-100px)] sticky top-[76px] flex-col rounded-2xl overflow-hidden"
    >
      <div className="flex items-center justify-between border-b border-slate-800 px-3.5 py-2.5">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-emerald-400" />
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-white">
              Live Agent-to-Agent Conversation Stream
            </h2>
            <p className="text-[10px] text-slate-400">
              Real-time Strands / LangGraph handoffs &amp; tool spans ({events.length} events)
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <Filter className="h-3 w-3 text-slate-400" />
          <select
            value={filterAgent}
            onChange={(e) => setFilterAgent(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-900 px-1.5 py-1 text-[10px] text-slate-200 outline-none"
          >
            {agents.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto p-3 font-mono text-[11px]">
        {visible.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-center text-slate-400">
            Waiting for live agent telemetry... Click any Domino Demo button to watch all 8 engines fire!
          </div>
        ) : (
          visible.map((evt) => {
            const ts = evt.timestamp ? evt.timestamp.slice(11, 19) : "";
            return (
              <div
                key={evt.id}
                className={`rounded-lg border border-slate-800/80 border-l-2 p-2.5 transition-all ${
                  SEV_STYLES[evt.severity] || SEV_STYLES.INFO
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-1">
                  <span className="font-bold text-white">{evt.agent_name}</span>
                  <span className="text-[10px] text-slate-400">{ts}</span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  <span
                    className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${toolBadgeClass(
                      evt.tool_used
                    )}`}
                  >
                    [{evt.tool_used}]
                  </span>
                  {evt.severity === "RED" && (
                    <span className="rounded bg-rose-500 px-1.5 py-0.5 text-[9px] font-bold text-white">
                      RED ALERT
                    </span>
                  )}
                </div>
                <p className="mt-1.5 font-sans text-xs leading-snug text-slate-200">{evt.detail}</p>
                {(evt.trace_id || evt.model_tier) && (
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 border-t border-slate-800/60 pt-1 text-[9.5px] text-slate-400">
                    {evt.trace_id && <span>trace:{evt.trace_id}</span>}
                    {typeof evt.latency_ms === "number" && evt.latency_ms > 0 && (
                      <span>{evt.latency_ms.toFixed(1)}ms</span>
                    )}
                    {evt.model_tier && (
                      <span className="rounded bg-slate-900/90 px-1.5 py-0.2 text-slate-300">
                        tier:{evt.model_tier}
                      </span>
                    )}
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
