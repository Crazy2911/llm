"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { Network, Sparkles } from "lucide-react";
import { useKutumbStore } from "@/lib/store";

const LEGEND = [
  { label: "Grandparent", color: "#f59e0b" },
  { label: "Child", color: "#38bdf8" },
  { label: "Caregiver", color: "#10b981" },
  { label: "Medication", color: "#a855f7" },
  { label: "Condition", color: "#fb7185" },
  { label: "Story/Memory", color: "#facc15" },
  { label: "Scheme", color: "#34d399" },
  { label: "Alert", color: "#ef4444" },
];

export default function KnowledgeGraph() {
  const graph = useKutumbStore((s) => s.graph);
  const flashedNodeIds = useKutumbStore((s) => s.flashedNodeIds);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const fgRef = useRef<any>(null);
  const [dims, setDims] = useState({ width: 720, height: 390 });
  const [selectedNode, setSelectedNode] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    const updateSize = () => {
      if (containerRef.current) {
        setDims({
          width: Math.max(320, containerRef.current.clientWidth),
          height: 390,
        });
      }
    };
    updateSize();
    window.addEventListener("resize", updateSize);
    return () => window.removeEventListener("resize", updateSize);
  }, []);

  // Clone nodes/links cleanly so ForceGraph2D mutating x/y never mutates Zustand state directly
  const graphData = useMemo(() => {
    return {
      nodes: (graph.nodes || []).map((n) => ({ ...n })),
      links: (graph.links || []).map((l) => ({
        ...l,
        source: typeof l.source === "object" ? l.source.id : l.source,
        target: typeof l.target === "object" ? l.target.id : l.target,
      })),
    };
  }, [graph]);

  useEffect(() => {
    if (fgRef.current && graphData.nodes.length > 0) {
      const t = setTimeout(() => {
        try {
          fgRef.current?.zoomToFit(500, 36);
        } catch {
          // ignore
        }
      }, 650);
      return () => clearTimeout(t);
    }
  }, [graphData.nodes.length, graphData.links.length]);

  return (
    <div className="glass-card rounded-2xl p-4" data-testid="knowledge-graph-card">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Network className="h-4 w-4 text-cyan-400" />
          <div>
            <h2 className="text-sm font-bold text-white">
              Living Family Knowledge Graph (NetworkX)
            </h2>
            <p className="text-[11px] text-slate-400">
              {graph.stats?.node_count ?? graphData.nodes.length} entities •{" "}
              {graph.stats?.edge_count ?? graphData.links.length} edges •{" "}
              <span className="text-rose-400 font-semibold">
                {graph.stats?.critical_edges ?? 0} critical edges
              </span>
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {LEGEND.map((item) => (
            <span key={item.label} className="flex items-center gap-1 text-[10px] text-slate-300">
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: item.color }}
              />
              {item.label}
            </span>
          ))}
        </div>
      </div>

      <div
        ref={containerRef}
        className="relative overflow-hidden rounded-xl border border-slate-800 bg-[#070B14]"
        style={{ height: 390 }}
      >
        <ForceGraph2D
          ref={fgRef}
          width={dims.width}
          height={dims.height}
          graphData={graphData}
          backgroundColor="#070B14"
          nodeRelSize={6}
          linkDirectionalArrowLength={4}
          linkDirectionalArrowRelPos={0.85}
          linkDirectionalParticles={(l: any) => (l.critical ? 4 : 1)}
          linkDirectionalParticleSpeed={(l: any) => (l.critical ? 0.012 : 0.004)}
          linkDirectionalParticleColor={(l: any) => (l.critical ? "#ef4444" : "#38bdf8")}
          linkWidth={(l: any) => (l.critical ? 2.6 : 1.1)}
          linkColor={(l: any) => l.color || "#334155"}
          linkLabel={(l: any) => `${l.relation}${l.detail ? ` — ${l.detail}` : ""}`}
          onNodeClick={(node: any) => setSelectedNode(node)}
          nodeCanvasObject={(node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
            const now = Date.now();
            const isFlashed = (flashedNodeIds[node.id] || 0) > now;
            const radius =
              node.type === "Grandparent" || node.type === "Child"
                ? 8
                : node.type === "Alert"
                ? 7
                : 5.5;

            if (isFlashed || node.type === "Alert") {
              ctx.beginPath();
              ctx.arc(node.x, node.y, radius + 5, 0, 2 * Math.PI, false);
              ctx.fillStyle =
                node.type === "Alert"
                  ? "rgba(239, 68, 68, 0.28)"
                  : "rgba(56, 189, 248, 0.35)";
              ctx.fill();
            }

            ctx.beginPath();
            ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI, false);
            ctx.fillStyle = node.color || "#94a3b8";
            ctx.fill();
            ctx.lineWidth = isFlashed ? 2 : 1;
            ctx.strokeStyle = isFlashed ? "#ffffff" : "#0f172a";
            ctx.stroke();

            const fontSize = Math.max(9 / globalScale, 3.2);
            ctx.font = `${fontSize}px Inter, sans-serif`;
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.fillStyle = "#e2e8f0";
            ctx.fillText(String(node.label || node.id).slice(0, 22), node.x, node.y + radius + 2);
          }}
        />

        {selectedNode && (
          <div className="absolute bottom-3 left-3 max-w-sm rounded-xl border border-cyan-500/40 bg-slate-950/90 p-3 text-xs backdrop-blur">
            <div className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 font-bold text-white">
                <Sparkles className="h-3.5 w-3.5 text-cyan-400" />
                {selectedNode.label}
              </span>
              <button
                onClick={() => setSelectedNode(null)}
                className="text-[10px] text-slate-400 hover:text-white"
              >
                Close
              </button>
            </div>
            <div className="mt-1 text-[11px] text-cyan-300">Type: {selectedNode.type}</div>
            {selectedNode.description && (
              <p className="mt-1 text-slate-300">{selectedNode.description}</p>
            )}
            {selectedNode.generic_salt && (
              <p className="mt-1 text-violet-300">
                Salt: {selectedNode.generic_salt} ({selectedNode.dosage_mg}) • {selectedNode.timing}
              </p>
            )}
            {selectedNode.detail && <p className="mt-1 text-rose-300">{selectedNode.detail}</p>}
          </div>
        )}
      </div>
    </div>
  );
}
