"use client";

import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Dumbbell,
  PersonStanding,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Star,
  VideoOff,
} from 'lucide-react';
import {
  AaravPoseFrame,
  AaravSimState,
  AmmaAlertPhase,
  AmmaPoseFrame,
  AmmaSimState,
  computeAaravPoseFrame,
  computeAmmaPoseFrame,
  PoseSkeleton,
  PoseTabMode,
  SKELETON_BONES,
} from '@/lib/poseSimulation';

interface AmmaTelemetrySnapshot {
  torsoTiltDeg: number;
  aspectRatio: number;
  floorStillnessSec: number;
  phase: AmmaAlertPhase;
  stageLabel: string;
}

interface AaravTelemetrySnapshot {
  spineTiltDeg: number;
  postureScore: number;
  isSlouching: boolean;
  repsCompleted: number;
  starsEarned: number;
  coachingCue: string;
}

function formatClock(date: Date): string {
  return date.toLocaleTimeString('en-IN', {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function drawRoomBackdrop(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  showDesk: boolean
) {
  // Deep obsidian privacy-blurred CCTV backdrop
  const bgGrad = ctx.createLinearGradient(0, 0, 0, h);
  bgGrad.addColorStop(0, '#070d1a');
  bgGrad.addColorStop(0.62, '#0c1527');
  bgGrad.addColorStop(1, '#091120');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, w, h);

  // Soft blurred wall silhouettes (conveys privacy-blur edge processing)
  ctx.save();
  ctx.fillStyle = 'rgba(30, 41, 59, 0.28)';
  ctx.fillRect(w * 0.08, h * 0.16, w * 0.22, h * 0.44);
  ctx.fillRect(w * 0.72, h * 0.14, w * 0.2, h * 0.46);
  ctx.restore();

  // Perspective floor plane grid
  const horizonY = h * 0.64;
  ctx.save();
  ctx.strokeStyle = 'rgba(56, 189, 248, 0.13)';
  ctx.lineWidth = 1;

  // Horizontal perspective lines
  const rows = 6;
  for (let i = 0; i <= rows; i++) {
    const t = i / rows;
    const y = horizonY + Math.pow(t, 1.45) * (h - horizonY);
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }

  // Converging vertical perspective rays
  const vanishX = w * 0.5;
  const vanishY = horizonY - h * 0.18;
  for (let i = -6; i <= 6; i++) {
    const bottomX = w * 0.5 + i * (w * 0.14);
    ctx.beginPath();
    ctx.moveTo(vanishX + i * (w * 0.03), horizonY);
    ctx.lineTo(bottomX, h);
    ctx.stroke();
  }
  ctx.restore();

  // Optional stylized wireframe study desk & chair in Aarav side-view modes
  if (showDesk) {
    ctx.save();
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.42)';
    ctx.fillStyle = 'rgba(15, 23, 42, 0.55)';
    ctx.lineWidth = 2;

    // Study desk on right side
    const deskX = w * 0.56;
    const deskY = h * 0.57;
    const deskW = w * 0.24;
    const deskH = h * 0.25;
    ctx.fillRect(deskX, deskY, deskW, 10);
    ctx.strokeRect(deskX, deskY, deskW, 10);
    // Desk legs
    ctx.beginPath();
    ctx.moveTo(deskX + 12, deskY + 10);
    ctx.lineTo(deskX + 12, deskY + deskH);
    ctx.moveTo(deskX + deskW - 12, deskY + 10);
    ctx.lineTo(deskX + deskW - 12, deskY + deskH);
    ctx.stroke();

    // Monitor silhouette on desk
    ctx.strokeStyle = 'rgba(6, 182, 212, 0.45)';
    ctx.strokeRect(deskX + deskW * 0.55, deskY - 68, 10, 52);
    ctx.beginPath();
    ctx.moveTo(deskX + deskW * 0.55 + 5, deskY - 16);
    ctx.lineTo(deskX + deskW * 0.55 + 5, deskY);
    ctx.moveTo(deskX + deskW * 0.46, deskY);
    ctx.lineTo(deskX + deskW * 0.68, deskY);
    ctx.stroke();

    // Ergonomic chair behind Aarav
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.35)';
    const chairX = w * 0.37;
    const chairY = h * 0.66;
    ctx.beginPath();
    ctx.moveTo(chairX, chairY - 76);
    ctx.lineTo(chairX, chairY);
    ctx.lineTo(chairX + w * 0.11, chairY);
    ctx.moveTo(chairX + w * 0.045, chairY);
    ctx.lineTo(chairX + w * 0.045, h * 0.82);
    ctx.moveTo(chairX + w * 0.01, h * 0.82);
    ctx.lineTo(chairX + w * 0.085, h * 0.82);
    ctx.stroke();
    ctx.restore();
  }
}

function drawBoundingBox(
  ctx: CanvasRenderingContext2D,
  bbox: { x: number; y: number; w: number; h: number },
  w: number,
  h: number,
  accentHex: string,
  tagText: string
) {
  const bx = bbox.x * w;
  const by = bbox.y * h;
  const bw = bbox.w * w;
  const bh = bbox.h * h;
  const corner = 16;

  ctx.save();
  // Subtle box fill
  ctx.fillStyle = `${accentHex}12`;
  ctx.fillRect(bx, by, bw, bh);

  // Dashed outline
  ctx.strokeStyle = `${accentHex}66`;
  ctx.lineWidth = 1.25;
  ctx.setLineDash([5, 5]);
  ctx.strokeRect(bx, by, bw, bh);
  ctx.setLineDash([]);

  // Solid corner brackets
  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  // TL
  ctx.moveTo(bx, by + corner);
  ctx.lineTo(bx, by);
  ctx.lineTo(bx + corner, by);
  // TR
  ctx.moveTo(bx + bw - corner, by);
  ctx.lineTo(bx + bw, by);
  ctx.lineTo(bx + bw, by + corner);
  // BL
  ctx.moveTo(bx, by + bh - corner);
  ctx.lineTo(bx, by + bh);
  ctx.lineTo(bx + corner, by + bh);
  // BR
  ctx.moveTo(bx + bw - corner, by + bh);
  ctx.lineTo(bx + bw, by + bh);
  ctx.lineTo(bx + bw, by + bh - corner);
  ctx.stroke();

  // Crisp top label attached to bbox
  ctx.font = '600 11px "JetBrains Mono", monospace';
  const tw = ctx.measureText(tagText).width + 14;
  ctx.fillStyle = 'rgba(11, 17, 32, 0.9)';
  ctx.fillRect(bx, Math.max(46, by - 22), tw, 18);
  ctx.fillStyle = accentHex;
  ctx.fillText(tagText, bx + 7, Math.max(58, by - 9));
  ctx.restore();
}

function drawSkeleton(
  ctx: CanvasRenderingContext2D,
  skeleton: PoseSkeleton,
  w: number,
  h: number,
  accentHex: string
) {
  ctx.save();
  // Soft glow line pass
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.strokeStyle = `${accentHex}44`;
  ctx.lineWidth = 8;
  for (const [aKey, bKey] of SKELETON_BONES) {
    const a = skeleton[aKey];
    const b = skeleton[bKey];
    ctx.beginPath();
    ctx.moveTo(a.x * w, a.y * h);
    ctx.lineTo(b.x * w, b.y * h);
    ctx.stroke();
  }

  // Crisp core bone pass
  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 3;
  for (const [aKey, bKey] of SKELETON_BONES) {
    const a = skeleton[aKey];
    const b = skeleton[bKey];
    ctx.beginPath();
    ctx.moveTo(a.x * w, a.y * h);
    ctx.lineTo(b.x * w, b.y * h);
    ctx.stroke();
  }

  // Head ring
  ctx.beginPath();
  ctx.arc(skeleton.head.x * w, skeleton.head.y * h, 14, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(11, 17, 32, 0.78)';
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = accentHex;
  ctx.stroke();

  // Primary joints
  const majorKeys: Array<keyof Omit<PoseSkeleton, 'extraLandmarks'>> = [
    'neck',
    'leftShoulder',
    'rightShoulder',
    'leftElbow',
    'rightElbow',
    'leftWrist',
    'rightWrist',
    'midSpine',
    'hipCenter',
    'leftHip',
    'rightHip',
    'leftKnee',
    'rightKnee',
    'leftAnkle',
    'rightAnkle',
  ];
  for (const key of majorKeys) {
    const p = skeleton[key];
    ctx.beginPath();
    ctx.arc(p.x * w, p.y * h, 4.2, 0, Math.PI * 2);
    ctx.fillStyle = '#f8fafc';
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = accentHex;
    ctx.stroke();
  }

  // Extra 33-point MediaPipe landmarks (smaller cyan/white markers)
  for (const p of skeleton.extraLandmarks) {
    ctx.beginPath();
    ctx.arc(p.x * w, p.y * h, 2.2, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(226, 232, 240, 0.78)';
    ctx.fill();
  }
  ctx.restore();
}

function drawTorsoAngleArc(
  ctx: CanvasRenderingContext2D,
  hip: { x: number; y: number },
  neck: { x: number; y: number },
  w: number,
  h: number,
  angleDeg: number,
  accentHex: string,
  labelPrefix: string
) {
  const hx = hip.x * w;
  const hy = hip.y * h;
  const nx = neck.x * w;
  const ny = neck.y * h;
  const radius = 56;

  ctx.save();
  // Vertical reference axis (0 deg upright)
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.5)';
  ctx.lineWidth = 1.5;
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(hx, hy);
  ctx.lineTo(hx, hy - 110);
  ctx.stroke();
  ctx.setLineDash([]);

  // Actual spine alignment vector highlighted
  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 3.5;
  ctx.beginPath();
  ctx.moveTo(hx, hy);
  ctx.lineTo(nx, ny);
  ctx.stroke();

  // Protractor arc from -PI/2 to spine vector angle
  const spineAngle = Math.atan2(ny - hy, nx - hx);
  ctx.beginPath();
  ctx.arc(hx, hy, radius, -Math.PI / 2, spineAngle, spineAngle < -Math.PI / 2);
  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 2;
  ctx.stroke();

  // Angle text badge
  const midA = (-Math.PI / 2 + spineAngle) / 2;
  const tx = hx + Math.cos(midA) * (radius + 26);
  const ty = hy + Math.sin(midA) * (radius + 20);
  ctx.font = '700 12px "JetBrains Mono", monospace';
  ctx.fillStyle = accentHex;
  ctx.fillText(`${labelPrefix} ${angleDeg.toFixed(0)}°`, tx - 14, ty);
  ctx.restore();
}

export interface EdgePoseSimulatorProps {
  onFallAlertDispatch?: (info: {
    room: string;
    torsoAngleDeg: number;
    stillnessSec: number;
    source: string;
  }) => void;
}

export function EdgePoseSimulator({ onFallAlertDispatch }: EdgePoseSimulatorProps = {}) {
  const onFallDispatchRef = useRef(onFallAlertDispatch);
  onFallDispatchRef.current = onFallAlertDispatch;
  const fallDispatchedRef = useRef(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [activeMode, setActiveMode] = useState<PoseTabMode>('amma');
  const [ammaState, setAmmaState] = useState<AmmaSimState>('walking');
  const [aaravState, setAaravState] = useState<AaravSimState>('upright');
  const [clockText, setClockText] = useState<string>(() => formatClock(new Date()));
  const [voiceCheckSec, setVoiceCheckSec] = useState<number>(10);

  const [ammaTelemetry, setAmmaTelemetry] = useState<AmmaTelemetrySnapshot>({
    torsoTiltDeg: 4.0,
    aspectRatio: 0.46,
    floorStillnessSec: 0.0,
    phase: 'MONITORING',
    stageLabel: 'Normal Gait • Balance Stable',
  });

  const [aaravTelemetry, setAaravTelemetry] = useState<AaravTelemetrySnapshot>({
    spineTiltDeg: 7.0,
    postureScore: 94,
    isSlouching: false,
    repsCompleted: 0,
    starsEarned: 4,
    coachingCue: 'Great spine alignment!',
  });

  const stateRef = useRef({
    activeMode: 'amma' as PoseTabMode,
    ammaState: 'walking' as AmmaSimState,
    aaravState: 'upright' as AaravSimState,
    fallStartMs: 0,
    kidsFitStartMs: 0,
  });

  useEffect(() => {
    stateRef.current.activeMode = activeMode;
    stateRef.current.ammaState = ammaState;
    stateRef.current.aaravState = aaravState;
  }, [activeMode, ammaState, aaravState]);

  // Live clock tick
  useEffect(() => {
    const id = window.setInterval(() => setClockText(formatClock(new Date())), 1000);
    return () => window.clearInterval(id);
  }, []);

  // 10s Voice Check-In countdown once Amma enters check-in phase -> wires to KutumbOS SOS/SNS Red Alert
  useEffect(() => {
    if (activeMode !== 'amma' || ammaTelemetry.phase !== '10s VOICE CHECK-IN') {
      setVoiceCheckSec(10);
      fallDispatchedRef.current = false;
      return;
    }
    setVoiceCheckSec(10);
    if (!fallDispatchedRef.current) {
      fallDispatchedRef.current = true;
      onFallDispatchRef.current?.({
        room: 'living',
        torsoAngleDeg: ammaTelemetry.torsoTiltDeg || 79.5,
        stillnessSec: ammaTelemetry.floorStillnessSec || 3.4,
        source: 'Edge Pose AI Simulator',
      });
    }
    const id = window.setInterval(() => {
      setVoiceCheckSec((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeMode, ammaTelemetry.phase]);

  // Trigger handlers
  const handleTriggerFall = () => {
    stateRef.current.fallStartMs = performance.now();
    setAmmaState('falling');
  };

  const handleResetAmma = () => {
    stateRef.current.fallStartMs = 0;
    setAmmaState('walking');
    setVoiceCheckSec(10);
  };

  const handleSelectAaravMode = (next: AaravSimState) => {
    if (next === 'kidsfit') {
      stateRef.current.kidsFitStartMs = performance.now();
    }
    setAaravState(next);
  };

  // Crisp 60fps HTML5 2D Canvas Loop (ResizeObserver-backed, zero per-frame layout reflow)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let lastUiSync = 0;
    const startMs = performance.now();
    let logicalW = 640;
    let logicalH = 420;
    let lastAmmaKey = '';
    let lastAaravKey = '';

    const updateCanvasSize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      logicalW = Math.max(320, Math.round(rect.width));
      logicalH = Math.max(240, Math.round(rect.height));
      const targetW = Math.round(logicalW * dpr);
      const targetH = Math.round(logicalH * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    updateCanvasSize();
    const ro = new ResizeObserver(updateCanvasSize);
    ro.observe(canvas);

    const renderFrame = (nowMs: number) => {
      const w = logicalW;
      const h = logicalH;
      const elapsedSec = (nowMs - startMs) / 1000;
      const cur = stateRef.current;

      if (cur.activeMode === 'amma') {
        const fallElapsedSec =
          cur.ammaState === 'falling' && cur.fallStartMs > 0
            ? (nowMs - cur.fallStartMs) / 1000
            : 0;
        const frame: AmmaPoseFrame = computeAmmaPoseFrame(
          cur.ammaState,
          elapsedSec,
          fallElapsedSec
        );

        drawRoomBackdrop(ctx, w, h, false);
        drawBoundingBox(
          ctx,
          frame.bbox,
          w,
          h,
          frame.accentHex,
          `ID:AMMA_72  AR:${frame.aspectRatio.toFixed(2)}`
        );
        drawTorsoAngleArc(
          ctx,
          frame.skeleton.hipCenter,
          frame.skeleton.neck,
          w,
          h,
          frame.torsoTiltDeg,
          frame.accentHex,
          'TILT'
        );
        drawSkeleton(ctx, frame.skeleton, w, h, frame.accentHex);

        // Subtle floor stillness progress bar on canvas during fall
        if (cur.ammaState === 'falling' && frame.floorStillnessSec > 0) {
          const barW = 210;
          const barX = w * 0.5 - barW / 2;
          const barY = h - 42;
          const pct = Math.min(1, frame.floorStillnessSec / 3.5);
          ctx.fillStyle = 'rgba(11, 17, 32, 0.9)';
          ctx.fillRect(barX - 8, barY - 22, barW + 16, 32);
          ctx.strokeStyle = 'rgba(239, 68, 68, 0.55)';
          ctx.lineWidth = 1;
          ctx.strokeRect(barX - 8, barY - 22, barW + 16, 32);

          ctx.font = '600 11px "JetBrains Mono", monospace';
          ctx.fillStyle = '#fca5a5';
          ctx.fillText(
            `FLOOR STILLNESS: ${frame.floorStillnessSec.toFixed(1)}s`,
            barX,
            barY - 8
          );
          ctx.fillStyle = 'rgba(239, 68, 68, 0.2)';
          ctx.fillRect(barX, barY, barW, 5);
          ctx.fillStyle = '#ef4444';
          ctx.fillRect(barX, barY, barW * pct, 5);
        }

        if (nowMs - lastUiSync > 180) {
          lastUiSync = nowMs;
          const nextKey = `${frame.torsoTiltDeg.toFixed(0)}|${frame.aspectRatio.toFixed(2)}|${frame.floorStillnessSec.toFixed(1)}|${frame.phase}`;
          if (nextKey !== lastAmmaKey) {
            lastAmmaKey = nextKey;
            setAmmaTelemetry({
              torsoTiltDeg: frame.torsoTiltDeg,
              aspectRatio: frame.aspectRatio,
              floorStillnessSec: frame.floorStillnessSec,
              phase: frame.phase,
              stageLabel: frame.stageLabel,
            });
          }
        }
      } else {
        const kidsFitElapsed =
          cur.aaravState === 'kidsfit' && cur.kidsFitStartMs > 0
            ? (nowMs - cur.kidsFitStartMs) / 1000
            : 0;
        const frame: AaravPoseFrame = computeAaravPoseFrame(
          cur.aaravState,
          elapsedSec,
          kidsFitElapsed
        );

        drawRoomBackdrop(ctx, w, h, frame.viewType === 'side_desk');
        drawBoundingBox(
          ctx,
          frame.bbox,
          w,
          h,
          frame.accentHex,
          `ID:AARAV_07  SCORE:${frame.postureScore}`
        );
        drawTorsoAngleArc(
          ctx,
          frame.skeleton.hipCenter,
          frame.skeleton.neck,
          w,
          h,
          frame.spineTiltDeg,
          frame.accentHex,
          'SPINE'
        );
        drawSkeleton(ctx, frame.skeleton, w, h, frame.accentHex);

        // Friendly on-canvas coaching pill
        const cue = frame.coachingCue;
        ctx.save();
        ctx.font = '600 13px "Plus Jakarta Sans", system-ui, sans-serif';
        const cueW = ctx.measureText(cue).width + 32;
        const cueX = w * 0.5 - cueW / 2;
        const cueY = h - 46;
        ctx.beginPath();
        ctx.roundRect(cueX, cueY, cueW, 32, 16);
        ctx.fillStyle = 'rgba(11, 17, 32, 0.92)';
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = frame.accentHex;
        ctx.stroke();
        ctx.fillStyle = '#f8fafc';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(cue, w * 0.5, cueY + 16);
        ctx.restore();

        if (nowMs - lastUiSync > 180) {
          lastUiSync = nowMs;
          const nextKey = `${frame.spineTiltDeg.toFixed(0)}|${frame.postureScore}|${frame.repsCompleted}|${frame.starsEarned}|${frame.coachingCue}`;
          if (nextKey !== lastAaravKey) {
            lastAaravKey = nextKey;
            setAaravTelemetry({
              spineTiltDeg: frame.spineTiltDeg,
              postureScore: frame.postureScore,
              isSlouching: frame.isSlouching,
              repsCompleted: frame.repsCompleted,
              starsEarned: frame.starsEarned,
              coachingCue: frame.coachingCue,
            });
          }
        }
      }

      rafId = requestAnimationFrame(renderFrame);
    };

    rafId = requestAnimationFrame(renderFrame);
    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, []);

  return (
    <section
      aria-label="Edge Pose AI Simulator"
      data-testid="edge-pose-simulator"
      data-pose-mode={activeMode}
      className="space-y-4"
    >
      {/* Top Mode Switcher & Contextual Controls Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 bg-[#111827] border border-slate-800 rounded-xl p-3.5">
        <div
          role="tablist"
          aria-label="Pose Simulation Subject"
          className="inline-flex items-center gap-1 p-1 rounded-lg bg-[#0b1120] border border-slate-800 self-start"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeMode === 'amma'}
            onClick={() => setActiveMode('amma')}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs sm:text-sm font-medium transition-colors whitespace-nowrap cursor-pointer ${
              activeMode === 'amma'
                ? 'bg-amber-500/20 text-amber-200 border border-amber-500/40'
                : 'text-slate-400 hover:text-slate-200 border border-transparent'
            }`}
          >
            <PersonStanding className="w-4 h-4 shrink-0" aria-hidden="true" />
            Amma — Senior Fall Watch
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeMode === 'aarav'}
            onClick={() => setActiveMode('aarav')}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-md text-xs sm:text-sm font-medium transition-colors whitespace-nowrap cursor-pointer ${
              activeMode === 'aarav'
                ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-500/40'
                : 'text-slate-400 hover:text-slate-200 border border-transparent'
            }`}
          >
            <Dumbbell className="w-4 h-4 shrink-0" aria-hidden="true" />
            Aarav — KidsFit &amp; Study Posture
          </button>
        </div>

        {/* Mode-specific simulation buttons */}
        {activeMode === 'amma' ? (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleResetAmma}
              className={`px-3.5 py-2 rounded-lg text-xs font-medium border transition-colors whitespace-nowrap cursor-pointer ${
                ammaState === 'walking'
                  ? 'bg-emerald-500/15 border-emerald-500/50 text-emerald-200'
                  : 'bg-[#0b1120] border-slate-700 text-slate-300 hover:text-white'
              }`}
            >
              Walking (Safe)
            </button>
            <button
              type="button"
              onClick={handleTriggerFall}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold border transition-colors whitespace-nowrap cursor-pointer ${
                ammaState === 'falling'
                  ? 'bg-red-500/20 border-red-500/70 text-red-200'
                  : 'bg-red-600/90 hover:bg-red-500 border-red-500 text-white'
              }`}
            >
              <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />
              Simulate Fall Event
            </button>
            <button
              type="button"
              onClick={handleResetAmma}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-[#0b1120] hover:bg-slate-800 border border-slate-700 text-slate-300 transition-colors whitespace-nowrap cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
              Reset
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => handleSelectAaravMode('upright')}
              className={`px-3.5 py-2 rounded-lg text-xs font-medium border transition-colors whitespace-nowrap cursor-pointer ${
                aaravState === 'upright'
                  ? 'bg-emerald-500/15 border-emerald-500/60 text-emerald-200'
                  : 'bg-[#0b1120] border-slate-700 text-slate-300 hover:text-white'
              }`}
            >
              Upright Study (Good)
            </button>
            <button
              type="button"
              onClick={() => handleSelectAaravMode('slouch')}
              className={`px-3.5 py-2 rounded-lg text-xs font-medium border transition-colors whitespace-nowrap cursor-pointer ${
                aaravState === 'slouch'
                  ? 'bg-amber-500/20 border-amber-500/60 text-amber-200'
                  : 'bg-[#0b1120] border-slate-700 text-slate-300 hover:text-white'
              }`}
            >
              Simulate Desk Slouch
            </button>
            <button
              type="button"
              onClick={() => handleSelectAaravMode('kidsfit')}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-medium border transition-colors whitespace-nowrap cursor-pointer ${
                aaravState === 'kidsfit'
                  ? 'bg-cyan-500/20 border-cyan-500/60 text-cyan-200'
                  : 'bg-[#0b1120] border-slate-700 text-slate-300 hover:text-white'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
              KidsFit Stretch / Jumping Jacks
            </button>
          </div>
        )}
      </div>

      {/* Main Split: 60fps 2D Canvas Viewport + Synced Telemetry Sidebar */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_340px] gap-4 items-stretch">
        {/* 2D Pose Canvas Container */}
        <div className="relative bg-[#111827] border border-slate-800 rounded-xl overflow-hidden flex flex-col min-h-[440px] lg:min-h-[540px]">
          {/* Edge Privacy CCTV Top Overlay Bar */}
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-[#0b1120]/95 border-b border-slate-800">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-900 border border-emerald-500/35 text-emerald-300 text-xs font-mono">
              <VideoOff className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              <span>PRIVACY BLUR ACTIVE • 33-POINT WASM SKELETON ONLY</span>
            </div>

            <div className="flex items-center gap-3 text-xs font-mono text-slate-300 tabular-nums">
              <span className="text-cyan-300">
                {activeMode === 'amma' ? 'CAM-01 • KANURU' : 'CAM-03 • STUDY'}
              </span>
              <span aria-hidden="true" className="text-slate-600">
                |
              </span>
              <span>{clockText}</span>
            </div>
          </div>

          <div className="relative flex-1 min-h-[380px]">
            <canvas
              ref={canvasRef}
              data-testid="edge-pose-canvas"
              aria-label={
                activeMode === 'amma'
                  ? 'Amma Senior Fall Watch 33-point skeleton canvas'
                  : 'Aarav KidsFit and Study Posture 33-point skeleton canvas'
              }
              className="w-full h-full block"
            />
          </div>
        </div>

        {/* Live Synced Telemetry Cards Column */}
        <aside className="flex flex-col gap-3 bg-[#111827] border border-slate-800 rounded-xl p-5">
          {activeMode === 'amma' ? (
            <>
              <div className="space-y-1">
                <h2 className="text-base font-semibold text-slate-100">
                  Senior Fall Watch Telemetry
                </h2>
                <p className="text-xs text-slate-400">
                  {ammaTelemetry.stageLabel}
                </p>
              </div>

              {/* Status Banner Card */}
              <div
                className={`p-3.5 rounded-lg border ${
                  ammaTelemetry.phase === 'MONITORING'
                    ? 'bg-emerald-500/10 border-emerald-500/40'
                    : 'bg-red-500/15 border-red-500/60'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs text-slate-400">Inference Status</span>
                  {ammaTelemetry.phase === 'MONITORING' ? (
                    <ShieldCheck className="w-4 h-4 text-emerald-400" aria-hidden="true" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-red-400" aria-hidden="true" />
                  )}
                </div>
                <p
                  data-testid="amma-pose-status"
                  className={`mt-1 text-lg font-bold font-mono tracking-tight ${
                    ammaTelemetry.phase === 'MONITORING'
                      ? 'text-emerald-300'
                      : 'text-red-300'
                  }`}
                >
                  {ammaTelemetry.phase}
                </p>

                {ammaTelemetry.phase === '10s VOICE CHECK-IN' && (
                  <div className="mt-3 pt-3 border-t border-red-500/30 space-y-2.5">
                    <p className="text-xs text-red-100 tabular-nums">
                      &ldquo;Amma, are you okay?&rdquo; Auto-alerting Ramesh Uncle in{' '}
                      <span className="font-mono font-bold">{voiceCheckSec}s</span>
                    </p>
                    <button
                      type="button"
                      onClick={handleResetAmma}
                      className="w-full py-2 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition-colors cursor-pointer"
                    >
                      I&apos;m Fine (Cancel Voice Check-In)
                    </button>
                  </div>
                )}
              </div>

              {/* Synced Numeric Telemetry Metrics */}
              <div className="space-y-3 pt-1">
                <div className="p-3.5 rounded-lg bg-[#0b1120] border border-slate-800">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Torso Tilt Angle</span>
                    <span className="font-mono text-slate-500">Threshold &gt; 55°</span>
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between">
                    <span
                      data-testid="amma-torso-tilt"
                      className={`text-2xl font-bold font-mono tabular-nums ${
                        ammaTelemetry.torsoTiltDeg > 55
                          ? 'text-red-400'
                          : ammaTelemetry.torsoTiltDeg > 20
                            ? 'text-amber-400'
                            : 'text-emerald-400'
                      }`}
                    >
                      {ammaTelemetry.torsoTiltDeg.toFixed(0)}°
                    </span>
                    <span className="text-xs text-slate-400">
                      {ammaTelemetry.torsoTiltDeg > 55 ? 'Horizontal' : 'Upright'}
                    </span>
                  </div>
                </div>

                <div className="p-3.5 rounded-lg bg-[#0b1120] border border-slate-800">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>BBox Aspect Ratio (W/H)</span>
                    <span className="font-mono text-slate-500">Fall &gt; 1.35</span>
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between">
                    <span
                      data-testid="amma-bbox-ratio"
                      className={`text-2xl font-bold font-mono tabular-nums ${
                        ammaTelemetry.aspectRatio > 1.35 ? 'text-red-400' : 'text-cyan-300'
                      }`}
                    >
                      {ammaTelemetry.aspectRatio.toFixed(2)}
                    </span>
                    <span className="text-xs text-slate-400">
                      {ammaTelemetry.aspectRatio > 1.35 ? 'Wide / Prone' : 'Vertical'}
                    </span>
                  </div>
                </div>

                <div className="p-3.5 rounded-lg bg-[#0b1120] border border-slate-800">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Floor Stillness</span>
                    <span className="font-mono text-slate-500">Escalates @ 3.0s</span>
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between">
                    <span
                      data-testid="amma-floor-stillness"
                      className={`text-2xl font-bold font-mono tabular-nums ${
                        ammaTelemetry.floorStillnessSec >= 1.0
                          ? 'text-red-400'
                          : 'text-slate-200'
                      }`}
                    >
                      {ammaTelemetry.floorStillnessSec.toFixed(1)}s
                    </span>
                    <span className="text-xs text-slate-400">
                      {ammaTelemetry.floorStillnessSec >= 1.0
                        ? 'Motionless'
                        : 'Normal Movement'}
                    </span>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="space-y-1">
                <h2 className="text-base font-semibold text-slate-100">
                  KidsFit &amp; Study Posture
                </h2>
                <p className="text-xs text-slate-400">
                  Real-time ergonomic spine tracking &amp; active movement gamification.
                </p>
              </div>

              {/* Spine / Neck Tilt */}
              <div className="p-3.5 rounded-lg bg-[#0b1120] border border-slate-800">
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <span>Spine / Neck Tilt</span>
                  <span className="font-mono text-slate-500">Alert &gt; 22°</span>
                </div>
                <div className="mt-1.5 flex items-baseline justify-between">
                  <span
                    data-testid="aarav-spine-tilt"
                    className={`text-2xl font-bold font-mono tabular-nums ${
                      aaravTelemetry.isSlouching ? 'text-amber-400' : 'text-emerald-400'
                    }`}
                  >
                    {aaravTelemetry.spineTiltDeg.toFixed(0)}°
                  </span>
                  <span
                    className={`text-xs font-medium ${
                      aaravTelemetry.isSlouching ? 'text-amber-300' : 'text-emerald-300'
                    }`}
                  >
                    {aaravTelemetry.isSlouching ? 'Slouching' : 'Aligned (Good)'}
                  </span>
                </div>
              </div>

              {/* Posture Score */}
              <div className="p-3.5 rounded-lg bg-[#0b1120] border border-slate-800">
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <span>Posture Score</span>
                  <Activity className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
                </div>
                <div className="mt-1.5 flex items-baseline justify-between">
                  <span
                    data-testid="aarav-posture-score"
                    className={`text-2xl font-bold font-mono tabular-nums ${
                      aaravTelemetry.postureScore >= 80 ? 'text-emerald-400' : 'text-amber-400'
                    }`}
                  >
                    {aaravTelemetry.postureScore}
                    <span className="text-sm text-slate-500 font-normal">/100</span>
                  </span>
                  <span className="text-xs text-slate-400">
                    {aaravTelemetry.postureScore >= 80 ? 'Ergonomic Zone' : 'Needs Lift'}
                  </span>
                </div>
                <div className="mt-2.5 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      aaravTelemetry.postureScore >= 80 ? 'bg-emerald-500' : 'bg-amber-500'
                    }`}
                    style={{ width: `${aaravTelemetry.postureScore}%` }}
                  />
                </div>
              </div>

              {/* KidsFit Reps & Stars */}
              <div className="p-3.5 rounded-lg bg-[#0b1120] border border-slate-800 space-y-2.5">
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <span>KidsFit Reps &amp; Stars</span>
                  <span className="font-mono text-cyan-300">
                    {aaravState === 'kidsfit' ? 'Active Set' : 'Study Mode'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <div>
                    <span
                      data-testid="aarav-reps"
                      className="text-2xl font-bold font-mono tabular-nums text-cyan-300"
                    >
                      {aaravTelemetry.repsCompleted}
                    </span>
                    <span className="ml-1.5 text-xs text-slate-400">reps</span>
                  </div>

                  <div
                    className="flex items-center gap-1"
                    aria-label={`${aaravTelemetry.starsEarned} of 5 stars earned`}
                  >
                    {[1, 2, 3, 4, 5].map((starIdx) => (
                      <Star
                        key={starIdx}
                        className={`w-4 h-4 ${
                          starIdx <= aaravTelemetry.starsEarned
                            ? 'text-amber-400 fill-amber-400'
                            : 'text-slate-700'
                        }`}
                        aria-hidden="true"
                      />
                    ))}
                  </div>
                </div>
              </div>

              {/* Active Coaching Cue Card */}
              <div
                className={`mt-auto p-3.5 rounded-lg border text-xs ${
                  aaravTelemetry.isSlouching
                    ? 'bg-amber-500/10 border-amber-500/40 text-amber-200'
                    : 'bg-emerald-500/10 border-emerald-500/40 text-emerald-200'
                }`}
              >
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircle2 className="w-4 h-4 shrink-0" aria-hidden="true" />
                  <span>Voice Coach Cue</span>
                </div>
                <p className="mt-1 text-slate-200">&ldquo;{aaravTelemetry.coachingCue}&rdquo;</p>
              </div>
            </>
          )}
        </aside>
      </div>
    </section>
  );
}
