import * as THREE from 'three';
import {
  CameraMarker,
  HOUSE_ROOMS,
  MAIN_ENTRY_DOOR,
  Vec2,
} from './houseTwinModel';

export interface ArticulatedAvatar {
  root: THREE.Group;
  bodyPivot: THREE.Group;
  torsoGroup: THREE.Group;
  headGroup: THREE.Group;
  leftArm: THREE.Group;
  rightArm: THREE.Group;
  leftLeg: THREE.Group;
  rightLeg: THREE.Group;
  beaconRing: THREE.Mesh;
  primaryMat: THREE.MeshStandardMaterial;
  beaconMat: THREE.MeshBasicMaterial;
}

export interface RoomFloorOverlay {
  id: string;
  mesh: THREE.Mesh;
  material: THREE.MeshStandardMaterial;
  baseColor: THREE.Color;
}

/**
 * Generates a subtle architectural floor grid CanvasTexture with SRGBColorSpace.
 */
export function createFloorTileTexture(maxAnisotropy: number): THREE.CanvasTexture {
  const size = 512;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;

  ctx.fillStyle = '#0f1829';
  ctx.fillRect(0, 0, size, size);

  // Subtle architectural tile lines
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.14)';
  ctx.lineWidth = 2;
  const step = 64;
  for (let i = 0; i <= size; i += step) {
    ctx.beginPath();
    ctx.moveTo(i, 0);
    ctx.lineTo(i, size);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(0, i);
    ctx.lineTo(size, i);
    ctx.stroke();
  }

  // Fine sub-grid dots
  ctx.fillStyle = 'rgba(148, 163, 184, 0.16)';
  for (let x = step; x < size; x += step) {
    for (let y = step; y < size; y += step) {
      ctx.fillRect(x - 2, y - 2, 4, 4);
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 3);
  tex.anisotropy = Math.min(8, maxAnisotropy);
  return tex;
}

/**
 * Creates a crisp high-DPI floating label Sprite using a 2D canvas texture.
 */
export function createLabelSprite(
  text: string,
  accentHex: string,
  bgHex = 'rgba(11, 17, 32, 0.88)',
  scaleX = 2.35,
  scaleY = 0.52
): THREE.Sprite {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 112;
  const ctx = canvas.getContext('2d')!;

  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // Rounded dark pill backing
  const r = 24;
  const pad = 10;
  const w = canvas.width - pad * 2;
  const h = canvas.height - pad * 2;
  ctx.beginPath();
  ctx.roundRect(pad, pad, w, h, r);
  ctx.fillStyle = bgHex;
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = accentHex;
  ctx.stroke();

  ctx.font = '700 34px "Plus Jakarta Sans", system-ui, sans-serif';
  ctx.fillStyle = '#f8fafc';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, canvas.width / 2, canvas.height / 2 + 1);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthTest: false,
    depthWrite: false,
  });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(scaleX, scaleY, 1);
  sprite.renderOrder = 25;
  return sprite;
}

/**
 * Builds a soft radial contact shadow disc grounded cleanly above the floor.
 */
function createContactShadow(radius: number): THREE.Mesh {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext('2d')!;
  const grad = ctx.createRadialGradient(64, 64, 4, 64, 64, 60);
  grad.addColorStop(0, 'rgba(0, 0, 0, 0.58)');
  grad.addColorStop(0.6, 'rgba(0, 0, 0, 0.22)');
  grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 128, 128);

  const tex = new THREE.CanvasTexture(canvas);
  const mat = new THREE.MeshBasicMaterial({
    map: tex,
    transparent: true,
    depthWrite: false,
    opacity: 0.75,
  });
  const mesh = new THREE.Mesh(new THREE.CircleGeometry(radius, 24), mat);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = 0.032;
  return mesh;
}

/**
 * Builds the cutaway Indian family home architecture (slab, room zones, low translucent walls, doorway jambs).
 */
export function buildHouseArchitecture(
  maxAnisotropy: number,
  allowShadows: boolean
): {
  group: THREE.Group;
  roomOverlays: Record<string, RoomFloorOverlay>;
} {
  const group = new THREE.Group();
  const roomOverlays: Record<string, RoomFloorOverlay> = {};

  // Outer foundation plinth
  const plinthMat = new THREE.MeshStandardMaterial({
    color: 0x0b1220,
    roughness: 0.85,
    metalness: 0.15,
  });
  const plinth = new THREE.Mesh(new THREE.BoxGeometry(12.8, 0.24, 9.8), plinthMat);
  plinth.position.set(0, -0.14, 0);
  plinth.receiveShadow = allowShadows;
  group.add(plinth);

  // Main tiled floor slab
  const floorTex = createFloorTileTexture(maxAnisotropy);
  const floorMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    map: floorTex,
    roughness: 0.72,
    metalness: 0.08,
  });
  const floor = new THREE.Mesh(new THREE.BoxGeometry(12.0, 0.06, 9.0), floorMat);
  floor.position.set(0, -0.03, 0);
  floor.receiveShadow = allowShadows;
  group.add(floor);

  // Room floor tint overlays (raised y=0.02 to avoid Z-fighting)
  for (const room of HOUSE_ROOMS) {
    const baseColor = new THREE.Color(room.floorTint);
    const mat = new THREE.MeshStandardMaterial({
      color: baseColor.clone(),
      roughness: room.id === 'bathroom' ? 0.28 : 0.78,
      metalness: room.id === 'bathroom' ? 0.22 : 0.06,
      transparent: true,
      opacity: room.id === 'bathroom' ? 0.85 : 0.55,
      polygonOffset: true,
      polygonOffsetFactor: -1,
      polygonOffsetUnits: -1,
    });
    const plane = new THREE.Mesh(
      new THREE.PlaneGeometry(room.bounds.w - 0.14, room.bounds.d - 0.14),
      mat
    );
    plane.rotation.x = -Math.PI / 2;
    plane.position.set(room.bounds.x, 0.022, room.bounds.z);
    plane.receiveShadow = allowShadows;
    group.add(plane);

    roomOverlays[room.id] = { id: room.id, mesh: plane, material: mat, baseColor };

    // Floating crisp room label
    const labelAccent =
      room.id === 'bathroom'
        ? '#06b6d4'
        : room.id === 'study'
          ? '#06b6d4'
          : room.id === 'bedroom'
            ? '#f59e0b'
            : '#475569';
    const sprite = createLabelSprite(room.shortLabel, labelAccent, 'rgba(11, 17, 32, 0.84)', 1.88, 0.39);
    sprite.position.set(room.labelOffset.x, 2.3, room.labelOffset.z);
    group.add(sprite);
  }

  // Bathroom wet-floor hazard trim pattern
  const wetRimMat = new THREE.MeshBasicMaterial({
    color: 0x06b6d4,
    transparent: true,
    opacity: 0.45,
  });
  const wetEdges = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(2.7, 0.01, 2.95)),
    wetRimMat
  );
  wetEdges.position.set(0, 0.036, -2.85);
  group.add(wetEdges);

  // Semi-transparent architectural cutaway walls + crisp top cap rails
  const wallHeight = 1.85;
  const wallThick = 0.14;
  const wallMat = new THREE.MeshStandardMaterial({
    color: 0x334155,
    roughness: 0.42,
    metalness: 0.25,
    transparent: true,
    opacity: 0.42,
    depthWrite: false,
  });
  const wallTrimMat = new THREE.MeshStandardMaterial({
    color: 0x64748b,
    roughness: 0.35,
    metalness: 0.55,
  });

  const addWall = (x1: number, z1: number, x2: number, z2: number, height = wallHeight) => {
    const dx = x2 - x1;
    const dz = z2 - z1;
    const length = Math.hypot(dx, dz);
    if (length < 0.05) return;
    const cx = (x1 + x2) / 2;
    const cz = (z1 + z2) / 2;
    const angle = Math.atan2(dx, dz);

    const wallGroup = new THREE.Group();
    wallGroup.position.set(cx, 0, cz);
    wallGroup.rotation.y = angle;

    const panel = new THREE.Mesh(
      new THREE.BoxGeometry(wallThick, height, length),
      wallMat
    );
    panel.position.y = height / 2;
    panel.castShadow = allowShadows;
    wallGroup.add(panel);

    const cap = new THREE.Mesh(
      new THREE.BoxGeometry(wallThick + 0.03, 0.05, length + 0.02),
      wallTrimMat
    );
    cap.position.y = height + 0.025;
    wallGroup.add(cap);

    const baseboard = new THREE.Mesh(
      new THREE.BoxGeometry(wallThick + 0.02, 0.08, length),
      wallTrimMat
    );
    baseboard.position.y = 0.04;
    wallGroup.add(baseboard);

    group.add(wallGroup);
  };

  // Perimeter walls (with Main Entry doorway opening at South wall X: -0.55 .. +0.75, Z=4.5)
  addWall(-6.0, -4.5, 6.0, -4.5); // North
  addWall(-6.0, -4.5, -6.0, 4.5); // West
  addWall(6.0, -4.5, 6.0, 4.5); // East
  // South wall split around Balcony rail (-6..-3.0) and Main Entry Door (-0.55..0.75)
  addWall(-3.0, 4.5, -0.55, 4.5); // South-center-left
  addWall(0.75, 4.5, 6.0, 4.5); // South-right

  // Balcony low glass parapet on South-West Living Room edge (-6.0..-3.0, Z=4.5)
  const balconyRailMat = new THREE.MeshStandardMaterial({
    color: 0x38bdf8,
    roughness: 0.18,
    metalness: 0.4,
    transparent: true,
    opacity: 0.34,
  });
  const balconyGlass = new THREE.Mesh(
    new THREE.BoxGeometry(3.0, 0.92, 0.08),
    balconyRailMat
  );
  balconyGlass.position.set(-4.5, 0.46, 4.5);
  group.add(balconyGlass);
  const balconyHandrail = new THREE.Mesh(
    new THREE.BoxGeometry(3.08, 0.06, 0.12),
    new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.3, metalness: 0.7 })
  );
  balconyHandrail.position.set(-4.5, 0.94, 4.5);
  group.add(balconyHandrail);

  // Internal partition walls with proper doorway gaps
  // Between Amma's Bedroom and Living Room (Z=0, X=-6..-1.5) with doorway near X=-2.4..-1.5
  addWall(-6.0, 0.0, -2.55, 0.0);
  // Between Amma's Bedroom and Bathroom/Hall (X=-1.5, Z=-4.5..0) with bedroom entry gap at Z=-1.1..0
  addWall(-1.5, -4.5, -1.5, -1.2);
  // Bathroom South wall (Z=-1.2, X=-1.5..1.5) with doorway centered at X=-0.45..0.45
  addWall(-1.5, -1.2, -0.5, -1.2);
  addWall(0.5, -1.2, 1.5, -1.2);
  // Between Bathroom/Hall and Kitchen (X=1.5, Z=-4.5..0) with open kitchen archway Z=-1.5..0
  addWall(1.5, -4.5, 1.5, -1.55);
  // Between Kitchen and Aarav's Study (Z=0, X=1.5..6.0) with passage near X=1.5..2.6
  addWall(2.65, 0.0, 6.0, 0.0);
  // Between Living Room and Aarav's Study (X=1.5, Z=0..4.5) with wide open passage Z=0..2.1
  addWall(1.5, 2.15, 1.5, 4.5);

  // Main Entrance Door Portal — Clearly Marked Green "RESCUE ENTRY"
  const entryGroup = new THREE.Group();
  entryGroup.position.set(MAIN_ENTRY_DOOR.x, 0, MAIN_ENTRY_DOOR.z);

  const entryMat = new THREE.MeshStandardMaterial({
    color: 0x10b981,
    emissive: 0x10b981,
    emissiveIntensity: 0.7,
    roughness: 0.3,
    metalness: 0.35,
  });
  const jambL = new THREE.Mesh(new THREE.BoxGeometry(0.14, 2.05, 0.24), entryMat);
  jambL.position.set(-0.68, 1.025, 0);
  entryGroup.add(jambL);

  const jambR = new THREE.Mesh(new THREE.BoxGeometry(0.14, 2.05, 0.24), entryMat);
  jambR.position.set(0.68, 1.025, 0);
  entryGroup.add(jambR);

  const headerBeam = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.14, 0.26), entryMat);
  headerBeam.position.set(0, 2.05, 0);
  entryGroup.add(headerBeam);

  // Glowing green threshold mat
  const thresholdMat = new THREE.MeshStandardMaterial({
    color: 0x10b981,
    emissive: 0x059669,
    emissiveIntensity: 0.55,
    roughness: 0.4,
    metalness: 0.2,
    transparent: true,
    opacity: 0.78,
  });
  const threshold = new THREE.Mesh(new THREE.BoxGeometry(1.36, 0.03, 0.72), thresholdMat);
  threshold.position.set(0, 0.03, 0.12);
  entryGroup.add(threshold);

  // Crisp RESCUE ENTRY floating sprite
  const entrySprite = createLabelSprite(
    'RESCUE ENTRY',
    '#10b981',
    'rgba(6, 78, 59, 0.92)',
    2.25,
    0.48
  );
  entrySprite.position.set(0, 2.55, 0.18);
  entryGroup.add(entrySprite);

  group.add(entryGroup);

  return { group, roomOverlays };
}

/**
 * Builds stylized composite 3-12 part procedural furniture blocks grounded at bottom-center.
 */
export function buildHouseFurniture(allowShadows: boolean): THREE.Group {
  const furniture = new THREE.Group();

  const teakMat = new THREE.MeshStandardMaterial({ color: 0x5c3d2e, roughness: 0.65, metalness: 0.05 });
  const fabricMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.88, metalness: 0.02 });
  const cushionAccent = new THREE.MeshStandardMaterial({ color: 0xd97706, roughness: 0.82, metalness: 0.04 });
  const graniteMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.28, metalness: 0.2 });
  const steelMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.25, metalness: 0.82 });
  const glassMat = new THREE.MeshStandardMaterial({
    color: 0x7dd3fc,
    roughness: 0.15,
    metalness: 0.2,
    transparent: true,
    opacity: 0.45,
  });
  const ceramicMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.22, metalness: 0.1 });

  // 1. LIVING ROOM — L-Shaped Sofa + Glass Center Table + Balcony Planter
  const sofa = new THREE.Group();
  sofa.position.set(-4.55, 0, 1.55);
  const sofaBase = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.34, 2.55), teakMat);
  sofaBase.position.y = 0.17;
  sofaBase.castShadow = allowShadows;
  sofa.add(sofaBase);
  const sofaSeat = new THREE.Mesh(new THREE.BoxGeometry(0.88, 0.18, 2.38), fabricMat);
  sofaSeat.position.set(0.05, 0.41, 0);
  sofa.add(sofaSeat);
  const sofaBack = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.62, 2.55), fabricMat);
  sofaBack.position.set(-0.37, 0.65, 0);
  sofa.add(sofaBack);
  for (const zOff of [-0.75, 0, 0.75]) {
    const pillow = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.3, 0.46), cushionAccent);
    pillow.position.set(-0.2, 0.62, zOff);
    pillow.rotation.z = -0.18;
    sofa.add(pillow);
  }
  furniture.add(sofa);

  // Center table
  const centerTable = new THREE.Group();
  centerTable.position.set(-2.95, 0, 1.7);
  const tableTop = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.06, 1.55), glassMat);
  tableTop.position.y = 0.42;
  centerTable.add(tableTop);
  const tableFrame = new THREE.Mesh(new THREE.BoxGeometry(1.18, 0.05, 1.58), teakMat);
  tableFrame.position.y = 0.37;
  centerTable.add(tableFrame);
  for (const [lx, lz] of [
    [-0.5, -0.7],
    [0.5, -0.7],
    [-0.5, 0.7],
    [0.5, 0.7],
  ]) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.03, 0.37, 8), teakMat);
    leg.position.set(lx, 0.185, lz);
    centerTable.add(leg);
  }
  const brassTray = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.16, 0.03, 16), steelMat);
  brassTray.position.set(0, 0.47, 0);
  centerTable.add(brassTray);
  furniture.add(centerTable);

  // Balcony Tulsi / Potted Plant
  const planter = new THREE.Group();
  planter.position.set(-5.35, 0, 3.85);
  const pot = new THREE.Mesh(
    new THREE.CylinderGeometry(0.24, 0.16, 0.38, 12),
    new THREE.MeshStandardMaterial({ color: 0xb45309, roughness: 0.78, metalness: 0.05 })
  );
  pot.position.y = 0.19;
  planter.add(pot);
  const foliageMat = new THREE.MeshStandardMaterial({ color: 0x10b981, roughness: 0.72, metalness: 0.05 });
  for (const [fx, fy, fz, r] of [
    [0, 0.52, 0, 0.24],
    [0.12, 0.62, 0.08, 0.16],
    [-0.1, 0.58, -0.08, 0.17],
  ]) {
    const bush = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 1), foliageMat);
    bush.position.set(fx, fy, fz);
    planter.add(bush);
  }
  furniture.add(planter);

  // 2. KITCHEN — L-Counter + Stove + Sink + Two-Door Refrigerator
  const kitchenCounter = new THREE.Group();
  kitchenCounter.position.set(4.15, 0, -4.0);
  const baseCab = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.82, 0.75), fabricMat);
  baseCab.position.y = 0.41;
  baseCab.castShadow = allowShadows;
  kitchenCounter.add(baseCab);
  const graniteTop = new THREE.Mesh(new THREE.BoxGeometry(3.28, 0.06, 0.8), graniteMat);
  graniteTop.position.y = 0.85;
  kitchenCounter.add(graniteTop);
  // Gas stove with 2 burners
  const stoveBody = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.06, 0.5), steelMat);
  stoveBody.position.set(-0.6, 0.91, 0);
  kitchenCounter.add(stoveBody);
  for (const bx of [-0.8, -0.4]) {
    const burner = new THREE.Mesh(
      new THREE.TorusGeometry(0.1, 0.02, 8, 16),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5, metalness: 0.6 })
    );
    burner.rotation.x = Math.PI / 2;
    burner.position.set(bx, 0.95, 0);
    kitchenCounter.add(burner);
  }
  // Steel sink basin
  const sink = new THREE.Mesh(new THREE.BoxGeometry(0.65, 0.05, 0.45), steelMat);
  sink.position.set(0.75, 0.89, 0);
  kitchenCounter.add(sink);
  furniture.add(kitchenCounter);

  // Two-Door Fridge
  const fridge = new THREE.Group();
  fridge.position.set(5.45, 0, -2.35);
  const fridgeBody = new THREE.Mesh(new THREE.BoxGeometry(0.78, 1.72, 0.82), steelMat);
  fridgeBody.position.y = 0.86;
  fridgeBody.castShadow = allowShadows;
  fridge.add(fridgeBody);
  const doorSeam = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.02, 0.84), graniteMat);
  doorSeam.position.y = 1.18;
  fridge.add(doorSeam);
  const handleTop = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.32, 0.04), graniteMat);
  handleTop.position.set(-0.41, 1.4, 0.25);
  fridge.add(handleTop);
  const handleBot = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.45, 0.04), graniteMat);
  handleBot.position.set(-0.41, 0.85, 0.25);
  fridge.add(handleBot);
  furniture.add(fridge);

  // 3. AMMA'S BEDROOM — Teak Bed + Side Table + Night Lamp
  const bed = new THREE.Group();
  bed.position.set(-4.3, 0, -2.8);
  const bedFrame = new THREE.Mesh(new THREE.BoxGeometry(2.1, 0.36, 2.3), teakMat);
  bedFrame.position.y = 0.18;
  bedFrame.castShadow = allowShadows;
  bed.add(bedFrame);
  const headboard = new THREE.Mesh(new THREE.BoxGeometry(2.14, 0.95, 0.14), teakMat);
  headboard.position.set(0, 0.48, -1.12);
  bed.add(headboard);
  const mattress = new THREE.Mesh(
    new THREE.BoxGeometry(1.98, 0.22, 2.15),
    new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.85, metalness: 0.02 })
  );
  mattress.position.set(0, 0.45, 0.02);
  bed.add(mattress);
  const quilt = new THREE.Mesh(
    new THREE.BoxGeometry(2.0, 0.08, 1.35),
    new THREE.MeshStandardMaterial({ color: 0xb45309, roughness: 0.82, metalness: 0.03 })
  );
  quilt.position.set(0, 0.58, 0.4);
  bed.add(quilt);
  for (const px of [-0.48, 0.48]) {
    const pillow = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.14, 0.42), ceramicMat);
    pillow.position.set(px, 0.62, -0.78);
    bed.add(pillow);
  }
  furniture.add(bed);

  const sideTable = new THREE.Group();
  sideTable.position.set(-2.7, 0, -3.65);
  const stBody = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.56, 0.52), teakMat);
  stBody.position.y = 0.28;
  sideTable.add(stBody);
  const lampBase = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.1, 0.16, 12), steelMat);
  lampBase.position.y = 0.64;
  sideTable.add(lampBase);
  const lampShade = new THREE.Mesh(
    new THREE.CylinderGeometry(0.1, 0.18, 0.2, 12),
    new THREE.MeshStandardMaterial({
      color: 0xfde68a,
      emissive: 0xf59e0b,
      emissiveIntensity: 0.45,
      roughness: 0.6,
    })
  );
  lampShade.position.y = 0.82;
  sideTable.add(lampShade);
  furniture.add(sideTable);

  // 4. BATHROOM — Vanity Basin + Anti-Slip Wet Mat + Shower Column
  const vanity = new THREE.Group();
  vanity.position.set(0.85, 0, -3.95);
  const vanCab = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.74, 0.52), graniteMat);
  vanCab.position.y = 0.37;
  vanity.add(vanCab);
  const basin = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.18, 0.14, 16), ceramicMat);
  basin.position.y = 0.78;
  vanity.add(basin);
  const faucet = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.16, 0.1), steelMat);
  faucet.position.set(0, 0.86, -0.18);
  vanity.add(faucet);
  furniture.add(vanity);

  const showerMat = new THREE.Mesh(
    new THREE.BoxGeometry(0.95, 0.025, 0.95),
    new THREE.MeshStandardMaterial({ color: 0x0e7490, roughness: 0.35, metalness: 0.15 })
  );
  showerMat.position.set(-0.78, 0.045, -3.65);
  furniture.add(showerMat);

  // 5. AARAV'S STUDY / PLAY CORNER — Desk + Monitor + Ergonomic Chair + Play Mat
  const desk = new THREE.Group();
  desk.position.set(4.95, 0, 1.85);
  const deskTop = new THREE.Mesh(new THREE.BoxGeometry(0.82, 0.06, 1.65), teakMat);
  deskTop.position.y = 0.72;
  deskTop.castShadow = allowShadows;
  desk.add(deskTop);
  for (const dz of [-0.74, 0.74]) {
    const legPanel = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.7, 0.06), graniteMat);
    legPanel.position.set(0, 0.35, dz);
    desk.add(legPanel);
  }
  const monitorStand = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.18, 0.18), steelMat);
  monitorStand.position.set(0.16, 0.84, 0);
  desk.add(monitorStand);
  const monitorScreen = new THREE.Mesh(
    new THREE.BoxGeometry(0.05, 0.38, 0.62),
    new THREE.MeshStandardMaterial({
      color: 0x0f172a,
      emissive: 0x06b6d4,
      emissiveIntensity: 0.35,
      roughness: 0.2,
    })
  );
  monitorScreen.position.set(0.14, 1.05, 0);
  desk.add(monitorScreen);
  const notebook = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.02, 0.36), ceramicMat);
  notebook.position.set(-0.14, 0.76, 0.2);
  desk.add(notebook);
  furniture.add(desk);

  const chair = new THREE.Group();
  chair.position.set(4.15, 0, 1.85);
  const chairSeat = new THREE.Mesh(
    new THREE.BoxGeometry(0.46, 0.07, 0.46),
    new THREE.MeshStandardMaterial({ color: 0x0891b2, roughness: 0.55, metalness: 0.1 })
  );
  chairSeat.position.y = 0.42;
  chair.add(chairSeat);
  const chairBack = new THREE.Mesh(
    new THREE.BoxGeometry(0.07, 0.44, 0.44),
    new THREE.MeshStandardMaterial({ color: 0x0891b2, roughness: 0.55, metalness: 0.1 })
  );
  chairBack.position.set(-0.22, 0.66, 0);
  chair.add(chairBack);
  const chairPost = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.4, 8), steelMat);
  chairPost.position.y = 0.21;
  chair.add(chairPost);
  const chairBase = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.04, 6), graniteMat);
  chairBase.position.y = 0.04;
  chair.add(chairBase);
  furniture.add(chair);

  // Play mat & colorful blocks
  const playMat = new THREE.Mesh(
    new THREE.BoxGeometry(1.75, 0.02, 1.35),
    new THREE.MeshStandardMaterial({ color: 0x164e63, roughness: 0.85, metalness: 0.02 })
  );
  playMat.position.set(3.2, 0.04, 3.45);
  furniture.add(playMat);

  const blockColors = [0x06b6d4, 0xf59e0b, 0x10b981];
  blockColors.forEach((hex, idx) => {
    const block = new THREE.Mesh(
      new THREE.BoxGeometry(0.18, 0.18, 0.18),
      new THREE.MeshStandardMaterial({ color: hex, roughness: 0.45, metalness: 0.1 })
    );
    block.position.set(2.85 + idx * 0.28, 0.14, 3.4 + (idx % 2) * 0.2);
    block.rotation.y = idx * 0.45;
    furniture.add(block);
  });

  return furniture;
}

/**
 * Builds the 3 glowing corner CCTV cameras with faint translucent FOV cones.
 */
export function buildCctvCameras(markers: CameraMarker[]): THREE.Group {
  const camRoot = new THREE.Group();

  const housingMat = new THREE.MeshStandardMaterial({
    color: 0x1e293b,
    roughness: 0.35,
    metalness: 0.65,
  });

  for (const cam of markers) {
    const mount = new THREE.Group();
    mount.position.set(cam.position.x, cam.position.y, cam.position.z);

    // Wall bracket disc
    const bracket = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.06, 12), housingMat);
    mount.add(bracket);

    // Aimable camera head group (relative direction from mount position into room)
    const head = new THREE.Group();
    head.lookAt(
      cam.lookAt.x - cam.position.x,
      cam.lookAt.y - cam.position.y,
      cam.lookAt.z - cam.position.z
    );

    const body = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.14, 0.3), housingMat);
    body.position.z = 0.12;
    head.add(body);

    const lensRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.055, 0.015, 8, 16),
      new THREE.MeshBasicMaterial({ color: cam.color })
    );
    lensRing.position.z = 0.28;
    head.add(lensRing);

    // Translucent FOV cone extending from apex (0,0,0) opening toward +Z
    const coneRadius = Math.tan(cam.fovAngleRad) * cam.range;
    const coneGeo = new THREE.ConeGeometry(coneRadius, cam.range, 20, 1, true);
    // ConeGeometry apex starts at +range/2 on Y, base at -range/2 on Y.
    // Translate apex to origin (0,0,0), then rotateX(-PI/2) so base (-Y) rotates to +Z.
    coneGeo.translate(0, -cam.range / 2, 0);
    coneGeo.rotateX(-Math.PI / 2);

    const coneMat = new THREE.MeshBasicMaterial({
      color: cam.color,
      transparent: true,
      opacity: 0.11,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const cone = new THREE.Mesh(coneGeo, coneMat);
    cone.position.z = 0.26;
    head.add(cone);

    mount.add(head);

    // Label sprite slightly above the camera mount
    const camHex = `#${cam.color.toString(16).padStart(6, '0')}`;
    const sprite = createLabelSprite(cam.label, camHex, 'rgba(15, 23, 42, 0.9)', 1.85, 0.4);
    sprite.position.set(0, 0.48, 0);
    mount.add(sprite);

    camRoot.add(mount);
  }

  return camRoot;
}

/**
 * Builds an articulated 3D stick-figure / medical-ops beacon avatar (grounded at y=0).
 */
export function buildArticulatedAvatar(
  nameLabel: string,
  primaryHex: number,
  scale = 1.0
): ArticulatedAvatar {
  const root = new THREE.Group();

  // Contact shadow disc grounded on floor
  const shadow = createContactShadow(0.45 * scale);
  root.add(shadow);

  // Floor beacon ring
  const beaconMat = new THREE.MeshBasicMaterial({
    color: primaryHex,
    transparent: true,
    opacity: 0.72,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const beaconRing = new THREE.Mesh(
    new THREE.RingGeometry(0.32 * scale, 0.42 * scale, 28),
    beaconMat
  );
  beaconRing.rotation.x = -Math.PI / 2;
  beaconRing.position.y = 0.055;
  root.add(beaconRing);

  const primaryMat = new THREE.MeshStandardMaterial({
    color: primaryHex,
    emissive: primaryHex,
    emissiveIntensity: 0.42,
    roughness: 0.3,
    metalness: 0.25,
  });
  const jointMat = new THREE.MeshStandardMaterial({
    color: 0xf8fafc,
    emissive: primaryHex,
    emissiveIntensity: 0.25,
    roughness: 0.25,
    metalness: 0.4,
  });

  // Body pivot sits at pelvis height so falling rotates naturally onto the floor
  const bodyPivot = new THREE.Group();
  bodyPivot.position.y = 0.82 * scale;
  root.add(bodyPivot);

  const pelvis = new THREE.Mesh(new THREE.SphereGeometry(0.11 * scale, 12, 12), jointMat);
  bodyPivot.add(pelvis);

  // Torso group
  const torsoGroup = new THREE.Group();
  bodyPivot.add(torsoGroup);

  const spine = new THREE.Mesh(
    new THREE.CylinderGeometry(0.065 * scale, 0.075 * scale, 0.5 * scale, 10),
    primaryMat
  );
  spine.position.y = 0.26 * scale;
  torsoGroup.add(spine);

  const shoulderBar = new THREE.Mesh(
    new THREE.CylinderGeometry(0.045 * scale, 0.045 * scale, 0.4 * scale, 10),
    primaryMat
  );
  shoulderBar.rotation.z = Math.PI / 2;
  shoulderBar.position.y = 0.48 * scale;
  torsoGroup.add(shoulderBar);

  // Head + halo
  const headGroup = new THREE.Group();
  headGroup.position.y = 0.68 * scale;
  torsoGroup.add(headGroup);

  const headMesh = new THREE.Mesh(new THREE.SphereGeometry(0.145 * scale, 14, 14), jointMat);
  headGroup.add(headMesh);

  // Arms
  const makeLimb = (len: number, radius: number) => {
    const g = new THREE.Group();
    const joint = new THREE.Mesh(new THREE.SphereGeometry(radius * 1.25, 8, 8), jointMat);
    g.add(joint);
    const upper = new THREE.Mesh(
      new THREE.CylinderGeometry(radius, radius * 0.85, len, 8),
      primaryMat
    );
    upper.position.y = -len / 2;
    g.add(upper);
    const tip = new THREE.Mesh(new THREE.SphereGeometry(radius, 8, 8), jointMat);
    tip.position.y = -len;
    g.add(tip);
    return g;
  };

  const leftArm = makeLimb(0.46 * scale, 0.042 * scale);
  leftArm.position.set(-0.21 * scale, 0.48 * scale, 0);
  torsoGroup.add(leftArm);

  const rightArm = makeLimb(0.46 * scale, 0.042 * scale);
  rightArm.position.set(0.21 * scale, 0.48 * scale, 0);
  torsoGroup.add(rightArm);

  // Legs
  const leftLeg = makeLimb(0.76 * scale, 0.05 * scale);
  leftLeg.position.set(-0.11 * scale, -0.02 * scale, 0);
  bodyPivot.add(leftLeg);

  const rightLeg = makeLimb(0.76 * scale, 0.05 * scale);
  rightLeg.position.set(0.11 * scale, -0.02 * scale, 0);
  bodyPivot.add(rightLeg);

  // Name sprite above avatar
  const labelHex = `#${primaryHex.toString(16).padStart(6, '0')}`;
  const labelSprite = createLabelSprite(nameLabel, labelHex, 'rgba(11, 17, 32, 0.92)', 1.95, 0.42);
  labelSprite.position.set(0, 1.92 * scale, 0);
  root.add(labelSprite);

  return {
    root,
    bodyPivot,
    torsoGroup,
    headGroup,
    leftArm,
    rightArm,
    leftLeg,
    rightLeg,
    beaconRing,
    primaryMat,
    beaconMat,
  };
}

/**
 * Builds the animated dashed 3D Rescue Entry Path meshes along the floor from Main Door to target.
 */
export function buildRescuePathVisuals(waypoints: Vec2[]): {
  group: THREE.Group;
  pulses: THREE.Mesh[];
  dispose: () => void;
} {
  const group = new THREE.Group();
  const pulses: THREE.Mesh[] = [];
  const geometries: THREE.BufferGeometry[] = [];
  const materials: THREE.Material[] = [];

  const points3D = waypoints.map((p) => new THREE.Vector3(p.x, 0.14, p.z));
  const curve = new THREE.CatmullRomCurve3(points3D, false, 'catmullrom', 0.12);

  // Dashed glowing emerald-to-crimson floor beacons along rescue path
  const dashCount = 24;
  const dashGeo = new THREE.BoxGeometry(0.18, 0.045, 0.3);
  geometries.push(dashGeo);

  for (let i = 0; i < dashCount; i++) {
    const u = i / (dashCount - 1);
    const pos = curve.getPointAt(u);
    const tangent = curve.getTangentAt(u);
    const col = new THREE.Color(0x10b981).lerp(new THREE.Color(0xf97316), u * 0.65).lerp(new THREE.Color(0xef4444), u);
    const mat = new THREE.MeshBasicMaterial({
      color: col,
      transparent: true,
      opacity: 0.96,
      depthTest: false,
    });
    materials.push(mat);

    const dash = new THREE.Mesh(dashGeo, mat);
    dash.position.copy(pos);
    dash.rotation.y = Math.atan2(tangent.x, tangent.z);
    dash.userData.u = u;
    dash.renderOrder = 18;
    group.add(dash);
    pulses.push(dash);
  }

  // Soft glowing core rail beneath dashes
  const tubeGeo = new THREE.TubeGeometry(curve, 48, 0.032, 6, false);
  const tubeMat = new THREE.MeshBasicMaterial({
    color: 0x34d399,
    transparent: true,
    opacity: 0.55,
    depthTest: false,
  });
  geometries.push(tubeGeo);
  materials.push(tubeMat);
  const tubeMesh = new THREE.Mesh(tubeGeo, tubeMat);
  tubeMesh.renderOrder = 16;
  group.add(tubeMesh);

  // Target impact beacon ring at the final waypoint
  const end = waypoints[waypoints.length - 1];
  const targetRingGeo = new THREE.RingGeometry(0.55, 0.74, 32);
  const targetRingMat = new THREE.MeshBasicMaterial({
    color: 0xef4444,
    transparent: true,
    opacity: 0.92,
    side: THREE.DoubleSide,
    depthTest: false,
  });
  geometries.push(targetRingGeo);
  materials.push(targetRingMat);
  const targetRing = new THREE.Mesh(targetRingGeo, targetRingMat);
  targetRing.rotation.x = -Math.PI / 2;
  targetRing.position.set(end.x, 0.11, end.z);
  targetRing.renderOrder = 17;
  group.add(targetRing);

  return {
    group,
    pulses,
    dispose: () => {
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
    },
  };
}
