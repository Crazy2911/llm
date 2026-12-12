"use client";

import { useEffect } from "react";
import { API_BASE } from "@/lib/api";
import { AgentEvent, useKutumbStore } from "@/lib/store";

export function useEventStream() {
  const pushEvent = useKutumbStore((s) => s.pushEvent);
  const setSseConnected = useKutumbStore((s) => s.setSseConnected);
  const refreshAll = useKutumbStore((s) => s.refreshAll);

  useEffect(() => {
    let es: EventSource | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let refreshTimer: ReturnType<typeof setTimeout> | null = null;
    let closed = false;

    const scheduleRefresh = () => {
      if (refreshTimer) clearTimeout(refreshTimer);
      refreshTimer = setTimeout(() => {
        refreshAll();
      }, 350);
    };

    const connect = () => {
      if (closed) return;
      es = new EventSource(`${API_BASE}/api/events?replay=40`);

      es.onopen = () => {
        setSseConnected(true);
      };

      es.addEventListener("agent_event", (ev: MessageEvent) => {
        try {
          const parsed = JSON.parse(ev.data) as AgentEvent;
          pushEvent(parsed);
          if (parsed.node_ids && parsed.node_ids.length > 0) {
            scheduleRefresh();
          }
        } catch {
          // ignore malformed chunk
        }
      });

      es.onerror = () => {
        setSseConnected(false);
        es?.close();
        if (!closed) {
          reconnectTimer = setTimeout(connect, 2500);
        }
      };
    };

    refreshAll();
    connect();

    return () => {
      closed = true;
      es?.close();
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (refreshTimer) clearTimeout(refreshTimer);
    };
  }, [pushEvent, setSseConnected, refreshAll]);
}
