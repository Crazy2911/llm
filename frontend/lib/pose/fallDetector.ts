export interface PoseLandmark {
  x: number;
  y: number;
  z: number;
  visibility?: number;
}

export interface FallMetrics {
  torsoAngleDeg: number;
  bboxAspectRatio: number;
  hipVelocity: number;
  stillnessSec: number;
  fallDetected: boolean;
}

export class FallDetectorState {
  private prevHipY: number | null = null;
  private prevTimeMs: number | null = null;
  private floorSinceMs: number | null = null;
  private triggered = false;

  reset() {
    this.prevHipY = null;
    this.prevTimeMs = null;
    this.floorSinceMs = null;
    this.triggered = false;
  }

  evaluate(landmarks: PoseLandmark[], nowMs: number): FallMetrics {
    // MediaPipe Pose landmark indices: 11/12 shoulders, 23/24 hips
    const lSh = landmarks[11];
    const rSh = landmarks[12];
    const lHip = landmarks[23];
    const rHip = landmarks[24];
    const jointsOk =
      lSh && rSh && lHip && rHip &&
      (lSh.visibility ?? 1) >= 0.45 &&
      (rSh.visibility ?? 1) >= 0.45 &&
      (lHip.visibility ?? 1) >= 0.45 &&
      (rHip.visibility ?? 1) >= 0.45;
    if (!jointsOk) {
      return {
        torsoAngleDeg: 0,
        bboxAspectRatio: 0.5,
        hipVelocity: 0,
        stillnessSec: 0,
        fallDetected: false,
      };
    }

    const shX = (lSh.x + rSh.x) / 2;
    const shY = (lSh.y + rSh.y) / 2;
    const hipX = (lHip.x + rHip.x) / 2;
    const hipY = (lHip.y + rHip.y) / 2;

    // Angle of torso relative to vertical axis (0° upright, 90° horizontal on floor)
    const dx = Math.abs(shX - hipX);
    const dy = Math.abs(hipY - shY);
    const torsoAngleDeg = (Math.atan2(dx, Math.max(dy, 0.001)) * 180) / Math.PI;

    // Bounding box width/height aspect ratio
    let minX = 1,
      maxX = 0,
      minY = 1,
      maxY = 0;
    for (const lm of landmarks) {
      if ((lm.visibility ?? 1) < 0.3) continue;
      if (lm.x < minX) minX = lm.x;
      if (lm.x > maxX) maxX = lm.x;
      if (lm.y < minY) minY = lm.y;
      if (lm.y > maxY) maxY = lm.y;
    }
    const bboxAspectRatio = (maxX - minX) / Math.max(maxY - minY, 0.05);

    // Hip vertical velocity drop (normalized screen units / sec)
    let hipVelocity = 0;
    if (this.prevHipY !== null && this.prevTimeMs !== null && nowMs > this.prevTimeMs) {
      hipVelocity = ((hipY - this.prevHipY) / ((nowMs - this.prevTimeMs) / 1000)) * 2.5;
    }
    this.prevHipY = hipY;
    this.prevTimeMs = nowMs;

    const isHorizontal = torsoAngleDeg >= 58 || bboxAspectRatio >= 1.25;
    let stillnessSec = 0;
    if (isHorizontal) {
      if (this.floorSinceMs === null) this.floorSinceMs = nowMs;
      stillnessSec = (nowMs - this.floorSinceMs) / 1000;
    } else {
      this.floorSinceMs = null;
      this.triggered = false;
    }

    let fallDetected = false;
    if (isHorizontal && stillnessSec >= 2.0 && !this.triggered) {
      this.triggered = true;
      fallDetected = true;
    }

    return {
      torsoAngleDeg: Number(torsoAngleDeg.toFixed(1)),
      bboxAspectRatio: Number(bboxAspectRatio.toFixed(2)),
      hipVelocity: Number(Math.max(0, hipVelocity).toFixed(2)),
      stillnessSec: Number(stillnessSec.toFixed(1)),
      fallDetected,
    };
  }
}
