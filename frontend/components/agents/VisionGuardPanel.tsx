"use client";

import { useEffect, useRef, useState } from "react";
import { Activity, AlertOctagon, Box, Camera, CameraOff, Dumbbell, FileDown, FileVideo, MapPin, ShieldCheck, Upload } from "lucide-react";
import { apiGet, apiPost, mediaUrl } from "@/lib/api";
import { FallDetectorState } from "@/lib/pose/fallDetector";
import { ExerciseId, PostureTracker } from "@/lib/pose/posture";
import { getAuthProfile } from "@/lib/auth";
import { resolvePersonaDisplay } from "@/lib/persona";
import { useKutumbStore } from "@/lib/store";
import { speakBrowserText } from "@/lib/tts";
import { HouseRescueTwin } from "@/components/vision/HouseRescueTwin";
import { EdgePoseSimulator } from "@/components/vision/EdgePoseSimulator";

const POSE_CONNECTIONS: Array<[number, number]> = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24], [23, 25], [25, 27], [24, 26], [26, 28],
];

export default function VisionGuardPanel() {
  const refreshAll = useKutumbStore((s) => s.refreshAll);
  const familyOverview = useKutumbStore((s) => s.familyOverview);
  const persona = resolvePersonaDisplay(getAuthProfile() || familyOverview, familyOverview?.members);
  const isDemo = persona.isDemo;
  const elderCallName = persona.elderHonorific["en-IN"];
  const emergencyName = persona.emergencyContactName;
  const livingArrangement: string = familyOverview?.living_arrangement || (isDemo ? "remote" : "co_located");
  const twinLabel =
    livingArrangement === "remote"
      ? `${persona.elderName}'s Home Twin`
      : "Shared Family House Twin";

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const uploadVideoRef = useRef<HTMLVideoElement | null>(null);
  const uploadCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const uploadRafRef = useRef<number | null>(null);
  const uploadUrlRef = useRef<string | null>(null);
  const uploadFallTriggeredRef = useRef<boolean>(false);
  const uploadSlouchTriggeredRef = useRef<boolean>(false);
  const monotonicTsBaseRef = useRef<number>(0);
  const lastSentTsRef = useRef<number>(0);
  const rafRef = useRef<number | null>(null);
  const landmarkerRef = useRef<any>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fallDetectorRef = useRef(new FallDetectorState());
  const postureRef = useRef(new PostureTracker());

  const [visionTab, setVisionTab] = useState<"twin" | "pose_sim" | "webcam" | "video_file">(
    isDemo ? "twin" : "webcam"
  );
  const [uploadVideoUrl, setUploadVideoUrl] = useState<string | null>(null);
  const [uploadPostureState, setUploadPostureState] = useState<"normal" | "slouching" | "fall">("normal");
  const [slouchBanner, setSlouchBanner] = useState<string | null>(null);
  const [uploadStatus, setUploadStatus] = useState(
    "Select a local .mp4 or .webm clip to run frame-by-frame in-browser MediaPipe Pose fall detection."
  );
  const [mode, setMode] = useState<"fall_watch" | "posture">("fall_watch");
  const [exercise, setExercise] = useState<ExerciseId>("squat");
  const modeRef = useRef(mode);
  modeRef.current = mode;

  const [cameraActive, setCameraActive] = useState(false);
  const [statusMsg, setStatusMsg] = useState("Camera standby — click Start Live Webcam or Simulate Fall.");
  const [telemetry, setTelemetry] = useState({
    torsoAngle: 0,
    aspectRatio: 0.48,
    hipVelocity: 0,
    stillness: 0,
    repCount: 0,
    kneeAngle: 175,
    feedback: "Stand in frame for 33-point skeletal tracking.",
  });
  const [visionState, setVisionState] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [countdownSec, setCountdownSec] = useState<number | null>(null);
  const welfareRecRef = useRef<any>(null);

  useEffect(() => {
    if (visionState?.status !== "welfare_check_pending") {
      setCountdownSec(null);
      try {
        welfareRecRef.current?.stop();
      } catch {}
      return;
    }
    setCountdownSec(10);

    // Optional live spoken "yes" / "I'm fine" listener to cancel escalation hands-free
    const SpeechRec =
      typeof window !== "undefined"
        ? (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
        : null;
    if (SpeechRec) {
      try {
        const rec = new SpeechRec();
        rec.lang = "en-IN";
        rec.continuous = true;
        rec.interimResults = true;
        rec.onresult = (ev: any) => {
          const text = Array.from(ev.results)
            .map((r: any) => r[0].transcript)
            .join(" ")
            .toLowerCase();
          if (/\b(yes|okay|ok|fine|safe)\b/.test(text)) {
            respondOk();
          }
        };
        rec.start();
        welfareRecRef.current = rec;
      } catch {}
    }

    const interval = setInterval(() => {
      setCountdownSec((prev) => {
        if (prev === null || prev <= 1) {
          clearInterval(interval);
          // Poll backend once countdown expires so Emergency Brief PDF + RED status surface immediately
          setTimeout(() => {
            apiGet<any>("/api/vision/status")
              .then((st) => {
                setVisionState(st);
                refreshAll();
              })
              .catch(() => {});
          }, 900);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => {
      clearInterval(interval);
      try {
        welfareRecRef.current?.stop();
      } catch {}
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visionState?.status]);

  useEffect(() => {
    if (!isDemo && (visionTab === "twin" || visionTab === "pose_sim")) {
      setVisionTab("webcam");
    }
  }, [isDemo, visionTab]);

  useEffect(() => {
    apiGet<any>("/api/vision/status")
      .then((res) => setVisionState(res))
      .catch(() => {});
    return () => {
      stopCamera();
      if (uploadRafRef.current) cancelAnimationFrame(uploadRafRef.current);
      if (uploadUrlRef.current) URL.revokeObjectURL(uploadUrlRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const ensureLandmarker = async () => {
    if (landmarkerRef.current) return landmarkerRef.current;
    const vision = await import("@mediapipe/tasks-vision");
    const fileset = await vision.FilesetResolver.forVisionTasks("/mediapipe/wasm");
    const landmarker = await vision.PoseLandmarker.createFromOptions(fileset, {
      baseOptions: {
        modelAssetPath: "/mediapipe/pose_landmarker_lite.task",
        delegate: "CPU",
      },
      runningMode: "VIDEO",
      numPoses: 1,
    });
    landmarkerRef.current = landmarker;
    return landmarker;
  };

  const handleVideoFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    stopCamera();
    if (uploadRafRef.current) cancelAnimationFrame(uploadRafRef.current);
    if (uploadUrlRef.current) URL.revokeObjectURL(uploadUrlRef.current);

    const url = URL.createObjectURL(file);
    uploadUrlRef.current = url;
    uploadFallTriggeredRef.current = false;
    uploadSlouchTriggeredRef.current = false;
    // Advance monotonic base so MediaPipe VIDEO mode never receives a backward timestamp on re-upload/replay
    monotonicTsBaseRef.current = lastSentTsRef.current + 100;
    fallDetectorRef.current.reset();
    setVisionState(null);
    setSlouchBanner(null);
    setUploadPostureState("normal");
    setUploadVideoUrl(url);
    setUploadStatus(`Loading MediaPipe PoseLandmarker for "${file.name}"...`);

    try {
      const lm = await ensureLandmarker();
      setUploadStatus(`Analyzing "${file.name}" in real time (Normal vs. Slouching vs. Fall)...`);

      const startLoop = () => {
        const vid = uploadVideoRef.current;
        const canvas = uploadCanvasRef.current;
        if (!vid || !canvas) return;
        let lastVideoTime = -1;

        const tick = () => {
          if (!vid || vid.paused || vid.ended) return;
          if (vid.readyState >= 2 && vid.currentTime !== lastVideoTime) {
            // If user rewound / replayed video, advance monotonic base and reset detector cleanly
            if (lastVideoTime >= 0 && vid.currentTime < lastVideoTime) {
              monotonicTsBaseRef.current = lastSentTsRef.current + 100;
              uploadFallTriggeredRef.current = false;
              uploadSlouchTriggeredRef.current = false;
              fallDetectorRef.current.reset();
              setSlouchBanner(null);
              setUploadPostureState("normal");
            }
            lastVideoTime = vid.currentTime;
            canvas.width = vid.videoWidth || 640;
            canvas.height = vid.videoHeight || 360;
            const ctx = canvas.getContext("2d");
            if (ctx) {
              ctx.clearRect(0, 0, canvas.width, canvas.height);
              const rawMs = Math.max(1, Math.round(vid.currentTime * 1000));
              const tsMs = Math.max(lastSentTsRef.current + 1, monotonicTsBaseRef.current + rawMs);
              lastSentTsRef.current = tsMs;
              const res = lm.detectForVideo(vid, tsMs);
              const pose = res?.landmarks?.[0];
              if (pose && pose.length >= 28) {
                const fm = fallDetectorRef.current.evaluate(pose, rawMs, canvas.width, canvas.height);
                setUploadPostureState(fm.postureState);
                ctx.strokeStyle =
                  fm.postureState === "fall" ? "#ef4444" : fm.postureState === "slouching" ? "#f59e0b" : "#22d3ee";
                ctx.lineWidth = 3;
                for (const [a, b] of POSE_CONNECTIONS) {
                  const pa = pose[a];
                  const pb = pose[b];
                  if (pa && pb) {
                    ctx.beginPath();
                    ctx.moveTo(pa.x * canvas.width, pa.y * canvas.height);
                    ctx.lineTo(pb.x * canvas.width, pb.y * canvas.height);
                    ctx.stroke();
                  }
                }
                for (const pt of pose) {
                  ctx.beginPath();
                  ctx.arc(pt.x * canvas.width, pt.y * canvas.height, 4, 0, Math.PI * 2);
                  ctx.fillStyle = fm.postureState === "fall" ? "#ef4444" : "#f59e0b";
                  ctx.fill();
                }

                setTelemetry((prev) => ({
                  ...prev,
                  torsoAngle: fm.torsoAngleDeg,
                  aspectRatio: fm.bboxAspectRatio,
                  hipVelocity: fm.hipVelocity,
                  stillness: fm.stillnessSec,
                  feedback: fm.statusReason,
                }));

                // Separate State 1: SLOUCHING (Amber posture advisory — NEVER fires Fall SOS!)
                if (fm.slouchDetected && !uploadSlouchTriggeredRef.current && !uploadFallTriggeredRef.current) {
                  uploadSlouchTriggeredRef.current = true;
                  const sMsg = `SLOUCHING DETECTED at ${vid.currentTime.toFixed(1)}s (Torso ${fm.torsoAngleDeg}°, held ${fm.slouchSec}s) — Posture advisory only, NOT a fall.`;
                  setSlouchBanner(sMsg);
                  setUploadStatus(sMsg);
                  apiPost<any>("/api/vision/event", {
                    mode: "fall_watch",
                    event_type: "slouch_detected",
                    torso_angle_deg: fm.torsoAngleDeg,
                    bbox_aspect_ratio: fm.bboxAspectRatio,
                    hip_velocity: fm.hipVelocity,
                    stillness_sec: fm.slouchSec,
                    posture_feedback: sMsg,
                    simulated: false,
                  })
                    .then((evRes) => {
                      setVisionState(evRes);
                      refreshAll();
                    })
                    .catch(() => {});
                }

                // Separate State 2: CONFIRMED FALL (strict horizontal collapse + >= 1.5s stillness — NO 1-frame shortcut!)
                if (fm.fallDetected && !uploadFallTriggeredRef.current) {
                  uploadFallTriggeredRef.current = true;
                  setSlouchBanner(null);
                  setUploadStatus(
                    `CONFIRMED FALL at ${vid.currentTime.toFixed(1)}s in "${file.name}" (Torso ${fm.torsoAngleDeg}°, Aspect ${fm.bboxAspectRatio}, Still ${fm.stillnessSec}s) — 10s Fall Check-In Active!`
                  );
                  speakBrowserText(
                    "Possible fall detected. Are you okay? Say yes or tap I am fine within 10 seconds.",
                    "en-IN"
                  );
                  apiPost<any>("/api/vision/event", {
                    mode: "fall_watch",
                    event_type: "possible_fall",
                    torso_angle_deg: fm.torsoAngleDeg,
                    bbox_aspect_ratio: fm.bboxAspectRatio,
                    hip_velocity: fm.hipVelocity,
                    stillness_sec: Math.max(fm.stillnessSec, 1.5),
                    simulated: false,
                  })
                    .then((evRes) => {
                      setVisionState(evRes);
                      refreshAll();
                    })
                    .catch(() => {});
                }
              }
            }
          }
          uploadRafRef.current = requestAnimationFrame(tick);
        };
        uploadRafRef.current = requestAnimationFrame(tick);
      };

      setTimeout(() => {
        const vid = uploadVideoRef.current;
        if (vid) {
          vid.onplay = startLoop;
          vid.play().catch(() => {});
        }
      }, 150);
    } catch (err: any) {
      setUploadStatus(`PoseLandmarker error: ${err?.message || "Could not analyze video"}`);
    } finally {
      e.target.value = "";
    }
  };

  const stopCamera = () => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
    setStatusMsg("Camera stopped.");
  };

  const startCamera = async () => {
    try {
      setStatusMsg("Initializing MediaPipe Pose Landmarker (WASM 33-pt)...");
      const vision = await import("@mediapipe/tasks-vision");
      const fileset = await vision.FilesetResolver.forVisionTasks("/mediapipe/wasm");
      const landmarker = await vision.PoseLandmarker.createFromOptions(fileset, {
        baseOptions: {
          modelAssetPath: "/mediapipe/pose_landmarker_lite.task",
          delegate: "CPU",
        },
        runningMode: "VIDEO",
        numPoses: 1,
      });
      landmarkerRef.current = landmarker;

      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 360, facingMode: "user" },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      fallDetectorRef.current.reset();
      postureRef.current.reset();
      setCameraActive(true);
      setStatusMsg("MediaPipe Pose 33-point skeletal tracking LIVE (30 FPS WASM).");

      const loop = () => {
        const video = videoRef.current;
        const canvas = canvasRef.current;
        const lm = landmarkerRef.current;
        if (!video || !canvas || !lm || video.readyState < 2) {
          rafRef.current = requestAnimationFrame(loop);
          return;
        }
        const ctx = canvas.getContext("2d");
        if (!ctx) return;

        canvas.width = video.videoWidth || 640;
        canvas.height = video.videoHeight || 360;
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

        const nowMs = performance.now();
        const result = lm.detectForVideo(video, nowMs);
        const pose = result?.landmarks?.[0];
        if (pose && pose.length >= 28) {
          // Draw 33-point skeleton
          ctx.strokeStyle = modeRef.current === "fall_watch" ? "#22d3ee" : "#34d399";
          ctx.lineWidth = 3;
          for (const [a, b] of POSE_CONNECTIONS) {
            const pa = pose[a];
            const pb = pose[b];
            if (pa && pb) {
              ctx.beginPath();
              ctx.moveTo(pa.x * canvas.width, pa.y * canvas.height);
              ctx.lineTo(pb.x * canvas.width, pb.y * canvas.height);
              ctx.stroke();
            }
          }
          for (const pt of pose) {
            ctx.beginPath();
            ctx.arc(pt.x * canvas.width, pt.y * canvas.height, 4, 0, Math.PI * 2);
            ctx.fillStyle = "#f59e0b";
            ctx.fill();
          }

          if (modeRef.current === "fall_watch") {
            const fm = fallDetectorRef.current.evaluate(pose, nowMs, canvas.width, canvas.height);
            setTelemetry((prev) => ({
              ...prev,
              torsoAngle: fm.torsoAngleDeg,
              aspectRatio: fm.bboxAspectRatio,
              hipVelocity: fm.hipVelocity,
              stillness: fm.stillnessSec,
              feedback: fm.statusReason,
            }));
            if (fm.slouchDetected) {
              const sMsg = `SLOUCHING DETECTED (Torso ${fm.torsoAngleDeg}°, held ${fm.slouchSec}s) — Posture advisory only, NOT a fall.`;
              setSlouchBanner(sMsg);
              setStatusMsg(sMsg);
              apiPost<any>("/api/vision/event", {
                mode: "fall_watch",
                event_type: "slouch_detected",
                torso_angle_deg: fm.torsoAngleDeg,
                bbox_aspect_ratio: fm.bboxAspectRatio,
                hip_velocity: fm.hipVelocity,
                stillness_sec: fm.slouchSec,
                posture_feedback: sMsg,
                simulated: false,
              })
                .then((res) => {
                  setVisionState(res);
                  refreshAll();
                })
                .catch(() => {});
            }
            if (fm.fallDetected) {
              setSlouchBanner(null);
              setStatusMsg("CONFIRMED FALL DETECTED! Initiating KathaPulse 10s voice check...");
              speakBrowserText(
                `${elderCallName}, are you okay? Say yes or I will alert ${emergencyName} in 10 seconds.`,
                "en-IN"
              );
              apiPost<any>("/api/vision/event", {
                mode: "fall_watch",
                event_type: "possible_fall",
                torso_angle_deg: fm.torsoAngleDeg,
                bbox_aspect_ratio: fm.bboxAspectRatio,
                hip_velocity: fm.hipVelocity,
                stillness_sec: fm.stillnessSec,
                simulated: false,
              })
                .then((res) => {
                  setVisionState(res);
                  refreshAll();
                })
                .catch(() => {});
            }
          } else {
            const pm = postureRef.current.evaluate(pose, nowMs);
            setTelemetry((prev: any) => ({
              ...prev,
              repCount: pm.repCount,
              kneeAngle: pm.exercise === "bicep_curl" ? pm.elbowAngleDeg : pm.exercise === "arm_raise" ? pm.shoulderAngleDeg : pm.kneeAngleDeg,
              feedback: pm.feedback,
              formScore: pm.formScore,
              visibilityOk: pm.visibilityOk,
              holdProgressPct: pm.holdProgressPct,
            }));
            if (pm.repIncremented) {
              speakBrowserText(`Rep ${pm.repCount}! Great form!`, "en-IN");
              apiPost<any>("/api/vision/event", {
                mode: "posture",
                event_type: "posture_rep",
                rep_count: pm.repCount,
                posture_feedback: pm.feedback,
              }).catch(() => {});
            }
          }
        }
        rafRef.current = requestAnimationFrame(loop);
      };
      rafRef.current = requestAnimationFrame(loop);
    } catch (err: any) {
      setStatusMsg(
        `Webcam unavailable or permission denied (${err?.message || "no device"}). Use Simulate Fall below for live stage demo.`
      );
      setCameraActive(false);
    }
  };

  const simulateFall = async () => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/vision/event", {
        mode: "fall_watch",
        event_type: "possible_fall",
        torso_angle_deg: 79.5,
        bbox_aspect_ratio: 1.62,
        hip_velocity: 2.38,
        stillness_sec: 3.4,
        simulated: true,
      });
      setVisionState(res);
      setStatusMsg("POSSIBLE FALL DETECTED — 10-second KathaPulse voice check active on Amma's Phone!");
      speakBrowserText(
        "Amma, are you okay? Say yes or tap the green button, or I will call Rahul in 10 seconds.",
        "en-IN"
      );
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  const respondOk = async () => {
    const res = await apiPost<any>("/api/vision/welfare-response", {
      responded_ok: true,
      transcript: "Yes, I am fine, just dropped my spectacles",
    });
    setVisionState(res);
    setStatusMsg("Amma confirmed safe — escalation cancelled.");
    await refreshAll();
  };

  const triggerSimulatorFallAlert = async (info: {
    room: string;
    torsoAngleDeg: number;
    stillnessSec: number;
    source: string;
  }) => {
    setBusy(true);
    try {
      const res = await apiPost<any>("/api/vision/event", {
        mode: "fall_watch",
        event_type: "possible_fall",
        torso_angle_deg: info.torsoAngleDeg,
        bbox_aspect_ratio: 1.64,
        hip_velocity: 2.4,
        stillness_sec: info.stillnessSec,
        simulated: true,
      });
      setVisionState(res);
      setStatusMsg(`${info.source}: POSSIBLE FALL DETECTED (${info.room}) — SOS / SNS Red Alert wired!`);
      speakBrowserText(
        "Amma, are you okay? Say yes or tap I'm fine, or I will call Rahul in 10 seconds.",
        "en-IN"
      );
      await refreshAll();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* VisionGuard Command Bar: Demo shows 3D Twin + Pose AI + Webcam + Video Upload; Non-Demo shows ONLY Webcam + Video Upload */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-slate-800 bg-slate-900/90 p-1.5">
        <div className="flex flex-wrap items-center gap-1">
          {isDemo && (
            <>
              <button
                type="button"
                onClick={() => {
                  stopCamera();
                  setVisionTab("twin");
                }}
                data-testid="vision-tab-twin"
                className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold transition ${
                  visionTab === "twin"
                    ? "bg-cyan-500/20 text-cyan-200 border border-cyan-500/40"
                    : "text-slate-400 hover:text-white border border-transparent"
                }`}
              >
                <Box className="h-3.5 w-3.5" />
                {twinLabel}
              </button>
              <button
                type="button"
                onClick={() => {
                  stopCamera();
                  setVisionTab("pose_sim");
                }}
                data-testid="vision-tab-pose"
                className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold transition ${
                  visionTab === "pose_sim"
                    ? "bg-cyan-500/20 text-cyan-200 border border-cyan-500/40"
                    : "text-slate-400 hover:text-white border border-transparent"
                }`}
              >
                <Activity className="h-3.5 w-3.5" />
                Edge Pose AI Simulator
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => setVisionTab("webcam")}
            data-testid="vision-tab-webcam"
            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold transition ${
              visionTab === "webcam"
                ? "bg-emerald-500/20 text-emerald-200 border border-emerald-500/40"
                : "text-slate-400 hover:text-white border border-transparent"
            }`}
          >
            <Camera className="h-3.5 w-3.5" />
            Live Webcam
          </button>
          <button
            type="button"
            onClick={() => {
              stopCamera();
              setVisionTab("video_file");
            }}
            data-testid="vision-tab-video-file"
            className={`flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold transition ${
              visionTab === "video_file"
                ? "bg-amber-500/20 text-amber-200 border border-amber-500/40"
                : "text-slate-400 hover:text-white border border-transparent"
            }`}
          >
            <FileVideo className="h-3.5 w-3.5" />
            Upload Video File (.mp4 / .webm)
          </button>
        </div>

        {/* Remote Care Location Alignment Pill (never contradicts Bengaluru vs Vijayawada!) */}
        {isDemo && livingArrangement === "remote" && (
          <div
            data-testid="remote-aarav-pill"
            className="flex items-center gap-1.5 rounded-full border border-indigo-400/40 bg-indigo-950/60 px-3 py-1 text-[11px] font-semibold text-indigo-200"
          >
            <MapPin className="h-3 w-3 text-cyan-300" />
            Aarav • Bengaluru Remote Link (25°C · Transit Safe)
          </div>
        )}
      </div>

      {isDemo && visionTab === "twin" && (
        <div className="space-y-2 rounded-2xl border border-slate-800 bg-[#0b1120] p-3 text-slate-100">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-xs">
            <span className="font-bold text-cyan-200">
              {twinLabel} — Elder Fall &amp; Rescue Path Monitoring
            </span>
            {livingArrangement === "remote" && (
              <span className="text-[11px] text-slate-400">
                Dedicated to Savitri Devi&apos;s Vijayawada home · Aarav monitored remotely in Bengaluru
              </span>
            )}
          </div>
          <HouseRescueTwin onFallAlertDispatch={triggerSimulatorFallAlert} />
        </div>
      )}

      {isDemo && visionTab === "pose_sim" && (
        <div className="rounded-2xl border border-slate-800 bg-[#0b1120] p-3 text-slate-100">
          <EdgePoseSimulator onFallAlertDispatch={triggerSimulatorFallAlert} />
        </div>
      )}

      {visionTab === "video_file" && (
        <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-950/90 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-slate-300">{uploadStatus}</p>
            <label
              data-testid="upload-video-input-label"
              className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-amber-500 px-4 py-2 text-xs font-extrabold text-slate-950 hover:bg-amber-400"
            >
              <Upload className="h-3.5 w-3.5" />
              Select .mp4 / .webm Video
              <input
                type="file"
                accept="video/mp4,video/webm,.mp4,.webm"
                onChange={handleVideoFileUpload}
                className="hidden"
              />
            </label>
          </div>

          <div className="relative mx-auto overflow-hidden rounded-2xl border border-slate-800 bg-black">
            {uploadVideoUrl ? (
              <div className="relative">
                <video
                  ref={uploadVideoRef}
                  src={uploadVideoUrl}
                  controls
                  playsInline
                  className="max-h-[360px] w-full bg-black object-contain"
                />
                <canvas
                  ref={uploadCanvasRef}
                  className="pointer-events-none absolute inset-0 h-full w-full object-contain"
                />
                <div
                  data-testid="video-live-posture-pill"
                  className={`pointer-events-none absolute left-3 top-3 rounded-full border px-3 py-1 text-[11px] font-extrabold shadow-md ${
                    uploadPostureState === "fall"
                      ? "border-rose-400 bg-rose-600/95 text-white"
                      : uploadPostureState === "slouching"
                      ? "border-amber-300 bg-amber-500/95 text-slate-950"
                      : "border-emerald-300 bg-emerald-600/90 text-white"
                  }`}
                >
                  {uploadPostureState === "fall"
                    ? "🔴 FALL CONFIRMED"
                    : uploadPostureState === "slouching"
                    ? "🟡 SLOUCHING (POSTURE ADVISORY)"
                    : "🟢 NORMAL POSTURE"}
                </div>
              </div>
            ) : (
              <div className="flex h-[240px] flex-col items-center justify-center p-6 text-center text-slate-400">
                <FileVideo className="h-10 w-10 text-amber-400/70" />
                <p className="mt-2 font-semibold text-slate-200">
                  In-Browser MediaPipe Pose Video Fall Analyzer
                </p>
                <p className="mt-1 max-w-md text-[11px] text-slate-400">
                  100% private local WebAssembly processing — upload any test fall video (.mp4 or .webm) to draw 33-point skeletal landmarks and trigger the 10-second spoken welfare countdown.
                </p>
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[10px] text-slate-400">Torso Tilt Angle</div>
              <div className="text-sm font-bold text-cyan-300">{telemetry.torsoAngle}°</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[10px] text-slate-400">BBox Aspect Ratio</div>
              <div className="text-sm font-bold text-amber-300">{telemetry.aspectRatio}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[10px] text-slate-400">Hip Drop Velocity</div>
              <div className="text-sm font-bold text-rose-300">{telemetry.hipVelocity}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
              <div className="text-[10px] text-slate-400">Floor Stillness</div>
              <div className="text-sm font-bold text-emerald-300">{telemetry.stillness}s</div>
            </div>
          </div>
        </div>
      )}

      {visionTab === "webcam" && (
        <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 p-1">
          <button
            onClick={() => setMode("fall_watch")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold ${
              mode === "fall_watch" ? "bg-cyan-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            Senior Fall Watch
          </button>
          <button
            onClick={() => setMode("posture")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold ${
              mode === "posture" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            <Dumbbell className="h-3.5 w-3.5" />
            KidsFit / Rehab Posture
          </button>
          {mode === "posture" && (
            <select
              value={exercise}
              onChange={(e) => {
                const ex = e.target.value as ExerciseId;
                setExercise(ex);
                postureRef.current.setExercise(ex);
              }}
              data-testid="posture-exercise-select"
              className="rounded-lg border border-emerald-500/40 bg-slate-900 px-2.5 py-1.5 text-xs font-bold text-emerald-200"
            >
              <option value="squat">Squats (Knee &amp; Hip Hold)</option>
              <option value="arm_raise">Overhead Arm Raises</option>
              <option value="bicep_curl">Rehab Bicep Curls</option>
            </select>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!cameraActive ? (
            <button
              onClick={startCamera}
              className="flex items-center gap-1.5 rounded-lg bg-cyan-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-cyan-500"
            >
              <Camera className="h-3.5 w-3.5" />
              Start Live MediaPipe Webcam
            </button>
          ) : (
            <button
              onClick={stopCamera}
              className="flex items-center gap-1.5 rounded-lg bg-slate-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-slate-600"
            >
              <CameraOff className="h-3.5 w-3.5" />
              Stop Webcam
            </button>
          )}
          <button
            onClick={simulateFall}
            disabled={busy}
            data-testid="simulate-fall-btn"
            className="flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
          >
            <AlertOctagon className="h-3.5 w-3.5" />
            Simulate Fall Event
          </button>
        </div>
      </div>

      {/* Video + Canvas */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-950">
        <video ref={videoRef} playsInline muted className="hidden" />
        <canvas
          ref={canvasRef}
          width={640}
          height={320}
          className="h-[280px] w-full object-contain bg-[#060911]"
        />
        {!cameraActive && (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center p-4 text-center">
            <Camera className="h-10 w-10 text-cyan-500/60" />
            <p className="mt-2 max-w-md text-xs text-slate-300">{statusMsg}</p>
            <p className="mt-1 font-mono text-[10px] text-slate-500">
              Runs @mediapipe/tasks-vision PoseLandmarker 100% locally via WebAssembly — zero video uploaded to cloud.
            </p>
          </div>
        )}
      </div>

      {/* Live Telemetry */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
          <div className="text-[10px] text-slate-400">Torso Tilt Angle</div>
          <div className="text-sm font-bold text-cyan-300">{telemetry.torsoAngle}°</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
          <div className="text-[10px] text-slate-400">BBox Aspect Ratio</div>
          <div className="text-sm font-bold text-amber-300">{telemetry.aspectRatio}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
          <div className="text-[10px] text-slate-400">
            {mode === "fall_watch" ? "Floor Stillness" : "Knee Angle"}
          </div>
          <div className="text-sm font-bold text-rose-300">
            {mode === "fall_watch" ? `${telemetry.stillness}s` : `${telemetry.kneeAngle}°`}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-2.5">
          <div className="text-[10px] text-slate-400">
            {mode === "fall_watch" ? "Status" : "Verified Reps · Form"}
          </div>
          <div className="text-sm font-bold text-emerald-300">
            {mode === "fall_watch"
              ? visionState?.status || "monitoring"
              : `${telemetry.repCount} reps${typeof (telemetry as any).formScore === "number" ? ` · ${(telemetry as any).formScore}%` : ""}`}
          </div>
        </div>
      </div>
        </div>
      )}

      {slouchBanner && visionState?.status !== "welfare_check_pending" && (
        <div
          data-testid="slouch-advisory-banner"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/60 bg-amber-950/40 p-3 text-xs text-amber-100"
        >
          <div>
            <div className="font-bold text-amber-300">Posture Advisory — Slouching Detected (No Fall SOS Triggered)</div>
            <div className="text-[11px] text-amber-100/90">{slouchBanner}</div>
          </div>
          <button
            type="button"
            onClick={() => setSlouchBanner(null)}
            className="rounded-lg border border-amber-400/50 px-3 py-1 text-[11px] font-bold text-amber-200 hover:bg-amber-900/50"
          >
            Dismiss
          </button>
        </div>
      )}

      {visionState?.status === "welfare_check_pending" && (
        <div
          data-testid="welfare-countdown-banner"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border-2 border-amber-400/70 bg-amber-950/50 p-3.5 text-xs text-amber-100"
        >
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-400 font-mono text-lg font-black text-slate-950">
              {countdownSec ?? 10}s
            </span>
            <div>
              <div className="font-bold text-amber-200">
                10-Second Spoken Welfare Check Active — Listening for &quot;YES&quot;
              </div>
              <div className="text-[11px] text-amber-100/90">
                &quot;{elderCallName}, are you okay? Say YES or tap I&apos;m Fine — auto-escalates to RED ALERT + Doctor Brief at 0s.&quot;
              </div>
            </div>
          </div>
          <button
            onClick={respondOk}
            className="rounded-lg bg-emerald-500 px-4 py-2 font-extrabold text-slate-950 hover:bg-emerald-400"
          >
            Tap &quot;I&apos;m Fine&quot; (Cancel to GREEN)
          </button>
        </div>
      )}

      {visionState?.emergency_brief_url && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/50 bg-rose-950/40 p-3 text-xs text-rose-100">
          <span>RED ESCALATION ACTIVE — 1-Page Emergency Medical Brief generated for Dr. Srinivas Rao.</span>
          <a
            href={mediaUrl(visionState.emergency_brief_url)}
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 font-bold text-white hover:bg-rose-500"
          >
            <FileDown className="h-3.5 w-3.5" />
            Download Emergency Brief PDF
          </a>
        </div>
      )}
    </div>
  );
}
