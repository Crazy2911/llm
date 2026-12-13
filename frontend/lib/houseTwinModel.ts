export type FallRoomId = 'living' | 'bathroom' | 'kitchen';

export type TwinScenario = 'patrol' | 'amma_fall' | 'aarav_posture';

export interface Vec2 {
  x: number;
  z: number;
}

export interface RoomDefinition {
  id: 'living' | 'kitchen' | 'bedroom' | 'bathroom' | 'study' | 'entry';
  label: string;
  shortLabel: string;
  bounds: { x: number; z: number; w: number; d: number };
  floorTint: number;
  labelOffset: { x: number; z: number };
}

export interface CameraMarker {
  id: string;
  label: string;
  position: { x: number; y: number; z: number };
  lookAt: { x: number; y: number; z: number };
  fovAngleRad: number;
  range: number;
  color: number;
}

export interface RescueTelemetry {
  roomId: FallRoomId;
  roomLabel: string;
  distanceMeters: number;
  summaryLine: string;
  responders: string;
  waypoints: Vec2[];
  fallSpot: Vec2;
  fallHeadingRad: number;
}

/**
 * Kanuru House Architectural Cutaway Layout (12m x 9m footprint centered at 0,0)
 * X: -6.0 (West) to +6.0 (East)
 * Z: -4.5 (North / Back) to +4.5 (South / Front Main Entry + Balcony)
 *
 * Room layout:
 * - South-West / Center-South: Living Room (-6..1.5, 0..4.5) with Balcony strip on South-West and Main Entry Door at (0.2, 4.5)
 * - North-West: Amma's Bedroom (-6..-1.5, -4.5..0)
 * - North-Center: Bathroom (-1.5..1.5, -4.5..-1.2) with hallway corridor (-1.5..1.5, -1.2..0)
 * - North-East: Kitchen (1.5..6.0, -4.5..0)
 * - South-East: Aarav's Study / Play Corner (1.5..6.0, 0..4.5)
 */
export const HOUSE_ROOMS: RoomDefinition[] = [
  {
    id: 'living',
    label: 'Living Room',
    shortLabel: 'LIVING ROOM',
    bounds: { x: -2.25, z: 2.25, w: 7.5, d: 4.5 },
    floorTint: 0x162235,
    labelOffset: { x: -4.15, z: 3.15 },
  },
  {
    id: 'kitchen',
    label: 'Kitchen',
    shortLabel: 'KITCHEN',
    bounds: { x: 3.75, z: -2.25, w: 4.5, d: 4.5 },
    floorTint: 0x182538,
    labelOffset: { x: 3.55, z: -3.35 },
  },
  {
    id: 'bedroom',
    label: "Amma's Bedroom",
    shortLabel: "AMMA'S BEDROOM",
    bounds: { x: -3.75, z: -2.25, w: 4.5, d: 4.5 },
    floorTint: 0x172033,
    labelOffset: { x: -4.05, z: -3.35 },
  },
  {
    id: 'bathroom',
    label: 'Bathroom (Wet Zone)',
    shortLabel: 'BATHROOM',
    bounds: { x: 0.0, z: -2.85, w: 3.0, d: 3.3 },
    floorTint: 0x112b3c,
    labelOffset: { x: 0.0, z: -3.55 },
  },
  {
    id: 'study',
    label: "Aarav's Study / Play Corner",
    shortLabel: "AARAV'S STUDY",
    bounds: { x: 3.75, z: 2.25, w: 4.5, d: 4.5 },
    floorTint: 0x142636,
    labelOffset: { x: 3.15, z: 3.65 },
  },
];

export const MAIN_ENTRY_DOOR: Vec2 = { x: 0.1, z: 4.5 };

export const CCTV_MARKERS: CameraMarker[] = [
  {
    id: 'CAM-01',
    label: 'CAM-01 Living',
    position: { x: -5.75, y: 2.05, z: 4.25 },
    lookAt: { x: -1.5, y: 0.2, z: 1.4 },
    fovAngleRad: 0.62,
    range: 4.6,
    color: 0x06b6d4,
  },
  {
    id: 'CAM-02',
    label: 'CAM-02 Kitchen',
    position: { x: 5.75, y: 2.05, z: -4.25 },
    lookAt: { x: 2.8, y: 0.2, z: -1.5 },
    fovAngleRad: 0.58,
    range: 4.1,
    color: 0x10b981,
  },
  {
    id: 'CAM-03',
    label: 'CAM-03 Study',
    position: { x: 5.75, y: 2.05, z: 4.25 },
    lookAt: { x: 3.2, y: 0.3, z: 1.8 },
    fovAngleRad: 0.58,
    range: 4.0,
    color: 0x06b6d4,
  },
];

export const AMMA_PATROL_WAYPOINTS: Vec2[] = [
  { x: -1.6, z: 2.3 },
  { x: 0.4, z: 1.5 },
  { x: 1.2, z: -0.4 },
  { x: 2.9, z: -1.2 },
  { x: 3.2, z: -2.1 },
  { x: 2.6, z: -0.8 },
  { x: 0.5, z: 0.4 },
  { x: -1.9, z: 1.2 },
];

export const AARAV_STUDY_POS: Vec2 = { x: 4.25, z: 1.85 };

const RESCUE_CONFIGS: Record<FallRoomId, Omit<RescueTelemetry, 'summaryLine'>> = {
  living: {
    roomId: 'living',
    roomLabel: 'Living Room',
    distanceMeters: 6.4,
    responders: 'Ramesh Uncle & Rahul',
    fallSpot: { x: -2.2, z: 1.55 },
    fallHeadingRad: 0.45,
    waypoints: [
      { x: 0.1, z: 4.5 },
      { x: 0.1, z: 3.15 },
      { x: -0.95, z: 2.35 },
      { x: -2.2, z: 1.55 },
    ],
  },
  kitchen: {
    roomId: 'kitchen',
    roomLabel: 'Kitchen',
    distanceMeters: 8.6,
    responders: 'Ramesh Uncle & Rahul',
    fallSpot: { x: 3.3, z: -1.9 },
    fallHeadingRad: -0.6,
    waypoints: [
      { x: 0.1, z: 4.5 },
      { x: 0.1, z: 2.4 },
      { x: 0.85, z: 0.2 },
      { x: 1.8, z: -0.8 },
      { x: 3.3, z: -1.9 },
    ],
  },
  bathroom: {
    roomId: 'bathroom',
    roomLabel: 'Bathroom',
    distanceMeters: 9.2,
    responders: 'Ramesh Uncle & Rahul',
    fallSpot: { x: 0.0, z: -2.55 },
    fallHeadingRad: 1.3,
    waypoints: [
      { x: 0.1, z: 4.5 },
      { x: 0.1, z: 2.2 },
      { x: 0.05, z: -0.4 },
      { x: 0.0, z: -1.35 },
      { x: 0.0, z: -2.55 },
    ],
  },
};

export function getRescueTelemetry(roomId: FallRoomId): RescueTelemetry {
  const cfg = RESCUE_CONFIGS[roomId];
  return {
    ...cfg,
    summaryLine: `Target: ${cfg.roomLabel} • Path: ${cfg.distanceMeters.toFixed(1)}m from Main Door • Alerting ${cfg.responders}`,
  };
}

export function computePolylineLength(points: Vec2[]): number {
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const dx = points[i].x - points[i - 1].x;
    const dz = points[i].z - points[i - 1].z;
    total += Math.hypot(dx, dz);
  }
  return total;
}

/**
 * Samples a closed loop patrol path smoothly by normalized parameter t in [0, 1).
 */
export function sampleClosedPatrol(
  waypoints: Vec2[],
  tNorm: number
): { x: number; z: number; headingRad: number } {
  const n = waypoints.length;
  const wrapped = ((tNorm % 1) + 1) % 1;
  const scaled = wrapped * n;
  const idx = Math.floor(scaled) % n;
  const nextIdx = (idx + 1) % n;
  const frac = scaled - Math.floor(scaled);

  // Smoothstep easing on each segment keeps turns organic
  const smooth = frac * frac * (3 - 2 * frac);
  const a = waypoints[idx];
  const b = waypoints[nextIdx];
  const x = a.x + (b.x - a.x) * smooth;
  const z = a.z + (b.z - a.z) * smooth;
  const headingRad = Math.atan2(b.x - a.x, b.z - a.z);

  return { x, z, headingRad };
}

/**
 * Samples an open polyline at normalized progress u in [0, 1].
 */
export function samplePolyline(
  points: Vec2[],
  u: number
): { x: number; z: number; headingRad: number } {
  const clamped = Math.max(0, Math.min(1, u));
  const totalLen = computePolylineLength(points);
  if (totalLen <= 0.0001 || points.length < 2) {
    return { x: points[0]?.x ?? 0, z: points[0]?.z ?? 0, headingRad: 0 };
  }
  let targetDist = clamped * totalLen;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1];
    const b = points[i];
    const segLen = Math.hypot(b.x - a.x, b.z - a.z);
    if (targetDist <= segLen || i === points.length - 1) {
      const frac = segLen > 0 ? Math.min(1, targetDist / segLen) : 0;
      return {
        x: a.x + (b.x - a.x) * frac,
        z: a.z + (b.z - a.z) * frac,
        headingRad: Math.atan2(b.x - a.x, b.z - a.z),
      };
    }
    targetDist -= segLen;
  }
  const last = points[points.length - 1];
  return { x: last.x, z: last.z, headingRad: 0 };
}

export interface CameraPreset {
  position: [number, number, number];
  target: [number, number, number];
}

export function getCameraPresetForScenario(
  scenario: TwinScenario,
  fallRoom: FallRoomId
): CameraPreset {
  if (scenario === 'aarav_posture') {
    return {
      position: [8.4, 5.2, 6.8],
      target: [3.9, 0.75, 2.0],
    };
  }
  if (scenario === 'amma_fall') {
    const spot = RESCUE_CONFIGS[fallRoom].fallSpot;
    return {
      position: [spot.x + 5.8, 7.6, spot.z + 7.2],
      target: [spot.x * 0.65, 0.35, (spot.z + 1.4) * 0.55],
    };
  }
  // Overview architectural cutaway angle
  return {
    position: [0.5, 11.2, 12.2],
    target: [0.0, 0.2, 0.3],
  };
}
