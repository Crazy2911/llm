"use client";

import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Compass,
  Navigation,
  RotateCcw,
  ShieldCheck,
  UserCheck,
  VideoOff,
} from 'lucide-react';
import {
  AARAV_STUDY_POS,
  AMMA_PATROL_WAYPOINTS,
  CCTV_MARKERS,
  FallRoomId,
  getCameraPresetForScenario,
  getRescueTelemetry,
  sampleClosedPatrol,
  TwinScenario,
} from '@/lib/houseTwinModel';
import {
  buildArticulatedAvatar,
  buildCctvCameras,
  buildHouseArchitecture,
  buildHouseFurniture,
  buildRescuePathVisuals,
} from '@/lib/houseTwinBuilders';

const _targetCamPos = new THREE.Vector3();
const _targetLookAt = new THREE.Vector3();
const _crimsonColor = new THREE.Color(0xef4444);

function detectSoftwareGl(): boolean {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const param = ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER;
    const gpu = String(gl.getParameter(param));
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return /SwiftShader|llvmpipe|softpipe|Software|Basic Render/i.test(gpu);
  } catch {
    return true;
  }
}

export interface HouseRescueTwinProps {
  onFallAlertDispatch?: (info: {
    room: string;
    torsoAngleDeg: number;
    stillnessSec: number;
    source: string;
  }) => void;
}

export function HouseRescueTwin({ onFallAlertDispatch }: HouseRescueTwinProps = {}) {
  const canvasMountRef = useRef<HTMLDivElement | null>(null);
  const onFallDispatchRef = useRef(onFallAlertDispatch);
  onFallDispatchRef.current = onFallAlertDispatch;

  const [scenario, setScenario] = useState<TwinScenario>('patrol');
  const [fallRoom, setFallRoom] = useState<FallRoomId>('living');
  const [countdownSec, setCountdownSec] = useState<number>(10);
  const [alertDispatched, setAlertDispatched] = useState<boolean>(false);
  const [webglError, setWebglError] = useState<string | null>(null);

  // Keep mutable simulation config in refs so WebGLRenderer mounts exactly once
  const simRef = useRef<{
    scenario: TwinScenario;
    fallRoom: FallRoomId;
    fallStartTime: number;
    cameraGoalActive: boolean;
    cameraGoalPos: [number, number, number];
    cameraGoalTarget: [number, number, number];
    rebuildRescuePath: ((roomId: FallRoomId | null) => void) | null;
  }>({
    scenario: 'patrol',
    fallRoom: 'living',
    fallStartTime: 0,
    cameraGoalActive: false,
    cameraGoalPos: [0.5, 11.2, 12.2],
    cameraGoalTarget: [0, 0.2, 0.3],
    rebuildRescuePath: null,
  });

  // Sync React state transitions into the 3D scene smoothly without remounting WebGL
  useEffect(() => {
    const preset = getCameraPresetForScenario(scenario, fallRoom);
    simRef.current.scenario = scenario;
    simRef.current.fallRoom = fallRoom;
    simRef.current.cameraGoalPos = preset.position;
    simRef.current.cameraGoalTarget = preset.target;
    simRef.current.cameraGoalActive = true;

    if (scenario === 'amma_fall') {
      simRef.current.fallStartTime = performance.now() / 1000;
      simRef.current.rebuildRescuePath?.(fallRoom);
    } else {
      simRef.current.rebuildRescuePath?.(null);
    }
  }, [scenario, fallRoom]);

  // 10-second interactive countdown when Amma fall is active
  useEffect(() => {
    if (scenario !== 'amma_fall') {
      setCountdownSec(10);
      setAlertDispatched(false);
      return;
    }
    setCountdownSec(10);
    setAlertDispatched(false);

    const timer = window.setInterval(() => {
      setCountdownSec((prev) => {
        if (prev <= 1) {
          setAlertDispatched(true);
          onFallDispatchRef.current?.({
            room: fallRoom,
            torsoAngleDeg: 81.2,
            stillnessSec: 10.0,
            source: '3D Kanuru House Rescue Twin',
          });
          window.clearInterval(timer);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => window.clearInterval(timer);
  }, [scenario, fallRoom]);

  // Mount Three.js scene once
  useEffect(() => {
    const container = canvasMountRef.current;
    if (!container) return;

    const isSoftwareGl = detectSoftwareGl();
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: !isSoftwareGl,
        powerPreference: 'high-performance',
      });
    } catch {
      setWebglError('WebGL is unavailable in this browser context.');
      return;
    }

    const width = Math.max(container.clientWidth, 320);
    const height = Math.max(container.clientHeight, 320);

    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    renderer.setPixelRatio(isSoftwareGl ? 1 : Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = !isSoftwareGl;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.setSize(width, height);
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1120);
    scene.fog = new THREE.FogExp2(0x0b1120, 0.017);

    // Studio PBR environment reflection on all devices
    const pmremGenerator = new THREE.PMREMGenerator(renderer);
    const envRT = pmremGenerator.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = envRT.texture;
    pmremGenerator.dispose();

    // Camera + OrbitControls
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0.5, 11.2, 12.2);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0.2, 0.3);
    controls.enableDamping = !isSoftwareGl;
    controls.dampingFactor = 0.06;
    controls.minDistance = 5.5;
    controls.maxDistance = 23;
    controls.maxPolarAngle = Math.PI / 2.15;
    controls.minPolarAngle = 0.22;
    controls.update();

    const onControlStart = () => {
      simRef.current.cameraGoalActive = false;
    };
    controls.addEventListener('start', onControlStart);

    // 3-Point Warm/Cool Lighting Rig
    const hemiLight = new THREE.HemisphereLight(0x93c5fd, 0x0f172a, 0.85);
    scene.add(hemiLight);

    const keyLight = new THREE.DirectionalLight(0xfff3d6, 1.45);
    keyLight.position.set(8.5, 14, 9.5);
    if (!isSoftwareGl) {
      keyLight.castShadow = true;
      keyLight.shadow.mapSize.set(1024, 1024);
      keyLight.shadow.camera.left = -9;
      keyLight.shadow.camera.right = 9;
      keyLight.shadow.camera.top = 9;
      keyLight.shadow.camera.bottom = -9;
      keyLight.shadow.bias = -0.0005;
      keyLight.shadow.normalBias = 0.02;
    }
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.55);
    rimLight.position.set(-9, 8, -8);
    scene.add(rimLight);

    // Subtle ground plane beyond the house so it sits in a clean architectural blueprint plane
    const outerGrid = new THREE.GridHelper(32, 32, 0x1e293b, 0x111827);
    outerGrid.position.y = -0.25;
    scene.add(outerGrid);

    // House architecture, furniture & CCTV corner cameras
    const maxAniso = renderer.capabilities.getMaxAnisotropy();
    const { group: houseGroup, roomOverlays } = buildHouseArchitecture(maxAniso, !isSoftwareGl);
    scene.add(houseGroup);

    const furnitureGroup = buildHouseFurniture(!isSoftwareGl);
    scene.add(furnitureGroup);

    const cctvGroup = buildCctvCameras(CCTV_MARKERS);
    scene.add(cctvGroup);

    // Animated 3D Avatars: Savitri Amma (72) & Aarav (7)
    const amma = buildArticulatedAvatar('Savitri Amma (72)', 0xf59e0b, 1.0);
    amma.root.position.set(-1.6, 0, 2.3);
    scene.add(amma.root);

    const aarav = buildArticulatedAvatar('Aarav (7)', 0x06b6d4, 0.72);
    aarav.root.position.set(AARAV_STUDY_POS.x, 0, AARAV_STUDY_POS.z);
    aarav.root.rotation.y = Math.PI / 2;
    scene.add(aarav.root);

    // Posture check ergonomic halo ring around Aarav
    const postureRingMat = new THREE.MeshBasicMaterial({
      color: 0xf59e0b,
      transparent: true,
      opacity: 0,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const postureRing = new THREE.Mesh(new THREE.RingGeometry(0.65, 0.82, 32), postureRingMat);
    postureRing.rotation.x = -Math.PI / 2;
    postureRing.position.set(AARAV_STUDY_POS.x, 0.07, AARAV_STUDY_POS.z);
    scene.add(postureRing);

    // Dynamic Rescue Path container
    let activeRescuePath: ReturnType<typeof buildRescuePathVisuals> | null = null;
    simRef.current.rebuildRescuePath = (roomId) => {
      if (activeRescuePath) {
        scene.remove(activeRescuePath.group);
        activeRescuePath.dispose();
        activeRescuePath = null;
      }
      if (roomId) {
        const telemetry = getRescueTelemetry(roomId);
        activeRescuePath = buildRescuePathVisuals(telemetry.waypoints);
        scene.add(activeRescuePath.group);
      }
    };

    if (!isSoftwareGl) {
      renderer.compile(scene, camera);
    }

    // ResizeObserver for responsive viewport
    const resizeObserver = new ResizeObserver(() => {
      if (!container) return;
      const w = Math.max(container.clientWidth, 280);
      const h = Math.max(container.clientHeight, 260);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    const onContextLost = (ev: Event) => {
      ev.preventDefault();
      setWebglError('WebGL context was interrupted. Reload or switch tabs to restore.');
    };
    renderer.domElement.addEventListener('webglcontextlost', onContextLost);

    // Animation loop with software-WebGL afterDraw pacing
    let frameId = 0;
    let disposed = false;
    let lastTime = performance.now() / 1000;
    let patrolTime = 0;

    function afterDraw(cb: () => void) {
      const gl = renderer.getContext() as WebGL2RenderingContext;
      const sync = gl.fenceSync?.(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
      gl.flush();
      const poll = () => {
        if (disposed) return;
        const state = sync && gl.getSyncParameter(sync, gl.SYNC_STATUS);
        if (state === gl.UNSIGNALED) {
          frameId = window.setTimeout(poll, 5);
        } else {
          if (sync) gl.deleteSync(sync);
          frameId = window.setTimeout(cb, 150);
        }
      };
      frameId = window.setTimeout(poll, 5);
    }

    function tick() {
      if (disposed) return;
      const now = performance.now() / 1000;
      const dt = Math.min(0.1, Math.max(0.001, now - lastTime));
      lastTime = now;

      const state = simRef.current;

      // Smooth exponential camera preset damping (stops once arrived or user interacts)
      if (state.cameraGoalActive) {
        _targetCamPos.set(...state.cameraGoalPos);
        _targetLookAt.set(...state.cameraGoalTarget);
        const alpha = 1 - Math.exp(-4.5 * dt);
        camera.position.lerp(_targetCamPos, alpha);
        controls.target.lerp(_targetLookAt, alpha);
        if (
          camera.position.distanceTo(_targetCamPos) < 0.08 &&
          controls.target.distanceTo(_targetLookAt) < 0.08
        ) {
          state.cameraGoalActive = false;
        }
      }

      controls.update();

      // Update Amma Avatar
      if (state.scenario === 'amma_fall') {
        const telemetry = getRescueTelemetry(state.fallRoom);
        const elapsedFall = Math.max(0, now - state.fallStartTime);
        const moveAlpha = 1 - Math.exp(-5.5 * dt);

        amma.root.position.x = THREE.MathUtils.lerp(amma.root.position.x, telemetry.fallSpot.x, moveAlpha);
        amma.root.position.z = THREE.MathUtils.lerp(amma.root.position.z, telemetry.fallSpot.z, moveAlpha);
        amma.root.rotation.y = telemetry.fallHeadingRad;

        // Stumble (0..0.7s) -> Collapse horizontally (0.7..1.7s)
        const fallT = THREE.MathUtils.clamp((elapsedFall - 0.35) / 1.15, 0, 1);
        const eased = fallT * fallT * (3 - 2 * fallT);
        const stumbleWobble = elapsedFall < 0.8 ? Math.sin(elapsedFall * 22) * 0.22 * (1 - eased) : 0;

        amma.bodyPivot.position.y = THREE.MathUtils.lerp(0.82, 0.17, eased);
        amma.bodyPivot.rotation.x = THREE.MathUtils.lerp(0, Math.PI / 2, eased);
        amma.bodyPivot.rotation.z = stumbleWobble;
        amma.leftArm.rotation.x = THREE.MathUtils.lerp(0, -1.1, eased);
        amma.leftArm.rotation.z = THREE.MathUtils.lerp(0.1, 0.65, eased);
        amma.rightArm.rotation.x = THREE.MathUtils.lerp(0, -0.75, eased);
        amma.rightArm.rotation.z = THREE.MathUtils.lerp(-0.1, -0.5, eased);
        amma.leftLeg.rotation.x = THREE.MathUtils.lerp(0, 0.25, eased);
        amma.rightLeg.rotation.x = THREE.MathUtils.lerp(0, -0.18, eased);

        amma.primaryMat.color.setHex(0xef4444);
        amma.primaryMat.emissive.setHex(0xef4444);
        amma.beaconMat.color.setHex(0xef4444);
        const ringPulse = 1 + Math.sin(now * 6) * 0.16;
        amma.beaconRing.scale.set(ringPulse, ringPulse, 1);

        // Pulse the target room floor crimson
        const pulseAmt = 0.32 + Math.sin(now * 5.2) * 0.22;
        for (const [roomId, overlay] of Object.entries(roomOverlays)) {
          if (roomId === state.fallRoom) {
            overlay.material.color.copy(overlay.baseColor).lerp(_crimsonColor, 0.55 + pulseAmt * 0.35);
            overlay.material.emissive.setHex(0xef4444);
            overlay.material.emissiveIntensity = pulseAmt;
            overlay.material.opacity = 0.85;
          } else {
            overlay.material.color.copy(overlay.baseColor);
            overlay.material.emissive.setHex(0x000000);
            overlay.material.emissiveIntensity = 0;
          }
        }

        // Animate glowing rescue path dashes moving from Main Door -> Amma
        if (activeRescuePath) {
          for (const dash of activeRescuePath.pulses) {
            const u = dash.userData.u as number;
            const wave = Math.sin(u * 12 - now * 7.5);
            const s = 0.85 + Math.max(0, wave) * 0.55;
            dash.scale.set(s, 1, s);
            (dash.material as THREE.MeshBasicMaterial).opacity = 0.45 + Math.max(0, wave) * 0.55;
          }
        }
      } else {
        // Safe normal patrol between Living Room and Kitchen
        patrolTime += dt * 0.055;
        const p = sampleClosedPatrol(AMMA_PATROL_WAYPOINTS, patrolTime);
        amma.root.position.x = THREE.MathUtils.lerp(amma.root.position.x, p.x, 1 - Math.exp(-5 * dt));
        amma.root.position.z = THREE.MathUtils.lerp(amma.root.position.z, p.z, 1 - Math.exp(-5 * dt));
        amma.root.rotation.y = p.headingRad;

        const stride = Math.sin(now * 5.2);
        amma.bodyPivot.position.y = 0.82 + Math.abs(Math.cos(now * 5.2)) * 0.03;
        amma.bodyPivot.rotation.x = 0;
        amma.bodyPivot.rotation.z = 0;
        amma.leftLeg.rotation.x = stride * 0.45;
        amma.rightLeg.rotation.x = -stride * 0.45;
        amma.leftArm.rotation.x = -stride * 0.35;
        amma.leftArm.rotation.z = 0.08;
        amma.rightArm.rotation.x = stride * 0.35;
        amma.rightArm.rotation.z = -0.08;

        amma.primaryMat.color.setHex(0xf59e0b);
        amma.primaryMat.emissive.setHex(0x10b981);
        amma.beaconMat.color.setHex(0x10b981);
        amma.beaconRing.scale.set(1, 1, 1);

        for (const overlay of Object.values(roomOverlays)) {
          overlay.material.color.copy(overlay.baseColor);
          overlay.material.emissive.setHex(0x000000);
          overlay.material.emissiveIntensity = 0;
        }
      }

      // Update Aarav Avatar (Seated/Studying in Study Corner + Posture Check cue)
      if (state.scenario === 'aarav_posture') {
        const slouchWave = Math.sin(now * 1.8) * 0.5 + 0.5; // alternates slight slouch & upright cue
        aarav.bodyPivot.position.y = 0.58;
        aarav.torsoGroup.rotation.x = 0.26 + slouchWave * 0.24;
        aarav.leftArm.rotation.x = -0.95;
        aarav.rightArm.rotation.x = -0.95;
        aarav.leftLeg.rotation.x = -1.25;
        aarav.rightLeg.rotation.x = -1.25;
        postureRingMat.opacity = 0.78;
        postureRingMat.color.setHex(slouchWave > 0.55 ? 0xf59e0b : 0x06b6d4);
        const rScale = 1 + Math.sin(now * 4) * 0.09;
        postureRing.scale.set(rScale, rScale, 1);
      } else {
        aarav.bodyPivot.position.y = 0.58;
        aarav.torsoGroup.rotation.x = 0.06 + Math.sin(now * 2.1) * 0.04;
        aarav.leftArm.rotation.x = -0.82 + Math.sin(now * 3.1) * 0.08;
        aarav.rightArm.rotation.x = -0.82 - Math.sin(now * 2.6) * 0.08;
        aarav.leftLeg.rotation.x = -1.25;
        aarav.rightLeg.rotation.x = -1.25;
        postureRingMat.opacity = 0;
      }

      renderer.render(scene, camera);
      if (isSoftwareGl) {
        afterDraw(tick);
      } else {
        frameId = requestAnimationFrame(tick);
      }
    }

    tick();

    return () => {
      disposed = true;
      cancelAnimationFrame(frameId);
      clearTimeout(frameId);
      resizeObserver.disconnect();
      controls.removeEventListener('start', onControlStart);
      controls.dispose();
      renderer.domElement.removeEventListener('webglcontextlost', onContextLost);
      if (activeRescuePath) activeRescuePath.dispose();
      envRT.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  const rescueTelemetry = getRescueTelemetry(fallRoom);

  const handleResetView = () => {
    const preset = getCameraPresetForScenario(scenario, fallRoom);
    simRef.current.cameraGoalPos = preset.position;
    simRef.current.cameraGoalTarget = preset.target;
    simRef.current.cameraGoalActive = true;
  };

  const handleCancelFallAlert = () => {
    setScenario('patrol');
  };

  return (
    <section
      aria-label="3D Kanuru House Rescue Twin"
      data-testid="house-rescue-twin"
      data-scenario={scenario}
      data-fall-room={fallRoom}
      className="grid grid-cols-1 lg:grid-cols-[1fr_340px] gap-4 items-stretch"
    >
      {/* Left: Full 3D Viewport Container */}
      <div className="relative flex flex-col bg-[#111827] border border-slate-800 rounded-xl overflow-hidden min-h-[520px] lg:min-h-[640px]">
        {/* Top HUD Strip (solid translucent, zero backdrop-blur over WebGL) */}
        <div className="relative z-10 flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-[#0b1120]/95 border-b border-slate-800/90">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-900 border border-cyan-500/30 text-cyan-300 text-xs font-mono tracking-tight">
            <VideoOff className="w-3.5 h-3.5 shrink-0 text-emerald-400" aria-hidden="true" />
            <span>EDGE RTSP SIM • SKELETON COORDINATES ONLY • 0 BYTES RAW VIDEO UPLOADED</span>
          </div>

          <button
            type="button"
            onClick={handleResetView}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-300 bg-slate-900 hover:bg-slate-800 border border-slate-700 rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
            Reset Camera
          </button>
        </div>

        {/* Dedicated Empty WebGL Mount Div */}
        <div className="relative flex-1 min-h-[430px]">
          <div
            ref={canvasMountRef}
            data-testid="threejs-canvas-mount"
            className="absolute inset-0 w-full h-full cursor-grab active:cursor-grabbing"
          />

          {webglError && (
            <div className="absolute inset-0 flex items-center justify-center p-6 bg-[#0b1120] text-center">
              <div className="max-w-sm space-y-2">
                <AlertTriangle className="w-8 h-8 text-amber-400 mx-auto" />
                <p className="text-sm font-medium text-slate-200">{webglError}</p>
              </div>
            </div>
          )}

          {/* 10-Second Interactive Countdown Banner when Amma Fall is Simulated */}
          {scenario === 'amma_fall' && (
            <div
              role="alert"
              className="absolute top-3 left-3 right-3 z-10 flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-4 py-3 rounded-xl bg-[#1f0d12]/95 border border-red-500/70 shadow-lg"
            >
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-semibold text-red-100">
                      {alertDispatched
                        ? 'Rescue Dispatch Active — Ramesh Uncle & Rahul Notified'
                        : `"Amma, are you okay?" — Voice Check-In (${countdownSec}s)`}
                    </span>
                  </div>
                  <p className="text-xs font-mono text-red-200/90 tabular-nums">
                    {rescueTelemetry.summaryLine}
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={handleCancelFallAlert}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                I&apos;m Fine (Cancel Alert)
              </button>
            </div>
          )}

          {/* Ergonomic Cue Banner when Aarav Posture Check is Active */}
          {scenario === 'aarav_posture' && (
            <div className="absolute top-3 left-3 right-3 z-10 flex items-center justify-between gap-3 px-4 py-3 rounded-xl bg-[#0b1b29]/95 border border-cyan-500/50">
              <div className="flex items-center gap-3">
                <UserCheck className="w-5 h-5 text-cyan-400 shrink-0" aria-hidden="true" />
                <div>
                  <p className="text-sm font-semibold text-cyan-100">
                    Aarav Study Corner — Real-Time Ergonomic Watch
                  </p>
                  <p className="text-xs text-slate-300">
                    CAM-03 Study tracking 19°–26° neck flexion • Cue: &ldquo;Keep shoulders level &amp; sit tall, Aarav!&rdquo;
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setScenario('patrol')}
                className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                Return to Overview
              </button>
            </div>
          )}

          {/* Subtle Bottom Orbit Hint */}
          <div className="pointer-events-none absolute bottom-3 left-3 z-10 px-3 py-1.5 rounded-lg bg-[#0b1120]/90 border border-slate-800 text-[11px] text-slate-400 flex items-center gap-2">
            <Compass className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
            <span>Drag to orbit 360° · Scroll to zoom · Right-drag to pan</span>
          </div>
        </div>
      </div>

      {/* Right: Clean Scenario Control & Rescue Telemetry Side Panel */}
      <aside className="flex flex-col gap-4 bg-[#111827] border border-slate-800 rounded-xl p-5">
        <div className="space-y-1">
          <h2 className="text-base font-semibold text-slate-100">
            Kanuru House Rescue Twin
          </h2>
          <p className="text-xs text-slate-400 leading-relaxed">
            Interactive 3D architectural floor plan synced with local RTSP skeletal coordinates.
          </p>
        </div>

        {/* Status Summary Line (unboxed clean metadata) */}
        <div className="flex items-center justify-between py-2.5 border-y border-slate-800 text-xs">
          <span className="text-slate-400">House Status</span>
          <span
            className={`font-semibold inline-flex items-center gap-1.5 ${
              scenario === 'amma_fall'
                ? 'text-red-400'
                : scenario === 'aarav_posture'
                  ? 'text-amber-400'
                  : 'text-emerald-400'
            }`}
          >
            {scenario === 'amma_fall' ? (
              <>
                <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />
                Fall Rescue Active
              </>
            ) : scenario === 'aarav_posture' ? (
              <>
                <UserCheck className="w-3.5 h-3.5" aria-hidden="true" />
                Posture Focus
              </>
            ) : (
              <>
                <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
                Nominal Patrol
              </>
            )}
          </span>
        </div>

        {/* Interactive Scenario Controls */}
        <div className="space-y-3">
          <p className="text-xs font-medium text-slate-300">Simulation Scenarios</p>

          <button
            type="button"
            onClick={() => setScenario('patrol')}
            className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg border text-left text-sm font-medium transition-colors cursor-pointer ${
              scenario === 'patrol'
                ? 'bg-emerald-500/15 border-emerald-500/60 text-emerald-200'
                : 'bg-[#0b1120] border-slate-800 text-slate-300 hover:border-slate-700 hover:text-white'
            }`}
          >
            <span className="inline-flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" aria-hidden="true" />
              Normal Home Patrol
            </span>
            <span className="text-[11px] font-mono text-slate-400">SAFE</span>
          </button>

          {/* Amma Fall Trigger + Room Selector */}
          <div className="space-y-2 pt-1">
            <button
              type="button"
              onClick={() => setScenario('amma_fall')}
              className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg border text-left text-sm font-medium transition-colors cursor-pointer ${
                scenario === 'amma_fall'
                  ? 'bg-red-500/15 border-red-500/70 text-red-200'
                  : 'bg-[#0b1120] border-slate-800 text-slate-300 hover:border-red-500/40 hover:text-white'
              }`}
            >
              <span className="inline-flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-red-400 shrink-0" aria-hidden="true" />
                Simulate Amma Fall
              </span>
              <span className="text-[11px] font-mono text-red-400">ALERT</span>
            </button>

            <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Select Fall Room">
              {(
                [
                  { id: 'living', label: 'Living Room' },
                  { id: 'bathroom', label: 'Bathroom' },
                  { id: 'kitchen', label: 'Kitchen' },
                ] as const
              ).map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => {
                    setFallRoom(r.id);
                    setScenario('amma_fall');
                  }}
                  className={`px-2 py-1.5 rounded-md text-xs font-medium border transition-colors whitespace-nowrap truncate cursor-pointer ${
                    fallRoom === r.id && scenario === 'amma_fall'
                      ? 'bg-red-500/20 border-red-500/60 text-red-100'
                      : 'bg-[#0b1120] border-slate-800 text-slate-400 hover:text-slate-200 hover:border-slate-700'
                  }`}
                >
                  {r.label}
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            onClick={() => setScenario('aarav_posture')}
            className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-lg border text-left text-sm font-medium transition-colors cursor-pointer ${
              scenario === 'aarav_posture'
                ? 'bg-cyan-500/15 border-cyan-500/60 text-cyan-100'
                : 'bg-[#0b1120] border-slate-800 text-slate-300 hover:border-cyan-500/40 hover:text-white'
            }`}
          >
            <span className="inline-flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-cyan-400 shrink-0" aria-hidden="true" />
              Simulate Aarav Posture Check
            </span>
            <span className="text-[11px] font-mono text-cyan-400">STUDY</span>
          </button>
        </div>

        {/* Live Telemetry Readout */}
        <div className="pt-3 border-t border-slate-800 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-300">Active Beacons &amp; Cameras</span>
            <span className="text-[11px] font-mono text-slate-400">3 RTSP Nodes</span>
          </div>

          <dl className="space-y-2 text-xs">
            <div className="flex items-center justify-between py-1">
              <dt className="text-slate-400">Savitri Amma (72)</dt>
              <dd className="font-mono text-amber-300">
                {scenario === 'amma_fall' ? `${rescueTelemetry.roomLabel} · Floor` : 'Living ↔ Kitchen'}
              </dd>
            </div>
            <div className="flex items-center justify-between py-1 border-t border-slate-800/70">
              <dt className="text-slate-400">Aarav (7)</dt>
              <dd className="font-mono text-cyan-300">
                {scenario === 'aarav_posture' ? 'Study Desk · Posture Cue' : 'Study / Play Corner'}
              </dd>
            </div>
            <div className="flex items-center justify-between py-1 border-t border-slate-800/70">
              <dt className="text-slate-400 inline-flex items-center gap-1.5">
                <Navigation className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" />
                Rescue Entry Path
              </dt>
              <dd className="font-mono tabular-nums text-emerald-300">
                {scenario === 'amma_fall'
                  ? `${rescueTelemetry.distanceMeters.toFixed(1)}m · Active`
                  : 'Standby (South Door)'}
              </dd>
            </div>
          </dl>
        </div>

        {/* Corner Camera Index */}
        <div className="mt-auto pt-3 border-t border-slate-800 space-y-1.5">
          <p className="text-xs font-medium text-slate-400">Mounted Edge Cameras</p>
          <div className="grid grid-cols-1 gap-1.5 text-xs font-mono">
            {CCTV_MARKERS.map((cam) => (
              <div
                key={cam.id}
                className="flex items-center justify-between text-slate-300 py-1 px-2.5 rounded-md bg-[#0b1120] border border-slate-800/80"
              >
                <span className="inline-flex items-center gap-2">
                  <Camera className="w-3.5 h-3.5 text-cyan-400" aria-hidden="true" />
                  {cam.label}
                </span>
                <span className="text-emerald-400">FOV Active</span>
              </div>
            ))}
          </div>
        </div>
      </aside>
    </section>
  );
}
