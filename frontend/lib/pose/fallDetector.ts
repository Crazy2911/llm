export interface PoseLandmark {
  x: number;
  y: number;
  z: number;
  visibility?: number;
}

export type PostureState = "normal" | "slouching" | "fall";

export interface FallMetrics {
  torsoAngleDeg: number;
  bboxAspectRatio: number;
  hipVelocity: number;
  stillnessSec: number;
  slouchSec: number;
  postureState: PostureState;
  slouchDetected: boolean;
  fallDetected: boolean;
  statusReason: string;
}

export class FallDetectorState {
  private startTimeMs: number | null = null;
  private baselineHipY: number | null = null;
  private smoothAngle: number | null = null;
  private prevHipY: number | null = null;
  private prevTimeMs: number | null = null;
  private slouchSinceMs: number | null = null;
  private floorSinceMs: number | null = null;
  private slouchTriggered = false;
  private fallTriggered = false;

  reset() {
    this.startTimeMs = null;
    this.baselineHipY = null;
    this.smoothAngle = null;
    this.prevHipY = null;
    this.prevTimeMs = null;
    this.slouchSinceMs = null;
    this.floorSinceMs = null;
    this.slouchTriggered = false;
    this.fallTriggered = false;
  }

  evaluate(
    landmarks: PoseLandmark[],
    nowMs: number,
    videoWidth: number = 640,
    videoHeight: number = 360
  ): FallMetrics {
    if (this.startTimeMs === null) {
      this.startTimeMs = nowMs;
    }

    // MediaPipe Pose landmark indices: 7/8 ears, 11/12 shoulders, 23/24 hips
    const lSh = landmarks[11];
    const rSh = landmarks[12];
    const lHip = landmarks[23];
    const rHip = landmarks[24];
    const jointsOk =
      lSh &&
      rSh &&
      lHip &&
      rHip &&
      (lSh.visibility ?? 1) >= 0.5 &&
      (rSh.visibility ?? 1) >= 0.5 &&
      (lHip.visibility ?? 1) >= 0.5 &&
      (rHip.visibility ?? 1) >= 0.5;

    if (!jointsOk) {
      return {
        torsoAngleDeg: 0,
        bboxAspectRatio: 0.5,
        hipVelocity: 0,
        stillnessSec: 0,
        slouchSec: 0,
        postureState: "normal",
        slouchDetected: false,
        fallDetected: false,
        statusReason: "Waiting for clear upper-body pose...",
      };
    }

    const ar = Math.max(0.5, videoWidth / Math.max(videoHeight, 1));
    const shX = (lSh.x + rSh.x) / 2;
    const shY = (lSh.y + rSh.y) / 2;
    const hipX = (lHip.x + rHip.x) / 2;
    const hipY = (lHip.y + rHip.y) / 2;

    // Pixel-space torso angle relative to vertical (0° upright, 90° flat horizontal)
    const dxPx = Math.abs(shX - hipX) * ar;
    const dyPx = Math.abs(hipY - shY);
    const rawAngle = (Math.atan2(dxPx, Math.max(dyPx, 0.001)) * 180) / Math.PI;
    this.smoothAngle = this.smoothAngle === null ? rawAngle : 0.35 * rawAngle + 0.65 * this.smoothAngle;
    const torsoAngleDeg = this.smoothAngle;

    // Pixel-corrected bounding box width / height aspect ratio
    let minX = 1,
      maxX = 0,
      minY = 1,
      maxY = 0;
    for (const lm of landmarks) {
      if ((lm.visibility ?? 1) < 0.4) continue;
      if (lm.x < minX) minX = lm.x;
      if (lm.x > maxX) maxX = lm.x;
      if (lm.y < minY) minY = lm.y;
      if (lm.y > maxY) maxY = lm.y;
    }
    const bboxAspectRatio = ((maxX - minX) * ar) / Math.max(maxY - minY, 0.05);

    // Track standing/seated upright hip baseline for vertical drop confirmation
    if (torsoAngleDeg < 22 && (this.baselineHipY === null || hipY < this.baselineHipY)) {
      this.baselineHipY = this.baselineHipY === null ? hipY : 0.2 * hipY + 0.8 * this.baselineHipY;
    }
    const hipDropFromBaseline = this.baselineHipY !== null ? hipY - this.baselineHipY : 0;

    // Hip vertical velocity drop (normalized units / sec)
    let hipVelocity = 0;
    if (this.prevHipY !== null && this.prevTimeMs !== null && nowMs > this.prevTimeMs) {
      const dtSec = (nowMs - this.prevTimeMs) / 1000;
      if (dtSec > 0.005) {
        hipVelocity = ((hipY - this.prevHipY) / dtSec) * 2.5;
      }
    }
    this.prevHipY = hipY;
    this.prevTimeMs = nowMs;

    // 0.5-second warm-up window so MediaPipe locks onto skeleton before classifying
    const elapsedWarmupSec = (nowMs - this.startTimeMs) / 1000;
    if (elapsedWarmupSec < 0.5) {
      return {
        torsoAngleDeg: Number(torsoAngleDeg.toFixed(1)),
        bboxAspectRatio: Number(bboxAspectRatio.toFixed(2)),
        hipVelocity: Number(Math.max(0, hipVelocity).toFixed(2)),
        stillnessSec: 0,
        slouchSec: 0,
        postureState: "normal",
        slouchDetected: false,
        fallDetected: false,
        statusReason: "Calibrating posture baseline...",
      };
    }

    // 1. Strict Horizontal Fall Check (must be truly horizontal AND low/wide, never a seated slouch)
    const isCollapsedHorizontal =
      torsoAngleDeg >= 65 && (bboxAspectRatio >= 1.28 || hipDropFromBaseline >= 0.16 || hipY >= 0.72);

    // 2. Separate Slouching Check (25°–64° hunch/lean while NOT collapsed flat on floor)
    const isSlouchingPosture = !isCollapsedHorizontal && torsoAngleDeg >= 25 && torsoAngleDeg < 65;

    let stillnessSec = 0;
    let slouchSec = 0;

    if (isCollapsedHorizontal) {
      this.slouchSinceMs = null;
      if (this.floorSinceMs === null) this.floorSinceMs = nowMs;
      stillnessSec = (nowMs - this.floorSinceMs) / 1000;
    } else if (isSlouchingPosture) {
      this.floorSinceMs = null;
      this.fallTriggered = false;
      if (this.slouchSinceMs === null) this.slouchSinceMs = nowMs;
      slouchSec = (nowMs - this.slouchSinceMs) / 1000;
    } else {
      this.floorSinceMs = null;
      this.slouchSinceMs = null;
      this.fallTriggered = false;
      this.slouchTriggered = false;
    }

    let postureState: PostureState = "normal";
    let fallDetected = false;
    let slouchDetected = false;
    let statusReason = "Upright & balanced posture";

    if (isCollapsedHorizontal) {
      if (stillnessSec >= 1.5) {
        postureState = "fall";
        statusReason = `Confirmed horizontal fall (${torsoAngleDeg.toFixed(0)}°, down ${stillnessSec.toFixed(1)}s)`;
        if (!this.fallTriggered) {
          this.fallTriggered = true;
          fallDetected = true;
        }
      } else {
        postureState = "slouching";
        statusReason = `Verifying low horizontal posture (${stillnessSec.toFixed(1)}s / 1.5s)...`;
      }
    } else if (isSlouchingPosture && slouchSec >= 1.5) {
      postureState = "slouching";
      statusReason = `Slouching / leaning forward (${torsoAngleDeg.toFixed(0)}° for ${slouchSec.toFixed(1)}s) — not a fall`;
      if (!this.slouchTriggered) {
        this.slouchTriggered = true;
        slouchDetected = true;
      }
    } else if (isSlouchingPosture) {
      statusReason = `Mild forward lean (${torsoAngleDeg.toFixed(0)}°) — monitoring posture`;
    }

    return {
      torsoAngleDeg: Number(torsoAngleDeg.toFixed(1)),
      bboxAspectRatio: Number(bboxAspectRatio.toFixed(2)),
      hipVelocity: Number(Math.max(0, hipVelocity).toFixed(2)),
      stillnessSec: Number(stillnessSec.toFixed(1)),
      slouchSec: Number(slouchSec.toFixed(1)),
      postureState,
      slouchDetected,
      fallDetected,
      statusReason,
    };
  }
}
