"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CloudSun, Flame, RefreshCw } from "lucide-react";
import { apiGet } from "@/lib/api";
import { useKutumbStore } from "@/lib/store";

export default function VayuMapPanel() {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<any>(null);

  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const loadVayu = async (heatOverride = false) => {
    setBusy(true);
    try {
      const res = await apiGet<any>(`/api/vayu/status?demo_heat_override=${heatOverride}`);
      setData(res);
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    loadVayu(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!data || !mapContainerRef.current) return;
    let cancelled = false;

    import("leaflet").then((L) => {
      if (cancelled || !mapContainerRef.current) return;
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
      const parent = data.parent_location;
      const eng = data.engineer_location;
      const map = L.map(mapContainerRef.current).setView([parent.lat, parent.lon], 6);
      mapInstanceRef.current = map;

      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 18,
      }).addTo(map);
      // Apply clean CSS dark-mode filter directly to OpenStreetMap tile pane (zero CARTO API key watermark!)
      const tilePane = map.getPane("tilePane");
      if (tilePane) {
        tilePane.style.filter = "invert(100%) hue-rotate(180deg) brightness(95%) contrast(90%)";
      }

      // Parent marker (Vijayawada)
      L.circleMarker([parent.lat, parent.lon], {
        radius: 10,
        color: parent.temperature_c >= 40 ? "#ef4444" : "#f59e0b",
        fillColor: parent.temperature_c >= 40 ? "#ef4444" : "#f59e0b",
        fillOpacity: 0.75,
      })
        .addTo(map)
        .bindPopup(
          `<b>Savitri Devi — ${parent.city}</b><br/>Temp: ${parent.temperature_c}°C | PM2.5: ${parent.pm2_5} | AQI: ${parent.us_aqi}`
        )
        .openPopup();

      // Engineer marker (Bengaluru)
      L.circleMarker([eng.lat, eng.lon], {
        radius: 8,
        color: "#10b981",
        fillColor: "#10b981",
        fillOpacity: 0.75,
      })
        .addTo(map)
        .bindPopup(`<b>Rahul & Aarav — ${eng.city}</b><br/>Temp: ${eng.temperature_c}°C | AQI: ${eng.us_aqi}`);

      // GDACS hazard markers
      for (const ev of data.gdacs_events || []) {
        const clr =
          String(ev.alert_level).toLowerCase() === "red"
            ? "#ef4444"
            : String(ev.alert_level).toLowerCase() === "orange"
            ? "#f97316"
            : "#22d3ee";
        L.circle([ev.lat, ev.lon], {
          radius: 45000,
          color: clr,
          fillColor: clr,
          fillOpacity: 0.22,
        })
          .addTo(map)
          .bindPopup(`<b>GDACS ${ev.alert_level}: ${ev.event_name}</b><br/>${ev.distance_km} km from Vijayawada`);
      }
    });

    return () => {
      cancelled = true;
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, [data]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <CloudSun className="h-4 w-4 text-sky-400" />
          Live Open-Meteo Weather & Air Quality + UN GDACS Global Disasters cross-referenced with Family Meds & Conditions.
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => loadVayu(false)}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            Poll Live APIs
          </button>
          <button
            onClick={() => loadVayu(true)}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-amber-500"
          >
            <Flame className="h-3.5 w-3.5" />
            Trigger 41.2°C Heatwave Scenario
          </button>
        </div>
      </div>

      {/* Live Map */}
      <div
        ref={mapContainerRef}
        className="h-[270px] w-full overflow-hidden rounded-2xl border border-slate-800"
      />

      {data && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
            <div className="rounded-xl border border-amber-500/30 bg-slate-900/70 p-3">
              <div className="font-bold text-amber-300">{data.parent_location.city} (Savitri Devi)</div>
              <div className="mt-1 text-slate-200">
                Temp: <strong>{data.parent_location.temperature_c}°C</strong> (Feels {data.parent_location.apparent_temperature_c}°C) •
                PM2.5: <strong>{data.parent_location.pm2_5} µg/m³</strong> • AQI: <strong>{data.parent_location.us_aqi}</strong>
              </div>
              <div className="mt-1 font-mono text-[10px] text-slate-400">{data.parent_location.source}</div>
            </div>
            <div className="rounded-xl border border-emerald-500/30 bg-slate-900/70 p-3">
              <div className="font-bold text-emerald-300">{data.engineer_location.city} (Rahul & Aarav)</div>
              <div className="mt-1 text-slate-200">
                Temp: <strong>{data.engineer_location.temperature_c}°C</strong> • PM2.5: <strong>{data.engineer_location.pm2_5}</strong> •
                AQI: <strong>{data.engineer_location.us_aqi}</strong>
              </div>
              <div className="mt-1 font-mono text-[10px] text-slate-400">{data.engineer_location.source}</div>
            </div>
          </div>

          {(data.personalized_risks || []).map((r: any) => (
            <div
              key={r.id}
              className={`rounded-xl border p-3 text-xs ${
                r.severity === "RED"
                  ? "border-rose-500/50 bg-rose-950/40 text-rose-100"
                  : "border-amber-500/40 bg-amber-950/30 text-amber-100"
              }`}
            >
              <div className="flex items-center gap-1.5 font-bold">
                <AlertTriangle className="h-4 w-4" />
                Graph-Personalized Risk: {r.title}
              </div>
              <p className="mt-1">{r.detail}</p>
              <p className="mt-1 font-semibold text-cyan-200">Action: {r.action}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
