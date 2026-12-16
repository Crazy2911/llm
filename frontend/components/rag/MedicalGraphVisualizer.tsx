"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, GitBranch, Network, RefreshCw, X } from "lucide-react";
import { apiGet } from "@/lib/api";

interface GraphNode {
  id: string;
  label: string;
  type: "Member" | "Condition" | "Prescription" | "Drug" | "Conflict";
  detail: string;
  severity: string;
}

interface GraphEdge {
  source: string;
  target: string;
  label: string;
}

const COLUMNS: Array<GraphNode["type"]> = ["Member", "Condition", "Prescription", "Drug", "Conflict"];

const NODE_STYLES: Record<
  GraphNode["type"],
  { bg: string; border: string; text: string; badge: string }
> = {
  Member: { bg: "bg-emerald-50", border: "border-[#2E7D5B]", text: "text-emerald-950", badge: "bg-emerald-100 text-emerald-900" },
  Condition: { bg: "bg-amber-50", border: "border-amber-500", text: "text-amber-950", badge: "bg-amber-100 text-amber-900" },
  Prescription: { bg: "bg-sky-50", border: "border-sky-600", text: "text-sky-950", badge: "bg-sky-100 text-sky-900" },
  Drug: { bg: "bg-violet-50", border: "border-violet-600", text: "text-violet-950", badge: "bg-violet-100 text-violet-900" },
  Conflict: { bg: "bg-rose-50", border: "border-rose-600", text: "text-rose-950", badge: "bg-rose-100 text-rose-900" },
};

const COL_W = 198;
const NODE_W = 160;
const NODE_H = 48;
const START_X = 96;
const ROW_H = 74;

/** Walk both upstream and downstream neighbors in the clinical lineage graph. */
function collectLineage(
  rootId: string,
  edges: GraphEdge[],
): { nodeIds: Set<string>; edgeIndices: Set<number> } {
  const nodeIds = new Set<string>([rootId]);
  const edgeIndices = new Set<number>();

  // Forward BFS (Member -> ... -> Conflict)
  const fQueue = [rootId];
  const fVisited = new Set<string>([rootId]);
  while (fQueue.length > 0) {
    const cur = fQueue.shift()!;
    edges.forEach((e, idx) => {
      if (e.source === cur) {
        edgeIndices.add(idx);
        nodeIds.add(e.target);
        if (!fVisited.has(e.target)) {
          fVisited.add(e.target);
          fQueue.push(e.target);
        }
      }
    });
  }

  // Reverse BFS (Conflict -> ... -> Member)
  const bQueue = [rootId];
  const bVisited = new Set<string>([rootId]);
  while (bQueue.length > 0) {
    const cur = bQueue.shift()!;
    edges.forEach((e, idx) => {
      if (e.target === cur) {
        edgeIndices.add(idx);
        nodeIds.add(e.source);
        if (!bVisited.has(e.source)) {
          bVisited.add(e.source);
          bQueue.push(e.source);
        }
      }
    });
  }

  return { nodeIds, edgeIndices };
}

export function MedicalGraphVisualizer() {
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const selectedIdRef = useRef<string | null>(null);
  selectedIdRef.current = selectedId;

  const loadGraph = async () => {
    setLoading(true);
    try {
      const res = await apiGet<{ nodes: GraphNode[]; edges: GraphEdge[] }>("/api/rag/medical-graph");
      const nextNodes = res.nodes || [];
      const nextEdges = res.edges || [];
      setNodes(nextNodes);
      setEdges(nextEdges);
      if (selectedIdRef.current && !nextNodes.some((n) => n.id === selectedIdRef.current)) {
        setSelectedId(null);
      }
    } catch {
      setNodes([]);
      setEdges([]);
      setSelectedId(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadGraph();
  }, []);

  const nodeMap = useMemo(() => {
    const m = new Map<string, GraphNode>();
    nodes.forEach((n) => m.set(n.id, n));
    return m;
  }, [nodes]);

  const { posMap, canvasWidth, canvasHeight } = useMemo(() => {
    const positions = new Map<string, { x: number; y: number }>();
    let maxRows = 1;
    COLUMNS.forEach((col, cIdx) => {
      const colNodes = nodes.filter((n) => n.type === col);
      maxRows = Math.max(maxRows, colNodes.length);
      colNodes.forEach((n, rIdx) => {
        positions.set(n.id, {
          x: START_X + cIdx * COL_W,
          y: 66 + rIdx * ROW_H,
        });
      });
    });
    return {
      posMap: positions,
      canvasWidth: START_X * 2 + (COLUMNS.length - 1) * COL_W,
      canvasHeight: Math.max(260, 108 + maxRows * ROW_H),
    };
  }, [nodes]);

  const activeId = hoveredId || selectedId;
  const lineage = useMemo(
    () => (activeId ? collectLineage(activeId, edges) : null),
    [activeId, edges],
  );

  const selectedNode = selectedId ? nodeMap.get(selectedId) || null : null;

  const selectedRelations = useMemo(() => {
    if (!selectedNode) return { incoming: [] as string[], outgoing: [] as string[], linkedMembers: [] as string[] };
    const incoming = edges
      .filter((e) => e.target === selectedNode.id)
      .map((e) => `${nodeMap.get(e.source)?.label || e.source} (${e.label})`);
    const outgoing = edges
      .filter((e) => e.source === selectedNode.id)
      .map((e) => `${e.label} → ${nodeMap.get(e.target)?.label || e.target}`);
    const lin = collectLineage(selectedNode.id, edges);
    const linkedMembers = nodes
      .filter((n) => n.type === "Member" && lin.nodeIds.has(n.id))
      .map((n) => n.label);
    return { incoming, outgoing, linkedMembers };
  }, [selectedNode, edges, nodeMap, nodes]);

  return (
    <section
      data-testid="medical-kg-visualizer"
      className="warm-card rounded-3xl border border-[#ECE7DF] bg-white p-6"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-violet-50 text-violet-700">
            <Network className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-[#1F2937]">
              Per-Family Medical Knowledge Graph
            </h3>
            <p className="text-xs text-[#6B7280]">
              Member → Condition → Prescription → Drug → Conflict (hover or click any node to trace lineage)
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={loadGraph}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#E7E0D6] bg-[#FAF8F5] px-3 py-1.5 text-xs font-semibold text-[#374151] hover:border-[#2E7D5B]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Graph
        </button>
      </div>

      {nodes.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#DDD5C7] bg-[#FAF8F5] p-8 text-center text-xs text-[#6B7280]">
          No clinical entities yet. Upload a prescription in Health &amp; Safety to build your family&apos;s live Medical Knowledge Graph.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3">
          <div
            className="relative"
            style={{ width: `${canvasWidth}px`, height: `${canvasHeight}px`, minWidth: `${canvasWidth}px` }}
          >
            {/* Column Headers */}
            {COLUMNS.map((col, idx) => (
              <div
                key={col}
                style={{ left: `${START_X + idx * COL_W - NODE_W / 2}px`, width: `${NODE_W}px`, top: "12px" }}
                className="absolute text-center text-[11px] font-bold uppercase tracking-wider text-[#6B7280]"
              >
                {col}
              </div>
            ))}

            {/* Orthogonal / Bezier Lineage Edges */}
            <svg
              width={canvasWidth}
              height={canvasHeight}
              viewBox={`0 0 ${canvasWidth} ${canvasHeight}`}
              className="pointer-events-none absolute inset-0"
              aria-hidden="true"
            >
              {edges.map((e, i) => {
                const p1 = posMap.get(e.source);
                const p2 = posMap.get(e.target);
                if (!p1 || !p2) return null;
                const isConflict = e.label.includes("CONFLICT") || e.label.includes("DUPLICATE");
                const isHighlighted = lineage ? lineage.edgeIndices.has(i) : false;
                const dimmed = lineage !== null && !isHighlighted;
                const x1 = p1.x + NODE_W / 2;
                const x2 = p2.x - NODE_W / 2;
                const midX = (x1 + x2) / 2;
                return (
                  <path
                    key={`${e.source}-${e.target}-${i}`}
                    d={`M ${x1} ${p1.y} C ${midX} ${p1.y}, ${midX} ${p2.y}, ${x2} ${p2.y}`}
                    fill="none"
                    stroke={isConflict ? "#DC2626" : isHighlighted ? "#2E7D5B" : "#94A3B8"}
                    strokeWidth={isHighlighted ? 2.8 : isConflict ? 2.3 : 1.5}
                    strokeDasharray={isConflict ? "5,4" : undefined}
                    opacity={dimmed ? 0.18 : 0.95}
                  />
                );
              })}
            </svg>

            {/* Interactive Node Buttons with Full Tooltip */}
            {nodes.map((n) => {
              const p = posMap.get(n.id);
              if (!p) return null;
              const st = NODE_STYLES[n.type] || NODE_STYLES.Member;
              const isSelected = selectedId === n.id;
              const isInLineage = lineage ? lineage.nodeIds.has(n.id) : true;
              const dimmed = lineage !== null && !isInLineage;
              return (
                <button
                  key={n.id}
                  type="button"
                  title={`${n.type}: ${n.label}${n.detail ? ` — ${n.detail}` : ""}`}
                  onMouseEnter={() => setHoveredId(n.id)}
                  onMouseLeave={() => setHoveredId((prev) => (prev === n.id ? null : prev))}
                  onClick={() => setSelectedId((prev) => (prev === n.id ? null : n.id))}
                  style={{
                    left: `${p.x - NODE_W / 2}px`,
                    top: `${p.y - NODE_H / 2}px`,
                    width: `${NODE_W}px`,
                    height: `${NODE_H}px`,
                  }}
                  className={`absolute flex items-center justify-center rounded-xl border px-2.5 text-center text-[11px] font-bold leading-tight shadow-xs transition ${st.bg} ${st.border} ${st.text} ${
                    isSelected ? "ring-2 ring-[#111827] ring-offset-1" : "hover:shadow-md"
                  } ${dimmed ? "opacity-25" : "opacity-100"}`}
                >
                  <span className="line-clamp-2 break-words">{n.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Rich Node Inspector Drawer */}
      {selectedNode && (
        <div
          data-testid="medical-kg-inspector"
          className="mt-4 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4 text-xs"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-bold text-[#1F2937]">{selectedNode.label}</span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                    NODE_STYLES[selectedNode.type]?.badge || "bg-white text-slate-700"
                  }`}
                >
                  {selectedNode.type}
                </span>
                {selectedNode.severity && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                      selectedNode.severity === "RED" || selectedNode.severity === "CRITICAL"
                        ? "bg-rose-100 text-rose-800"
                        : selectedNode.severity === "AMBER" || selectedNode.severity === "HIGH"
                          ? "bg-amber-100 text-amber-900"
                          : "bg-emerald-100 text-emerald-900"
                    }`}
                  >
                    {(selectedNode.severity === "RED" || selectedNode.severity === "CRITICAL") && (
                      <AlertTriangle className="h-3 w-3" />
                    )}
                    {selectedNode.severity}
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-[#374151]">
                {selectedNode.detail || "Verified family clinical entity linked inside the Knowledge Graph."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedId(null)}
              aria-label="Close node inspector"
              className="rounded-lg p-1 text-slate-400 hover:bg-white hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-2 border-t border-[#E7E0D6] pt-3 sm:grid-cols-3">
            <div>
              <div className="text-[10px] font-bold uppercase text-[#6B7280]">Linked Family Member</div>
              <div className="mt-0.5 font-semibold text-[#1F2937]">
                {selectedRelations.linkedMembers.join(", ") || "Family Profile"}
              </div>
            </div>
            <div>
              <div className="text-[10px] font-bold uppercase text-[#6B7280]">Upstream Sources</div>
              <div className="mt-0.5 flex flex-wrap gap-1 text-[#374151]">
                {selectedRelations.incoming.length > 0 ? (
                  selectedRelations.incoming.map((r, idx) => (
                    <span key={idx} className="inline-flex items-center gap-1 rounded bg-white px-2 py-0.5 text-[10px] border border-[#E7E0D6]">
                      <GitBranch className="h-2.5 w-2.5 text-[#2E7D5B]" /> {r}
                    </span>
                  ))
                ) : (
                  <span className="text-[#6B7280]">Root entity</span>
                )}
              </div>
            </div>
            <div>
              <div className="text-[10px] font-bold uppercase text-[#6B7280]">Downstream Links</div>
              <div className="mt-0.5 flex flex-wrap gap-1 text-[#374151]">
                {selectedRelations.outgoing.length > 0 ? (
                  selectedRelations.outgoing.map((r, idx) => (
                    <span key={idx} className="rounded bg-white px-2 py-0.5 text-[10px] border border-[#E7E0D6]">
                      {r}
                    </span>
                  ))
                ) : (
                  <span className="text-[#6B7280]">Terminal clinical finding</span>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
