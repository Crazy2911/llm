import type { PoseLandmark } from "./fallDetector";

export type ExerciseId = "squat" | "arm_raise" | "bicep_curl";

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

function visible(lm?: PoseLandmark, threshold = 0.55): lm is PoseLandmark {
  return Boolean(lm && (lm.visibility ?? 1.0) >= threshold);
}

export interface PostureMetrics {
  exercise: ExerciseId;
  kneeAngleDeg: number;
  shoulderAngleDeg: number;
  elbowAngleDeg: number;
  spineTiltDeg: number;
  repCount: number;
  repIncremented: boolean;
  visibilityOk: boolean;
  formScore: number;
  holdProgressPct: number;
  phase: string;
  feedback: string;
}

const MIN_HOLD_MS = 300;
const MIN_REP_INTERVAL_MS = 900;
const EMA_ALPHA = 0.35;

export class PostureTracker {
  private exercise: ExerciseId = "squat";
  private repCount = 0;
  private stage: "start" | "peak" = "start";
  private holdStartMs: number | null = null;
  private holdConfirmed = false;
  private lastRepMs = 0;
  private baselineHipY: number | null = null;

  private smoothKnee = 175;
  private smoothShoulder = 20;
  private smoothElbow = 170;

  setExercise(ex: ExerciseId) {
    if (this.exercise !== ex) {
      this.exercise = ex;
      this.reset();
    }
  }

  getExercise(): ExerciseId {
    return this.exercise;
  }

  reset() {
    this.repCount = 0;
    this.stage = "start";
    this.holdStartMs = null;
    this.holdConfirmed = false;
    this.lastRepMs = 0;
    this.baselineHipY = null;
    this.smoothKnee = 175;
    this.smoothShoulder = 20;
    this.smoothElbow = 170;
  }

  evaluate(landmarks: PoseLandmark[], nowMs: number = Date.now()): PostureMetrics {
    const lSh = landmarks[11];
    const rSh = landmarks[12];
    const lEl = landmarks[13];
    const rEl = landmarks[14];
    const lWr = landmarks[15];
    const rWr = landmarks[16];
    const lHip = landmarks[23];
    const rHip = landmarks[24];
    const lKnee = landmarks[25];
    const rKnee = landmarks[26];
    const lAnk = landmarks[27];
    const rAnk = landmarks[28];

    const spineRefSh = visible(lSh, 0.45) ? lSh : rSh;
    const spineRefHip = visible(lHip, 0.45) ? lHip : rHip;
    const spineTilt =
      spineRefSh && spineRefHip
        ? (Math.atan2(
            Math.abs(spineRefSh.x - spineRefHip.x),
            Math.max(Math.abs(spineRefHip.y - spineRefSh.y), 0.001)
          ) *
            180) /
          Math.PI
        : 0;

    let rawKnee = 175;
    let rawShoulder = 20;
    let rawElbow = 170;
    let visibilityOk = false;

    if (this.exercise === "squat") {
      const leftLegOk = visible(lHip) && visible(lKnee) && visible(lAnk);
      const rightLegOk = visible(rHip) && visible(rKnee) && visible(rAnk);
      visibilityOk = leftLegOk || rightLegOk;
      if (leftLegOk && rightLegOk) {
        rawKnee = (angleDeg(lHip, lKnee, lAnk) + angleDeg(rHip, rKnee, rAnk)) / 2;
      } else if (leftLegOk) {
        rawKnee = angleDeg(lHip, lKnee, lAnk);
      } else if (rightLegOk) {
        rawKnee = angleDeg(rHip, rKnee, rAnk);
      }
      if (visible(lSh, 0.45) && visible(lHip, 0.45) && visible(lEl, 0.45)) {
        rawShoulder = angleDeg(lHip, lSh, lEl);
      }
    } else if (this.exercise === "arm_raise") {
      const leftArmOk = visible(lHip) && visible(lSh) && visible(lEl) && visible(lWr);
      const rightArmOk = visible(rHip) && visible(rSh) && visible(rEl) && visible(rWr);
      visibilityOk = leftArmOk && rightArmOk;
      if (leftArmOk && rightArmOk) {
        rawShoulder = (angleDeg(lHip, lSh, lEl) + angleDeg(rHip, rSh, rEl)) / 2;
      } else if (leftArmOk) {
        rawShoulder = angleDeg(lHip, lSh, lEl);
      } else if (rightArmOk) {
        rawShoulder = angleDeg(rHip, rSh, rEl);
      }
    } else {
      // bicep_curl (inspired by react-native-nitro-pose-exercises-main/src/config/bicep-curl.ts)
      const leftOk = visible(lSh) && visible(lEl) && visible(lWr) && visible(lHip, 0.45);
      const rightOk = visible(rSh) && visible(rEl) && visible(rWr) && visible(rHip, 0.45);
      visibilityOk = leftOk || rightOk;
      if (leftOk) {
        rawElbow = angleDeg(lSh, lEl, lWr);
        rawShoulder = angleDeg(lHip, lSh, lEl);
      } else if (rightOk) {
        rawElbow = angleDeg(rSh, rEl, rWr);
        rawShoulder = angleDeg(rHip, rSh, rEl);
      }
    }

    this.smoothKnee = EMA_ALPHA * rawKnee + (1 - EMA_ALPHA) * this.smoothKnee;
    this.smoothShoulder = EMA_ALPHA * rawShoulder + (1 - EMA_ALPHA) * this.smoothShoulder;
    this.smoothElbow = EMA_ALPHA * rawElbow + (1 - EMA_ALPHA) * this.smoothElbow;

    if (!visibilityOk) {
      this.holdStartMs = null;
      return {
        exercise: this.exercise,
        kneeAngleDeg: Math.round(this.smoothKnee),
        shoulderAngleDeg: Math.round(this.smoothShoulder),
        elbowAngleDeg: Math.round(this.smoothElbow),
        spineTiltDeg: Math.round(spineTilt),
        repCount: this.repCount,
        repIncremented: false,
        visibilityOk: false,
        formScore: 0,
        holdProgressPct: 0,
        phase: "hidden",
        feedback: "Step back slightly — keep required joints clearly visible in camera.",
      };
    }

    let repIncremented = false;
    let holdProgressPct = 0;
    let feedback = "Good form! Keep smooth controlled pace.";
    let formScore = 100;

    if (this.exercise === "squat") {
      const hipY = spineRefHip ? spineRefHip.y : 0.5;
      if (this.stage === "start" && this.smoothKnee > 158) {
        this.baselineHipY = this.baselineHipY === null ? hipY : 0.2 * hipY + 0.8 * this.baselineHipY;
      }
      const hipDrop = this.baselineHipY !== null ? hipY - this.baselineHipY : 0.06;

      if (spineTilt > 24) {
        formScore -= 25;
        feedback = "Keep chest tall — avoid leaning torso forward.";
      }

      const inBottom = this.smoothKnee < 112 && hipDrop >= 0.04;
      if (inBottom) {
        if (this.stage === "start") {
          this.stage = "peak";
          this.holdStartMs = nowMs;
          this.holdConfirmed = false;
        }
        const heldMs = this.holdStartMs !== null ? nowMs - this.holdStartMs : 0;
        holdProgressPct = Math.min(100, Math.round((heldMs / MIN_HOLD_MS) * 100));
        if (heldMs >= MIN_HOLD_MS) {
          this.holdConfirmed = true;
          feedback = "Hold complete — stand back up smoothly!";
        } else {
          feedback = "Hold squat at bottom...";
        }
      } else if (this.stage === "peak" && this.smoothKnee > 158) {
        if (this.holdConfirmed && nowMs - this.lastRepMs >= MIN_REP_INTERVAL_MS) {
          this.repCount += 1;
          this.lastRepMs = nowMs;
          repIncremented = true;
          feedback = `Rep #${this.repCount} counted! Great squat depth!`;
        } else if (!this.holdConfirmed) {
          formScore -= 20;
          feedback = "Slow down & hold bottom depth briefly — rep not counted.";
        }
        this.stage = "start";
        this.holdStartMs = null;
        this.holdConfirmed = false;
      } else if (this.stage === "peak") {
        holdProgressPct = this.holdConfirmed ? 100 : 0;
      }
    } else if (this.exercise === "arm_raise") {
      const wristsAboveShoulders =
        visible(lWr) && visible(rWr) && visible(lSh) && visible(rSh)
          ? lWr.y < lSh.y - 0.025 && rWr.y < rSh.y - 0.025
          : false;
      const inPeak = this.smoothShoulder > 138 && wristsAboveShoulders;
      if (inPeak) {
        if (this.stage === "start") {
          this.stage = "peak";
          this.holdStartMs = nowMs;
          this.holdConfirmed = false;
        }
        const heldMs = this.holdStartMs !== null ? nowMs - this.holdStartMs : 0;
        holdProgressPct = Math.min(100, Math.round((heldMs / MIN_HOLD_MS) * 100));
        if (heldMs >= MIN_HOLD_MS) {
          this.holdConfirmed = true;
          feedback = "Great overhead reach! Lower arms gently.";
        } else {
          feedback = "Hold arms raised overhead...";
        }
      } else if (this.stage === "peak" && this.smoothShoulder < 48) {
        if (this.holdConfirmed && nowMs - this.lastRepMs >= MIN_REP_INTERVAL_MS) {
          this.repCount += 1;
          this.lastRepMs = nowMs;
          repIncremented = true;
          feedback = `Rep #${this.repCount} counted! Full overhead extension!`;
        } else if (!this.holdConfirmed) {
          formScore -= 20;
          feedback = "Raise both wrists overhead and hold 0.3s cleanly.";
        }
        this.stage = "start";
        this.holdStartMs = null;
        this.holdConfirmed = false;
      }
    } else {
      // bicep_curl form rules
      if (this.smoothShoulder > 38) {
        formScore -= 25;
        feedback = "Keep your elbows pinned to your sides — avoid swinging.";
      }
      const inPeak = this.smoothElbow <= 70 && this.smoothElbow >= 20;
      if (inPeak) {
        if (this.stage === "start") {
          this.stage = "peak";
          this.holdStartMs = nowMs;
          this.holdConfirmed = false;
        }
        const heldMs = this.holdStartMs !== null ? nowMs - this.holdStartMs : 0;
        holdProgressPct = Math.min(100, Math.round((heldMs / 250) * 100));
        if (heldMs >= 250) {
          this.holdConfirmed = true;
          feedback = "Good curl squeeze! Lower smoothly to full extension.";
        }
      } else if (this.stage === "peak" && this.smoothElbow >= 150) {
        if (this.holdConfirmed && nowMs - this.lastRepMs >= MIN_REP_INTERVAL_MS) {
          this.repCount += 1;
          this.lastRepMs = nowMs;
          repIncremented = true;
          feedback = `Rep #${this.repCount} counted! Clean bicep curl!`;
        } else if (!this.holdConfirmed) {
          formScore -= 20;
          feedback = "Curl higher and pause briefly at top — rep not counted.";
        }
        this.stage = "start";
        this.holdStartMs = null;
        this.holdConfirmed = false;
      }
    }

    return {
      exercise: this.exercise,
      kneeAngleDeg: Math.round(this.smoothKnee),
      shoulderAngleDeg: Math.round(this.smoothShoulder),
      elbowAngleDeg: Math.round(this.smoothElbow),
      spineTiltDeg: Math.round(spineTilt),
      repCount: this.repCount,
      repIncremented,
      visibilityOk: true,
      formScore: Math.max(0, Math.min(100, formScore)),
      holdProgressPct,
      phase: this.stage,
      feedback,
    };
  }
}
