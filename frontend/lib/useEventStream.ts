"use client";

import { useEffect } from "react";
import { API_BASE } from "@/lib/api";
import { getAuthToken } from "@/lib/auth";
import { AgentEvent, useKutumbStore } from "@/lib/store";

const REFRESH_THROTTLE_MS = 22_000; // Prevent excessive polling; keep SSE event-driven & calm
const REPLAY_QUIET_WINDOW_MS = 2_000; // Ignore initial 40-event replay burst on connect

export function useEventStream() {
  useEffect(() => {
    let es: EventSource | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let refreshTimer: ReturnType<typeof setTimeout> | null = null;
    let closed = false;
    let openedAtMs = 0;
    let lastRefreshMs = 0;

    const triggerThrottledRefresh = () => {
      if (closed) return;
      const now = Date.now();
      // Ignore the initial SSE replay burst because we already fetch once on mount
      if (now - openedAtMs < REPLAY_QUIET_WINDOW_MS) return;
      const elapsed = now - lastRefreshMs;
      if (elapsed >= REFRESH_THROTTLE_MS) {
        lastRefreshMs = now;
        useKutumbStore.getState().refreshAll();
        return;
      }
      if (!refreshTimer) {
        refreshTimer = setTimeout(() => {
          refreshTimer = null;
          if (!closed) {
            lastRefreshMs = Date.now();
            useKutumbStore.getState().refreshAll();
          }
        }, Math.max(1500, REFRESH_THROTTLE_MS - elapsed));
      }
    };

    const connect = () => {
      if (closed) return;
      openedAtMs = Date.now();
      const tok = getAuthToken();
      const tokenQuery = tok ? `&token=${encodeURIComponent(tok)}` : "";
      es = new EventSource(`${API_BASE}/api/events?replay=40${tokenQuery}`);

      es.onopen = () => {
        openedAtMs = Date.now();
        useKutumbStore.getState().setSseConnected(true);
      };

      es.addEventListener("agent_event", (ev: MessageEvent) => {
        try {
          const parsed = JSON.parse(ev.data) as AgentEvent;
          useKutumbStore.getState().pushEvent(parsed);
          if (parsed.node_ids && parsed.node_ids.length > 0) {
            triggerThrottledRefresh();
          }
        } catch {
          // ignore malformed chunk
        }
      });

      es.onerror = () => {
        useKutumbStore.getState().setSseConnected(false);
        es?.close();
        if (!closed) {
          reconnectTimer = setTimeout(connect, 5000);
        }
      };
    };

    // Single initial hydrate on mount
    lastRefreshMs = Date.now();
    useKutumbStore.getState().refreshAll();
    connect();

    return () => {
      closed = true;
      es?.close();
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (refreshTimer) clearTimeout(refreshTimer);
    };
  }, []);
}
