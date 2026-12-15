"use client";

import { useEffect, useState } from "react";
import { Network, RefreshCw } from "lucide-react";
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

const NODE_COLORS: Record<GraphNode["type"], { fill: string; stroke: string; text: string }> = {
  Member: { fill: "#DCFCE7", stroke: "#2E7D5B", text: "#14532D" },
  Condition: { fill: "#FEF3C7", stroke: "#D97706", text: "#78350F" },
  Prescription: { fill: "#E0F2FE", stroke: "#0284C7", text: "#0C4A6E" },
  Drug: { fill: "#EDE9FE", stroke: "#7C3AED", text: "#4C1D95" },
  Conflict: { fill: "#FEE2E2", stroke: "#DC2626", text: "#991B1B" },
};

export function MedicalGraphVisualizer() {
  const [nodes, setNodes] = useState<GraphNode[]>([]);
  const [edges, setEdges] = useState<GraphEdge[]>([]);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [loading, setLoading] = useState(false);

  const loadGraph = async () => {
    setLoading(true);
    try {
      const res = await apiGet<{ nodes: GraphNode[]; edges: GraphEdge[] }>("/api/rag/medical-graph");
      setNodes(res.nodes || []);
      setEdges(res.edges || []);
    } catch {
      setNodes([]);
      setEdges([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadGraph();
  }, []);

  // Compute deterministic layered SVG positions (5 columns: Member -> Condition -> Prescription -> Drug -> Conflict)
  const colW = 195;
  const startX = 98;
  const rowH = 74;
  const posMap = new Map<string, { x: number; y: number }>();

  let maxRows = 1;
  COLUMNS.forEach((col, cIdx) => {
    const colNodes = nodes.filter((n) => n.type === col);
    maxRows = Math.max(maxRows, colNodes.length);
    colNodes.forEach((n, rIdx) => {
      posMap.set(n.id, { x: startX + cIdx * colW, y: 68 + rIdx * rowH });
    });
  });

  const svgWidth = startX * 2 + (COLUMNS.length - 1) * colW;
  const svgHeight = Math.max(250, 96 + maxRows * rowH);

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
              Member → Condition → Prescription → Drug → Conflict (click any node to inspect)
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
        <div className="overflow-x-auto rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-2">
          <svg
            viewBox={`0 0 ${svgWidth} ${svgHeight}`}
            className="h-auto w-full min-w-[780px]"
            role="img"
            aria-label="Medical Knowledge Graph"
          >
            {/* Column Headers */}
            {COLUMNS.map((col, idx) => (
              <text
                key={col}
                x={startX + idx * colW}
                y={26}
                textAnchor="middle"
                className="fill-[#6B7280] text-[11px] font-bold uppercase"
              >
                {col}
              </text>
            ))}

            {/* Edges */}
            {edges.map((e, i) => {
              const p1 = posMap.get(e.source);
              const p2 = posMap.get(e.target);
              if (!p1 || !p2) return null;
              const isConflict = e.label.includes("CONFLICT") || e.label.includes("DUPLICATE");
              const midX = (p1.x + p2.x) / 2;
              return (
                <g key={i}>
                  <path
                    d={`M ${p1.x + 74} ${p1.y} C ${midX} ${p1.y}, ${midX} ${p2.y}, ${p2.x - 74} ${p2.y}`}
                    fill="none"
                    stroke={isConflict ? "#DC2626" : "#94A3B8"}
                    strokeWidth={isConflict ? 2.5 : 1.5}
                    strokeDasharray={isConflict ? "5,4" : undefined}
                  />
                </g>
              );
            })}

            {/* Nodes */}
            {nodes.map((n) => {
              const p = posMap.get(n.id);
              if (!p) return null;
              const st = NODE_COLORS[n.type] || NODE_COLORS.Member;
              const isSel = selected?.id === n.id;
              return (
                <g
                  key={n.id}
                  onClick={() => setSelected(n)}
                  className="cursor-pointer"
                >
                  <rect
                    x={p.x - 76}
                    y={p.y - 22}
                    width={152}
                    height={44}
                    rx={12}
                    fill={st.fill}
                    stroke={isSel ? "#111827" : st.stroke}
                    strokeWidth={isSel ? 2.5 : 1.5}
                  />
                  <text
                    x={p.x}
                    y={p.y + 4}
                    textAnchor="middle"
                    fill={st.text}
                    className="text-[10.5px] font-bold"
                  >
                    {n.label.length > 22 ? `${n.label.slice(0, 21)}…` : n.label}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}

      {selected && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] px-4 py-3 text-xs">
          <div>
            <span className="font-bold text-[#1F2937]">{selected.label}</span>
            <span className="ml-2 rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-[#2E7D5B] border border-[#D1E7DD]">
              {selected.type}
            </span>
            <p className="mt-0.5 text-[#4B5563]">{selected.detail || "Verified family clinical entity."}</p>
          </div>
        </div>
      )}
    </section>
  );
}
