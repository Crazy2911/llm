export type PoseTabMode = 'amma' | 'aarav';

export type AmmaSimState = 'walking' | 'falling';
export type AaravSimState = 'upright' | 'slouch' | 'kidsfit';

export interface JointPoint {
  x: number; // Normalized 0..1 across canvas width
  y: number; // Normalized 0..1 across canvas height
}

export interface PoseSkeleton {
  head: JointPoint;
  neck: JointPoint;
  leftShoulder: JointPoint;
  rightShoulder: JointPoint;
  leftElbow: JointPoint;
  rightElbow: JointPoint;
  leftWrist: JointPoint;
  rightWrist: JointPoint;
  midSpine: JointPoint;
  hipCenter: JointPoint;
  leftHip: JointPoint;
  rightHip: JointPoint;
  leftKnee: JointPoint;
  rightKnee: JointPoint;
  leftAnkle: JointPoint;
  rightAnkle: JointPoint;
  /** Additional subtle MediaPipe 33-point face/hand/foot landmarks for visual fidelity */
  extraLandmarks: JointPoint[];
}

export interface BoundingBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export type AmmaAlertPhase = 'MONITORING' | 'FALL DETECTED' | '10s VOICE CHECK-IN';

export interface AmmaPoseFrame {
  skeleton: PoseSkeleton;
  bbox: BoundingBox;
  torsoTiltDeg: number;
  aspectRatio: number;
  floorStillnessSec: number;
  phase: AmmaAlertPhase;
  stageLabel: string;
  accentHex: string;
  fallProgress: number; // 0..1
}

export interface AaravPoseFrame {
  skeleton: PoseSkeleton;
  bbox: BoundingBox;
  viewType: 'side_desk' | 'front_kidsfit';
  spineTiltDeg: number;
  postureScore: number;
  isSlouching: boolean;
  repsCompleted: number;
  starsEarned: number;
  coachingCue: string;
  accentHex: string;
}

export const SKELETON_BONES: Array<[keyof Omit<PoseSkeleton, 'extraLandmarks'>, keyof Omit<PoseSkeleton, 'extraLandmarks'>]> = [
  ['head', 'neck'],
  ['neck', 'leftShoulder'],
  ['neck', 'rightShoulder'],
  ['leftShoulder', 'rightShoulder'],
  ['leftShoulder', 'leftElbow'],
  ['leftElbow', 'leftWrist'],
  ['rightShoulder', 'rightElbow'],
  ['rightElbow', 'rightWrist'],
  ['neck', 'midSpine'],
  ['midSpine', 'hipCenter'],
  ['hipCenter', 'leftHip'],
  ['hipCenter', 'rightHip'],
  ['leftHip', 'rightHip'],
  ['leftHip', 'leftKnee'],
  ['leftKnee', 'leftAnkle'],
  ['rightHip', 'rightKnee'],
  ['rightKnee', 'rightAnkle'],
];

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp((x - edge0) / (edge1 - edge0), 0, 1);
  return t * t * (3 - 2 * t);
}

function computeBBox(skeleton: PoseSkeleton, padX = 0.035, padY = 0.04): BoundingBox {
  const pts: JointPoint[] = [
    skeleton.head,
    skeleton.neck,
    skeleton.leftShoulder,
    skeleton.rightShoulder,
    skeleton.leftElbow,
    skeleton.rightElbow,
    skeleton.leftWrist,
    skeleton.rightWrist,
    skeleton.hipCenter,
    skeleton.leftHip,
    skeleton.rightHip,
    skeleton.leftKnee,
    skeleton.rightKnee,
    skeleton.leftAnkle,
    skeleton.rightAnkle,
  ];
  let minX = 1;
  let maxX = 0;
  let minY = 1;
  let maxY = 0;
  for (const p of pts) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  return {
    x: clamp(minX - padX, 0.04, 0.96),
    y: clamp(minY - padY, 0.06, 0.92),
    w: Math.max(0.06, maxX - minX + padX * 2),
    h: Math.max(0.06, maxY - minY + padY * 2),
  };
}

function buildExtraLandmarks(s: Omit<PoseSkeleton, 'extraLandmarks'>): JointPoint[] {
  // Adds subtle MediaPipe 33-point landmarks (eyes, ears, mouth, fingers, heels/toes)
  return [
    { x: s.head.x - 0.011, y: s.head.y - 0.008 }, // left eye
    { x: s.head.x + 0.011, y: s.head.y - 0.008 }, // right eye
    { x: s.head.x - 0.02, y: s.head.y }, // left ear
    { x: s.head.x + 0.02, y: s.head.y }, // right ear
    { x: s.head.x, y: s.head.y + 0.014 }, // mouth
    { x: s.leftWrist.x - 0.012, y: s.leftWrist.y + 0.012 }, // left pinky
    { x: s.leftWrist.x + 0.006, y: s.leftWrist.y + 0.016 }, // left index
    { x: s.rightWrist.x + 0.012, y: s.rightWrist.y + 0.012 }, // right pinky
    { x: s.rightWrist.x - 0.006, y: s.rightWrist.y + 0.016 }, // right index
    { x: s.leftAnkle.x - 0.015, y: s.leftAnkle.y + 0.012 }, // left heel
    { x: s.leftAnkle.x + 0.018, y: s.leftAnkle.y + 0.014 }, // left foot index
    { x: s.rightAnkle.x - 0.015, y: s.rightAnkle.y + 0.012 }, // right heel
    { x: s.rightAnkle.x + 0.018, y: s.rightAnkle.y + 0.014 }, // right foot index
  ];
}

/**
 * Computes Amma's articulated 2D pose and live fall telemetry.
 * - Walking: continuous smooth gait across the room floor.
 * - Falling: 3-second kinematic sequence:
 *   0.0s - 0.6s: normal walk
 *   0.6s - 1.35s: slip & forward stumble
 *   1.35s - 2.15s: horizontal collapse onto floor
 *   2.15s+: stillness detection climbs smoothly (0.0s -> 3.5s+)
 */
export function computeAmmaPoseFrame(
  mode: AmmaSimState,
  elapsedSec: number,
  fallElapsedSec: number
): AmmaPoseFrame {
  if (mode === 'walking') {
    const walkX = 0.5 + Math.sin(elapsedSec * 0.55) * 0.14;
    const step = elapsedSec * 3.8;
    const stride = Math.sin(step);
    const bounce = Math.abs(Math.cos(step)) * 0.012;
    const baseY = 0.81;

    const hipY = baseY - 0.31 - bounce;
    const torsoTiltRad = 0.07 + Math.sin(step * 0.5) * 0.018; // ~4 deg
    const neckX = walkX + Math.sin(torsoTiltRad) * 0.18;
    const neckY = hipY - Math.cos(torsoTiltRad) * 0.19;

    const base: Omit<PoseSkeleton, 'extraLandmarks'> = {
      head: { x: neckX + 0.004, y: neckY - 0.055 },
      neck: { x: neckX, y: neckY },
      leftShoulder: { x: neckX - 0.044, y: neckY + 0.012 },
      rightShoulder: { x: neckX + 0.044, y: neckY + 0.012 },
      leftElbow: { x: neckX - 0.054 - stride * 0.025, y: neckY + 0.105 },
      rightElbow: { x: neckX + 0.054 + stride * 0.025, y: neckY + 0.105 },
      leftWrist: { x: neckX - 0.045 - stride * 0.045, y: neckY + 0.195 - Math.max(0, stride) * 0.015 },
      rightWrist: { x: neckX + 0.045 + stride * 0.045, y: neckY + 0.195 - Math.max(0, -stride) * 0.015 },
      midSpine: { x: lerp(walkX, neckX, 0.5), y: lerp(hipY, neckY, 0.5) },
      hipCenter: { x: walkX, y: hipY },
      leftHip: { x: walkX - 0.032, y: hipY + 0.008 },
      rightHip: { x: walkX + 0.032, y: hipY + 0.008 },
      leftKnee: { x: walkX - 0.026 + stride * 0.042, y: hipY + 0.155 - Math.max(0, stride) * 0.02 },
      rightKnee: { x: walkX + 0.026 - stride * 0.042, y: hipY + 0.155 - Math.max(0, -stride) * 0.02 },
      leftAnkle: { x: walkX - 0.028 + stride * 0.068, y: baseY - Math.max(0, stride) * 0.025 },
      rightAnkle: { x: walkX + 0.028 - stride * 0.068, y: baseY - Math.max(0, -stride) * 0.025 },
    };

    const skeleton: PoseSkeleton = { ...base, extraLandmarks: buildExtraLandmarks(base) };
    const bbox = computeBBox(skeleton);
    const torsoTiltDeg = Number((4.0 + Math.sin(step * 0.5) * 0.8).toFixed(1));
    const aspectRatio = Number((0.46 + Math.abs(stride) * 0.04).toFixed(2));

    return {
      skeleton,
      bbox,
      torsoTiltDeg,
      aspectRatio,
      floorStillnessSec: 0,
      phase: 'MONITORING',
      stageLabel: 'Normal Gait • Balance Stable',
      accentHex: '#10b981',
      fallProgress: 0,
    };
  }

  // Falling 3-second kinematic timeline + stillness hold
  const t = Math.max(0, fallElapsedSec);
  const stumbleT = smoothstep(0.45, 1.3, t);
  const collapseT = smoothstep(1.2, 2.25, t);
  const settleT = smoothstep(2.15, 2.7, t);

  const floorY = 0.82;
  const anchorX = lerp(0.42, 0.52, collapseT);

  // Standing pose -> Stumble -> Horizontal floor collapse
  const torsoAngleDeg = lerp(4, 28, stumbleT) + lerp(0, 54, collapseT); // 4° -> 82°
  const angleRad = (torsoAngleDeg * Math.PI) / 180;

  const hipX = lerp(anchorX - 0.02, anchorX - 0.05, collapseT);
  const hipY = lerp(floorY - 0.31, floorY - 0.045, collapseT) + Math.sin(stumbleT * Math.PI) * 0.04;

  const torsoLen = 0.21;
  const neckX = hipX + Math.sin(angleRad) * torsoLen;
  const neckY = hipY - Math.cos(angleRad) * torsoLen;

  const headX = neckX + Math.sin(angleRad) * 0.062;
  const headY = clamp(neckY - Math.cos(angleRad) * 0.062, 0.14, floorY - 0.025);

  const shoulderSpread = lerp(0.042, 0.022, collapseT);
  const armFlail = Math.sin(stumbleT * Math.PI) * 0.09;

  const base: Omit<PoseSkeleton, 'extraLandmarks'> = {
    head: { x: headX, y: headY },
    neck: { x: neckX, y: neckY },
    leftShoulder: { x: neckX - shoulderSpread, y: neckY - 0.012 * collapseT + 0.01 * (1 - collapseT) },
    rightShoulder: { x: neckX + shoulderSpread * 0.7, y: neckY + 0.024 * collapseT + 0.01 * (1 - collapseT) },
    leftElbow: {
      x: lerp(neckX - 0.055, neckX + 0.04, collapseT) - armFlail * 0.6,
      y: lerp(neckY + 0.09, floorY - 0.075, collapseT) - armFlail,
    },
    rightElbow: {
      x: lerp(neckX + 0.06, neckX + 0.07, collapseT) + armFlail * 0.7,
      y: lerp(neckY + 0.09, floorY - 0.025, collapseT) - armFlail * 0.4,
    },
    leftWrist: {
      x: lerp(neckX - 0.05, neckX + 0.105, collapseT) - armFlail,
      y: lerp(neckY + 0.18, floorY - 0.03, collapseT) - armFlail * 1.1,
    },
    rightWrist: {
      x: lerp(neckX + 0.065, neckX + 0.135, collapseT) + armFlail,
      y: lerp(neckY + 0.18, floorY - 0.01, collapseT) - armFlail * 0.3,
    },
    midSpine: { x: lerp(hipX, neckX, 0.5), y: lerp(hipY, neckY, 0.5) },
    hipCenter: { x: hipX, y: hipY },
    leftHip: { x: hipX - 0.024 * (1 - collapseT * 0.5), y: hipY - 0.016 * collapseT },
    rightHip: { x: hipX + 0.024 * (1 - collapseT * 0.5), y: hipY + 0.016 * collapseT },
    leftKnee: {
      x: lerp(hipX - 0.03, hipX - 0.12, collapseT),
      y: lerp(hipY + 0.15, floorY - 0.065, collapseT),
    },
    rightKnee: {
      x: lerp(hipX + 0.035, hipX - 0.11, collapseT),
      y: lerp(hipY + 0.15, floorY - 0.02, collapseT),
    },
    leftAnkle: {
      x: lerp(hipX - 0.035, hipX - 0.225, collapseT),
      y: lerp(floorY, floorY - 0.03, collapseT),
    },
    rightAnkle: {
      x: lerp(hipX + 0.04, hipX - 0.205, collapseT),
      y: lerp(floorY, floorY - 0.008, collapseT),
    },
  };

  const skeleton: PoseSkeleton = { ...base, extraLandmarks: buildExtraLandmarks(base) };
  const bbox = computeBBox(skeleton, 0.03, 0.035);

  const floorStillnessSec = t <= 2.25 ? 0 : Number(Math.min(12, t - 2.25).toFixed(1));
  const aspectRatio = Number(lerp(0.46, 1.88, Math.max(collapseT, settleT * 0.95)).toFixed(2));
  const torsoTiltRounded = Number(torsoAngleDeg.toFixed(1));

  let phase: AmmaAlertPhase = 'MONITORING';
  let stageLabel = 'Walking • Balance Stable';
  let accentHex = '#10b981';

  if (t >= 0.5 && t < 1.55) {
    phase = 'MONITORING';
    stageLabel = 'Slip Instability Detected';
    accentHex = '#f59e0b';
  } else if (t >= 1.55 && t < 3.0) {
    phase = 'FALL DETECTED';
    stageLabel = 'Horizontal Impact Confirmed';
    accentHex = '#ef4444';
  } else if (t >= 3.0) {
    phase = '10s VOICE CHECK-IN';
    stageLabel = 'Floor Stillness > 0.7s • Escalating Check-In';
    accentHex = '#ef4444';
  }

  return {
    skeleton,
    bbox,
    torsoTiltDeg: torsoTiltRounded,
    aspectRatio,
    floorStillnessSec,
    phase,
    stageLabel,
    accentHex,
    fallProgress: clamp(t / 3.0, 0, 1),
  };
}

/**
 * Computes Aarav's kid-proportioned pose for Upright Study, Desk Slouch, and KidsFit Jumping Jacks.
 */
export function computeAaravPoseFrame(
  mode: AaravSimState,
  elapsedSec: number,
  kidsFitElapsedSec: number
): AaravPoseFrame {
  if (mode === 'upright' || mode === 'slouch') {
    const isSlouch = mode === 'slouch';
    const breathe = Math.sin(elapsedSec * 2.1) * 0.005;

    // Side-view seated at a study desk on the right (facing right toward desk)
    const hipX = 0.43;
    const hipY = 0.65;
    const targetDeg = isSlouch ? 29.0 : 7.0;
    const liveTiltDeg = Number((targetDeg + Math.sin(elapsedSec * 1.4) * 0.9).toFixed(1));
    const tiltRad = (liveTiltDeg * Math.PI) / 180;

    const torsoLen = 0.195;
    const neckX = hipX + Math.sin(tiltRad) * torsoLen;
    const neckY = hipY - Math.cos(tiltRad) * torsoLen + breathe;

    // Forward head crane when slouching
    const headForward = isSlouch ? 0.036 : 0.008;
    const headX = neckX + headForward;
    const headY = neckY - (isSlouch ? 0.044 : 0.056);

    const deskTopY = 0.57;

    const base: Omit<PoseSkeleton, 'extraLandmarks'> = {
      head: { x: headX, y: headY },
      neck: { x: neckX, y: neckY },
      leftShoulder: { x: neckX - 0.012, y: neckY + 0.014 },
      rightShoulder: { x: neckX + 0.014, y: neckY + 0.018 },
      leftElbow: { x: neckX + (isSlouch ? 0.045 : 0.055), y: deskTopY - 0.015 },
      rightElbow: { x: neckX + (isSlouch ? 0.065 : 0.075), y: deskTopY - 0.008 },
      leftWrist: { x: neckX + (isSlouch ? 0.115 : 0.13), y: deskTopY - 0.018 },
      rightWrist: { x: neckX + (isSlouch ? 0.135 : 0.148), y: deskTopY - 0.012 },
      midSpine: {
        x: lerp(hipX, neckX, 0.5) - (isSlouch ? 0.018 : 0.003),
        y: lerp(hipY, neckY, 0.5),
      },
      hipCenter: { x: hipX, y: hipY },
      leftHip: { x: hipX - 0.01, y: hipY },
      rightHip: { x: hipX + 0.01, y: hipY + 0.005 },
      leftKnee: { x: hipX + 0.115, y: hipY + 0.008 },
      rightKnee: { x: hipX + 0.125, y: hipY + 0.016 },
      leftAnkle: { x: hipX + 0.11, y: 0.81 },
      rightAnkle: { x: hipX + 0.124, y: 0.815 },
    };

    const skeleton: PoseSkeleton = { ...base, extraLandmarks: buildExtraLandmarks(base) };
    const bbox = computeBBox(skeleton, 0.04, 0.04);

    return {
      skeleton,
      bbox,
      viewType: 'side_desk',
      spineTiltDeg: liveTiltDeg,
      postureScore: isSlouch ? 58 : 94,
      isSlouching: isSlouch,
      repsCompleted: 0,
      starsEarned: isSlouch ? 2 : 4,
      coachingCue: isSlouch
        ? 'Sit tall like a rocket, Aarav!'
        : 'Great spine alignment!',
      accentHex: isSlouch ? '#f59e0b' : '#10b981',
    };
  }

  // Front-view KidsFit Stretch / Jumping Jacks
  // Each full jumping jack takes 1.25 seconds
  const cyclePeriod = 1.25;
  const cyclePos = (kidsFitElapsedSec % cyclePeriod) / cyclePeriod;
  const jackPhase = Math.sin(cyclePos * Math.PI); // 0 -> 1 -> 0 smoothly
  const repsCompleted = Math.floor(kidsFitElapsedSec / cyclePeriod);
  const starsEarned = Math.min(5, 1 + Math.floor(repsCompleted / 2));

  const cx = 0.5;
  const jumpLift = Math.pow(jackPhase, 1.3) * 0.055;
  const floorY = 0.82 - jumpLift;
  const hipY = floorY - 0.25;
  const neckY = hipY - 0.16;

  // Arms swing from sides (down) up overhead into clap
  const armAngle = lerp(1.32, -1.22, jackPhase); // rad from horizontal
  const upperArm = 0.078;
  const lowerArm = 0.075;

  const lShoulder = { x: cx - 0.045, y: neckY + 0.012 };
  const rShoulder = { x: cx + 0.045, y: neckY + 0.012 };

  const lElbow = {
    x: lShoulder.x - Math.cos(armAngle) * upperArm,
    y: lShoulder.y + Math.sin(armAngle) * upperArm,
  };
  const rElbow = {
    x: rShoulder.x + Math.cos(armAngle) * upperArm,
    y: rShoulder.y + Math.sin(armAngle) * upperArm,
  };

  const forearmBend = lerp(0.15, -0.45, jackPhase);
  const lWrist = {
    x: lElbow.x - Math.cos(armAngle + forearmBend) * lowerArm,
    y: lElbow.y + Math.sin(armAngle + forearmBend) * lowerArm,
  };
  const rWrist = {
    x: rElbow.x + Math.cos(armAngle + forearmBend) * lowerArm,
    y: rElbow.y + Math.sin(armAngle + forearmBend) * lowerArm,
  };

  // Legs abduct outward smoothly
  const legSpread = lerp(0.025, 0.115, jackPhase);

  const base: Omit<PoseSkeleton, 'extraLandmarks'> = {
    head: { x: cx, y: neckY - 0.052 },
    neck: { x: cx, y: neckY },
    leftShoulder: lShoulder,
    rightShoulder: rShoulder,
    leftElbow: lElbow,
    rightElbow: rElbow,
    leftWrist: lWrist,
    rightWrist: rWrist,
    midSpine: { x: cx, y: lerp(hipY, neckY, 0.5) },
    hipCenter: { x: cx, y: hipY },
    leftHip: { x: cx - 0.03, y: hipY + 0.005 },
    rightHip: { x: cx + 0.03, y: hipY + 0.005 },
    leftKnee: { x: cx - 0.03 - legSpread * 0.55, y: hipY + 0.125 },
    rightKnee: { x: cx + 0.03 + legSpread * 0.55, y: hipY + 0.125 },
    leftAnkle: { x: cx - 0.03 - legSpread, y: floorY },
    rightAnkle: { x: cx + 0.03 + legSpread, y: floorY },
  };

  const skeleton: PoseSkeleton = { ...base, extraLandmarks: buildExtraLandmarks(base) };
  const bbox = computeBBox(skeleton, 0.035, 0.035);

  const cue =
    repsCompleted >= 4
      ? 'Superstar energy, Aarav! Keep going!'
      : 'Awesome jumping jacks! Arms high!';

  return {
    skeleton,
    bbox,
    viewType: 'front_kidsfit',
    spineTiltDeg: Number((3.2 + Math.abs(Math.sin(elapsedSec * 2)) * 1.4).toFixed(1)),
    postureScore: 97,
    isSlouching: false,
    repsCompleted,
    starsEarned,
    coachingCue: cue,
    accentHex: '#06b6d4',
  };
}
