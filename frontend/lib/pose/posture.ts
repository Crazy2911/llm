import type { PoseLandmark } from "./fallDetector";

function angleDeg(a: PoseLandmark, b: PoseLandmark, c: PoseLandmark): number {
  const abX = a.x - b.x;
  const abY = a.y - b.y;
  const cbX = c.x - b.x;
  const cbY = c.y - b.y;
  const dot = abX * cbX + abY * cbY;
  const mag = Math.hypot(abX, abY) * Math.hypot(cbX, cbY);
  if (mag < 1e-6) return 180;
  return (Math.acos(Math.max(-1, Math.min(1, dot / mag))) * 180) / Math.PI;
}

export interface PostureMetrics {
  kneeAngleDeg: number;
  shoulderAngleDeg: number;
  spineTiltDeg: number;
  repCount: number;
  repIncremented: boolean;
  feedback: string;
}

export class PostureTracker {
  private repCount = 0;
  private stage: "up" | "down" = "up";

  reset() {
    this.repCount = 0;
    this.stage = "up";
  }

  evaluate(landmarks: PoseLandmark[]): PostureMetrics {
    const sh = landmarks[11];
    const hip = landmarks[23];
    const knee = landmarks[25];
    const ankle = landmarks[27];
    const elbow = landmarks[13];
    if (!sh || !hip || !knee || !ankle || !elbow) {
      return {
        kneeAngleDeg: 180,
        shoulderAngleDeg: 20,
        spineTiltDeg: 0,
        repCount: this.repCount,
        repIncremented: false,
        feedback: "Step back slightly so full body is visible.",
      };
    }

    const kneeAngle = angleDeg(hip, knee, ankle);
    const shoulderAngle = angleDeg(hip, sh, elbow);
    const spineTilt =
      (Math.atan2(Math.abs(sh.x - hip.x), Math.max(Math.abs(hip.y - sh.y), 0.001)) * 180) /
      Math.PI;

    let repIncremented = false;
    if (kneeAngle < 125 || shoulderAngle > 135) {
      this.stage = "down";
    } else if (this.stage === "down" && kneeAngle > 155 && shoulderAngle < 90) {
      this.stage = "up";
      this.repCount += 1;
      repIncremented = true;
    }

    let feedback = "Great spine alignment! Keep breathing steadily.";
    if (spineTilt > 22) {
      feedback = "Straighten your back gently — avoid leaning forward.";
    } else if (repIncremented) {
      feedback = `Awesome rep #${this.repCount}! Nice smooth form!`;
    } else if (this.stage === "down") {
      feedback = "Hold steady at the bottom, now stand back up smoothly!";
    }

    return {
      kneeAngleDeg: Number(kneeAngle.toFixed(0)),
      shoulderAngleDeg: Number(shoulderAngle.toFixed(0)),
      spineTiltDeg: Number(spineTilt.toFixed(0)),
      repCount: this.repCount,
      repIncremented,
      feedback,
    };
  }
}
