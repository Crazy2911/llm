"use client";

import { create } from "zustand";
import { apiGet, apiPost } from "@/lib/api";

export type PersonaView = "engineer" | "amma" | "aarav";
export type AgentModalKey =
  | null
  | "maskvault"
  | "kathapulse"
  | "dischargeshield"
  | "kavachscam"
  | "visionguard"
  | "vayudisaster"
  | "sarkarihaq"
  | "careops";

export interface AgentEvent {
  id: string;
  timestamp: string;
  agent_name: string;
  tool_used: string;
  status: string;
  detail: string;
  severity: "GREEN" | "AMBER" | "RED" | "INFO";
  node_ids: string[];
  domino_id?: string | null;
  family_id?: string | null;
  target_agent?: string | null;
  trace_id?: string;
  latency_ms?: number;
  model_tier?: string;
  metadata?: Record<string, unknown>;
}

export interface RagEvalSummary {
  faithfulness: number;
  context_precision: number;
  answer_relevancy: number;
  tool_call_accuracy: number;
  guardrail_pass_rate: number;
  composite_rag_score: number;
}

export interface ModelHealthResponse {
  use_aws: boolean;
  aws_credentials_configured: boolean;
  hf_token_configured: boolean;
  ffmpeg_available: boolean;
  session_aws_cost_usd: number;
  budget_soft_cap_usd: number;
  budget_remaining_usd: number;
  models: Array<{
    category: string;
    model: string;
    status: string;
    fallback: string;
  }>;
}

export interface TriageState {
  level: "GREEN" | "AMBER" | "RED";
  compound_risk_score: number;
  focus_mode: boolean;
  engineer_status: string;
  active_signals: Array<{
    agent: string;
    signal: string;
    risk: number;
    severity: string;
  }>;
  headline: string;
  suppressed_amber_count: number;
  active_red_count: number;
}

export interface AmmaPhoneState {
  ringing: boolean;
  active_call: boolean;
  language: string;
  caller_label: string;
  current_prompt: string;
  subtitles: Record<string, string>;
  audio_url?: string | null;
  scam_blocked: boolean;
  scam_banner_text: string;
  welfare_check_active: boolean;
  welfare_countdown_sec: number;
  welfare_alert_id?: string | null;
  reminders: Array<{ time: string; label: string }>;
}

export interface GraphData {
  nodes: Array<Record<string, any>>;
  links: Array<Record<string, any>>;
  stats?: {
    node_count: number;
    edge_count: number;
    critical_edges: number;
    last_updated: string;
  };
}

interface KutumbStore {
  persona: PersonaView;
  xrayMode: boolean;
  activeAgentModal: AgentModalKey;
  events: AgentEvent[];
  sseConnected: boolean;
  flashedNodeIds: Record<string, number>;
  graph: GraphData;
  triage: TriageState;
  ammaPhone: AmmaPhoneState;
  alerts: Array<Record<string, any>>;
  storybooks: Array<Record<string, any>>;
  kathaHistory: {
    baseline: Record<string, any>;
    slope_per_month: number;
    assessments: Array<Record<string, any>>;
    forecast?: { engine: string; points: Array<Record<string, any>> };
    disclaimer: string;
  };
  familyOverview: Record<string, any> | null;
  ragEval: RagEvalSummary | null;
  modelHealth: ModelHealthResponse | null;
  runningDomino: number | null;
  selectedMonth: number;
  toast: { title: string; detail: string; severity: "GREEN" | "AMBER" | "RED" } | null;

  setPersona: (p: PersonaView) => void;
  setXrayMode: (v: boolean) => void;
  setActiveAgentModal: (m: AgentModalKey) => void;
  setSelectedMonth: (m: number) => void;
  setSseConnected: (v: boolean) => void;
  pushEvent: (evt: AgentEvent) => void;
  clearToast: () => void;
  refreshAll: () => Promise<void>;
  refreshModelHealth: () => Promise<void>;
  triggerDomino: (num: 1 | 2 | 3 | 4) => Promise<void>;
  resetDemo: () => Promise<void>;
  toggleFocusMode: () => Promise<void>;
}

const DEFAULT_TRIAGE: TriageState = {
  level: "GREEN",
  compound_risk_score: 0.14,
  focus_mode: true,
  engineer_status: "At Work · Quiet Mode",
  active_signals: [],
  headline: "Amma & Aarav are safe today.",
  suppressed_amber_count: 0,
  active_red_count: 0,
};

const DEFAULT_AMMA: AmmaPhoneState = {
  ringing: false,
  active_call: false,
  language: "en-IN",
  caller_label: "Daily Family Companion",
  current_prompt: "Namaste Amma! Tap the big green button whenever you'd like to share a story for Aarav.",
  subtitles: {},
  scam_blocked: false,
  scam_banner_text: "",
  welfare_check_active: false,
  welfare_countdown_sec: 10,
  reminders: [],
};

let _refreshInFlight: Promise<void> | null = null;

export const useKutumbStore = create<KutumbStore>((set, get) => ({
  persona: "engineer",
  xrayMode: false,
  activeAgentModal: null,
  events: [],
  sseConnected: false,
  flashedNodeIds: {},
  graph: { nodes: [], links: [] },
  triage: DEFAULT_TRIAGE,
  ammaPhone: DEFAULT_AMMA,
  alerts: [],
  storybooks: [],
  kathaHistory: {
    baseline: {},
    slope_per_month: 0,
    assessments: [],
    forecast: { engine: "Chronos / Holt-Winters", points: [] },
    disclaimer: "Wellness screening support only — please share with a qualified doctor.",
  },
  familyOverview: null,
  ragEval: null,
  modelHealth: null,
  runningDomino: null,
  selectedMonth: 5,
  toast: null,

  setPersona: (persona) => set({ persona }),
  setXrayMode: (xrayMode) => {
    set({ xrayMode });
    if (xrayMode) {
      get().refreshModelHealth();
    }
  },
  setActiveAgentModal: (activeAgentModal) => set({ activeAgentModal }),
  setSelectedMonth: (selectedMonth) => set({ selectedMonth }),
  setSseConnected: (sseConnected) => set({ sseConnected }),
  clearToast: () => set({ toast: null }),

  pushEvent: (evt) =>
    set((state) => {
      if (state.events.some((e) => e.id === evt.id)) return state;
      const now = Date.now();
      const flashed = { ...state.flashedNodeIds };
      for (const nid of evt.node_ids || []) {
        flashed[nid] = now + 4500;
      }
      return {
        events: [...state.events, evt].slice(-200),
        flashedNodeIds: flashed,
      };
    }),

  refreshModelHealth: async () => {
    try {
      const mh = await apiGet<ModelHealthResponse>("/api/system/health-models");
      set({ modelHealth: mh });
    } catch {
      // ignore
    }
  },

  refreshAll: async () => {
    // Deduplicate concurrent refreshAll calls so /storybooks & /history never flood
    if (_refreshInFlight) {
      return _refreshInFlight;
    }
    const task = (async () => {
      try {
        const [graph, family, alertsRes, booksRes, kathaRes] = await Promise.all([
          apiGet<GraphData>("/api/graph"),
          apiGet<Record<string, any>>("/api/family"),
          apiGet<{ alerts: Array<Record<string, any>> }>("/api/alerts"),
          apiGet<{ storybooks: Array<Record<string, any>> }>("/api/kathapulse/storybooks"),
          apiGet<any>("/api/kathapulse/history"),
        ]);
        const maxMonth = Math.max(
          5,
          ...(kathaRes.assessments || []).map((a: any) => Number(a.month || 5))
        );
        set({
          graph,
          familyOverview: family,
          triage: family.triage || DEFAULT_TRIAGE,
          ammaPhone: family.amma_phone || DEFAULT_AMMA,
          alerts: alertsRes.alerts || [],
          storybooks: booksRes.storybooks || [],
          kathaHistory: kathaRes,
          selectedMonth: Math.max(get().selectedMonth, maxMonth > 5 ? 6 : 5),
        });
        if (!get().ragEval) {
          apiGet<RagEvalSummary>("/api/eval/rag")
            .then((ev) => set({ ragEval: ev }))
            .catch(() => {});
        }
        if (!get().modelHealth) {
          get().refreshModelHealth();
        }
      } catch (err) {
        console.error("refreshAll failed:", err);
      } finally {
        _refreshInFlight = null;
      }
    })();
    _refreshInFlight = task;
    return task;
  },

  triggerDomino: async (num) => {
    set({ runningDomino: num });
    try {
      const res = await apiPost<any>(`/api/dominoes/${num}`);
      await get().refreshAll();
      await get().refreshModelHealth();
      if (num === 2) {
        set({ selectedMonth: 6 });
      }
      const humanTitles: Record<number, string> = {
        1: "Medicine Safety Check Complete",
        2: "6-Month Memory Check Updated",
        3: "Suspicious Call Blocked on Amma's Phone",
        4: "Fall Safety Check & Hospital Benefits Ready",
      };
      const humanDetails: Record<number, string> = {
        1: "Caught a duplicate water-pill prescription (Lasix + Frusenex) during a 41°C heatwave and called Amma gently.",
        2: "Detected unusual speech pauses in tonight's call. Created Aarav's bedtime story and prepared a summary for Amma's doctor.",
        3: "Blocked a fake 'digital arrest' scam call trying to trick Amma into sending ₹50,000.",
        4: "Prepared an emergency medical summary for Dr. Srinivas Rao, matched Ayushman Bharat 70+ cover, and spotted ₹8,850 in hospital bill overcharges.",
      };
      set({
        toast: {
          title: humanTitles[num],
          detail: humanDetails[num] || res?.result?.summary || "Update complete.",
          severity: res?.triage?.level === "RED" ? "RED" : "AMBER",
        },
      });
    } catch (err: any) {
      set({
        toast: {
          title: "Something went wrong",
          detail: err?.message || "Could not complete check",
          severity: "RED",
        },
      });
    } finally {
      set({ runningDomino: null });
    }
  },

  resetDemo: async () => {
    await apiPost("/api/reset");
    set({ events: [], selectedMonth: 5, activeAgentModal: null });
    await get().refreshAll();
    set({
      toast: {
        title: "Family Home Refreshed",
        detail: "Restored Amma & Aarav's baseline status.",
        severity: "GREEN",
      },
    });
  },

  toggleFocusMode: async () => {
    const next = !get().triage.focus_mode;
    const triage = await apiPost<TriageState>("/api/triage/focus-mode", { focus_mode: next });
    set({ triage });
  },
}));
