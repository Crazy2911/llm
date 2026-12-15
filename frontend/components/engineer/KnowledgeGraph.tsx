"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { Maximize2, Minimize2, Network, Sparkles } from "lucide-react";
import { useKutumbStore } from "@/lib/store";

const LEGEND = [
  { label: "Grandparent", color: "#f59e0b" },
  { label: "Child", color: "#38bdf8" },
  { label: "Caregiver", color: "#14b8a6" },
  { label: "Medication", color: "#a855f7" },
  { label: "Condition", color: "#fb7185" },
  { label: "Story", color: "#facc15" },
  { label: "Scheme", color: "#34d399" },
  { label: "Alert", color: "#ef4444" },
];

const PRIORITY_TYPES = new Set([
  "Grandparent",
  "Child",
  "Caregiver",
  "Alert",
  "Medication",
  "Condition",
  "Environment",
]);

export default function KnowledgeGraph() {
  const graph = useKutumbStore((s) => s.graph);
  const flashedNodeIds = useKutumbStore((s) => s.flashedNodeIds);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const fgRef = useRef<any>(null);
  const [dims, setDims] = useState({ width: 720, height: 420 });
  const [selectedNode, setSelectedNode] = useState<Record<string, any> | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [showAllNodes, setShowAllNodes] = useState(false);

  useEffect(() => {
    const updateSize = () => {
      if (containerRef.current) {
        setDims({
          width: Math.max(320, containerRef.current.clientWidth),
          height: 420,
        });
      }
    };
    updateSize();
    window.addEventListener("resize", updateSize);
    return () => window.removeEventListener("resize", updateSize);
  }, []);

  const totalNodesCount = (graph.nodes || []).length;

  // Cap visible nodes to the top 14 highest-priority entities by default so labels never collide
  const graphData = useMemo(() => {
    const allNodes = (graph.nodes || []).map((n) => ({ ...n }));
    const allLinks = (graph.links || []).map((l) => ({
      ...l,
      source: typeof l.source === "object" ? l.source.id : l.source,
      target: typeof l.target === "object" ? l.target.id : l.target,
    }));

    let visibleNodes = allNodes;
    if (!showAllNodes && allNodes.length > 14) {
      const prioritized = allNodes.filter((n) => PRIORITY_TYPES.has(String(n.type || "")));
      const others = allNodes.filter((n) => !PRIORITY_TYPES.has(String(n.type || "")));
      visibleNodes = [...prioritized, ...others].slice(0, 14);
    }

    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const visibleLinks = allLinks.filter((l) => visibleIds.has(l.source) && visibleIds.has(l.target));
    return { nodes: visibleNodes, links: visibleLinks };
  }, [graph, showAllNodes]);

  // Configure stronger repulsion & wider link distance to eliminate label collision
  useEffect(() => {
    if (!fgRef.current || graphData.nodes.length === 0) return;
    try {
      fgRef.current.d3Force("charge")?.strength(-460);
      fgRef.current.d3Force("link")?.distance(115);
      fgRef.current.d3ReheatSimulation?.();
    } catch {
      // ignore if d3Force unavailable
    }
    const t = setTimeout(() => {
      try {
        fgRef.current?.zoomToFit(450, 56);
      } catch {
        // ignore
      }
    }, 650);
    return () => clearTimeout(t);
  }, [graphData.nodes.length, graphData.links.length, showAllNodes]);

  return (
    <div className="rounded-2xl border border-slate-700/80 bg-[#0F172A] p-4 shadow-lg" data-testid="knowledge-graph-card">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-300">
            <Network className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-white">
              Living Family Knowledge Graph
            </h2>
            <p className="text-xs text-slate-400">
              Showing {graphData.nodes.length} of {totalNodesCount} entities · {graphData.links.length} edges ·{" "}
              <span className="font-semibold text-rose-400">
                {graph.stats?.critical_edges ?? 0} critical
              </span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {totalNodesCount > 14 && (
            <button
              type="button"
              onClick={() => setShowAllNodes((v) => !v)}
              data-testid="kg-toggle-all-nodes"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-600 bg-slate-800 px-2.5 py-1 text-xs font-semibold text-slate-200 hover:bg-slate-700"
            >
              {showAllNodes ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              {showAllNodes ? "Focus Top 14" : `Show All (${totalNodesCount})`}
            </button>
          )}
        </div>
      </div>

      {/* Compact Legend */}
      <div className="mb-2.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        {LEGEND.map((item) => (
          <span key={item.label} className="flex items-center gap-1.5 text-[11px] font-medium text-slate-300">
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: item.color }}
            />
            {item.label}
          </span>
        ))}
      </div>

      <div
        ref={containerRef}
        className="relative overflow-hidden rounded-xl border border-slate-700/70 bg-[#0B1120]"
        style={{ height: 420 }}
      >
        <ForceGraph2D
          ref={fgRef}
          width={dims.width}
          height={dims.height}
          graphData={graphData}
          backgroundColor="#0B1120"
          nodeRelSize={7}
          cooldownTicks={120}
          linkDirectionalArrowLength={4}
          linkDirectionalArrowRelPos={0.85}
          linkDirectionalParticles={(l: any) => (l.critical ? 3 : 1)}
          linkDirectionalParticleSpeed={(l: any) => (l.critical ? 0.01 : 0.004)}
          linkDirectionalParticleColor={(l: any) => (l.critical ? "#f43f5e" : "#38bdf8")}
          linkWidth={(l: any) => (l.critical ? 2.4 : 1.1)}
          linkColor={(l: any) => (l.critical ? "#fb7185" : l.color || "#334155")}
          linkLabel={(l: any) => `${l.relation}${l.detail ? ` — ${l.detail}` : ""}`}
          onNodeClick={(node: any) => setSelectedNode(node)}
          onNodeHover={(node: any) => setHoveredId(node?.id || null)}
          nodeCanvasObject={(node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
            const now = Date.now();
            const isFlashed = (flashedNodeIds[node.id] || 0) > now;
            const isHovered = hoveredId === node.id;
            const radius =
              node.type === "Grandparent" || node.type === "Child"
                ? 8
                : node.type === "Alert"
                ? 7.5
                : 5.5;

            if (isFlashed || isHovered || node.type === "Alert") {
              ctx.beginPath();
              ctx.arc(node.x, node.y, radius + 5, 0, 2 * Math.PI, false);
              ctx.fillStyle =
                node.type === "Alert"
                  ? "rgba(244, 63, 94, 0.28)"
                  : "rgba(56, 189, 248, 0.30)";
              ctx.fill();
            }

            ctx.beginPath();
            ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI, false);
            ctx.fillStyle = node.color || "#94a3b8";
            ctx.fill();
            ctx.lineWidth = isFlashed || isHovered ? 2 : 1;
            ctx.strokeStyle = isFlashed || isHovered ? "#ffffff" : "#0f172a";
            ctx.stroke();

            // Clean pill-backed truncated label (expands full label on hover) so text never collides or bleeds
            const rawLabel = String(node.label || node.id);
            const displayLabel = isHovered
              ? rawLabel
              : rawLabel.length > 16
              ? `${rawLabel.slice(0, 15)}…`
              : rawLabel;

            const fontSize = Math.min(13, Math.max(9.5, 11 / Math.sqrt(globalScale)));
            ctx.font = `600 ${fontSize}px Inter, system-ui, sans-serif`;
            const textWidth = ctx.measureText(displayLabel).width;
            const padX = 4;
            const padY = 2;
            const bx = node.x - textWidth / 2 - padX;
            const by = node.y + radius + 3;
            const bw = textWidth + padX * 2;
            const bh = fontSize + padY * 2;

            ctx.fillStyle = isHovered ? "rgba(15, 23, 42, 0.96)" : "rgba(11, 17, 32, 0.85)";
            ctx.beginPath();
            ctx.roundRect(bx, by, bw, bh, 4);
            ctx.fill();

            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.fillStyle = isHovered ? "#ffffff" : "#e2e8f0";
            ctx.fillText(displayLabel, node.x, by + padY);
          }}
        />

        {selectedNode && (
          <div className="absolute bottom-3 left-3 max-w-sm rounded-xl border border-cyan-500/40 bg-slate-950/95 p-3.5 text-xs shadow-xl backdrop-blur">
            <div className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 font-bold text-white">
                <Sparkles className="h-3.5 w-3.5 text-cyan-400" />
                {selectedNode.label}
              </span>
              <button
                onClick={() => setSelectedNode(null)}
                className="text-xs font-semibold text-slate-400 hover:text-white"
              >
                Close
              </button>
            </div>
            <div className="mt-1 text-xs text-cyan-300">Type: {selectedNode.type}</div>
            {selectedNode.description && (
              <p className="mt-1 text-slate-300 leading-relaxed">{selectedNode.description}</p>
            )}
            {selectedNode.generic_salt && (
              <p className="mt-1 text-violet-300">
                Salt: {selectedNode.generic_salt} ({selectedNode.dosage_mg}) · {selectedNode.timing}
              </p>
            )}
            {selectedNode.detail && <p className="mt-1 text-rose-300">{selectedNode.detail}</p>}
          </div>
        )}
      </div>
    </div>
  );
}
