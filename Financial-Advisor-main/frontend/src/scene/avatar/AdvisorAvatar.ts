import * as THREE from 'three';

export type AvatarState = 'idle' | 'listening' | 'thinking' | 'speaking';

export interface AvatarController {
  setState: (state: AvatarState) => void;
  pulseSpeech: (intensity?: number) => void;
  setPointerLook: (nx: number, ny: number) => void;
  update: (delta: number, elapsed: number) => void;
  dispose: () => void;
}

/**
 * Builds a stylized, expressive 3D human financial advisor ("Marcus Vance")
 * using procedural Three.js geometry with articulated head, jaw/lips, eyes,
 * eyebrows, tailored suit, tie, and expressive idle/listening/thinking/speaking animations.
 */
export function createAdvisorAvatar(scene: THREE.Scene): AvatarController {
  const root = new THREE.Group();
  root.position.set(0, -1.05, 0);
  scene.add(root);

  // Shared materials
  const skinMat = new THREE.MeshStandardMaterial({
    color: 0xe3b396,
    roughness: 0.58,
    metalness: 0.02,
  });
  const skinShadowMat = new THREE.MeshStandardMaterial({
    color: 0xc99274,
    roughness: 0.65,
    metalness: 0.02,
  });
  const hairMat = new THREE.MeshStandardMaterial({
    color: 0x26211f,
    roughness: 0.72,
    metalness: 0.08,
  });
  const suitMat = new THREE.MeshStandardMaterial({
    color: 0x1a2639,
    roughness: 0.68,
    metalness: 0.08,
  });
  const suitLapelMat = new THREE.MeshStandardMaterial({
    color: 0x141d2c,
    roughness: 0.6,
    metalness: 0.1,
  });
  const shirtMat = new THREE.MeshStandardMaterial({
    color: 0xf4f6f9,
    roughness: 0.55,
    metalness: 0.02,
  });
  const tieMat = new THREE.MeshStandardMaterial({
    color: 0x0f766e,
    roughness: 0.42,
    metalness: 0.15,
  });
  const goldMat = new THREE.MeshStandardMaterial({
    color: 0xd4af37,
    roughness: 0.25,
    metalness: 0.85,
  });
  const glassesFrameMat = new THREE.MeshStandardMaterial({
    color: 0x1e293b,
    roughness: 0.3,
    metalness: 0.7,
  });
  const glassLensMat = new THREE.MeshPhysicalMaterial({
    color: 0xdbeafe,
    transparent: true,
    opacity: 0.18,
    roughness: 0.05,
    metalness: 0.1,
    clearcoat: 1,
  });
  const scleraMat = new THREE.MeshStandardMaterial({
    color: 0xfafafa,
    roughness: 0.25,
  });
  const irisMat = new THREE.MeshStandardMaterial({
    color: 0x2c4a3e,
    roughness: 0.25,
    metalness: 0.1,
  });
  const pupilMat = new THREE.MeshStandardMaterial({
    color: 0x0a0a0a,
    roughness: 0.15,
  });
  const lipMat = new THREE.MeshStandardMaterial({
    color: 0xb97668,
    roughness: 0.55,
  });
  const mouthInteriorMat = new THREE.MeshStandardMaterial({
    color: 0x3a1214,
    roughness: 0.9,
  });
  const teethMat = new THREE.MeshStandardMaterial({
    color: 0xf5f5f4,
    roughness: 0.3,
  });

  // --- TORSO & SUIT ---
  const torsoGroup = new THREE.Group();
  torsoGroup.position.set(0, 0.95, 0);
  root.add(torsoGroup);

  // Jacket main body
  const chestGeo = new THREE.CylinderGeometry(0.32, 0.26, 0.68, 28);
  chestGeo.scale(1.18, 1, 0.72);
  const chest = new THREE.Mesh(chestGeo, suitMat);
  chest.castShadow = true;
  chest.receiveShadow = true;
  torsoGroup.add(chest);

  // Shoulders
  const shoulderGeo = new THREE.SphereGeometry(0.14, 20, 16);
  const leftShoulder = new THREE.Mesh(shoulderGeo, suitMat);
  leftShoulder.position.set(-0.36, 0.24, 0);
  leftShoulder.scale.set(1.1, 0.85, 0.9);
  leftShoulder.castShadow = true;
  torsoGroup.add(leftShoulder);

  const rightShoulder = new THREE.Mesh(shoulderGeo, suitMat);
  rightShoulder.position.set(0.36, 0.24, 0);
  rightShoulder.scale.set(1.1, 0.85, 0.9);
  rightShoulder.castShadow = true;
  torsoGroup.add(rightShoulder);

  // White dress shirt V-front
  const shirtFrontGeo = new THREE.ConeGeometry(0.15, 0.42, 4);
  const shirtFront = new THREE.Mesh(shirtFrontGeo, shirtMat);
  shirtFront.rotation.z = Math.PI;
  shirtFront.rotation.y = Math.PI / 4;
  shirtFront.position.set(0, 0.16, 0.19);
  shirtFront.scale.set(1.1, 1, 0.35);
  torsoGroup.add(shirtFront);

  // Suit lapels
  const lapelGeo = new THREE.BoxGeometry(0.08, 0.44, 0.03);
  const leftLapel = new THREE.Mesh(lapelGeo, suitLapelMat);
  leftLapel.position.set(-0.11, 0.14, 0.215);
  leftLapel.rotation.z = -0.26;
  leftLapel.rotation.y = 0.18;
  torsoGroup.add(leftLapel);

  const rightLapel = new THREE.Mesh(lapelGeo, suitLapelMat);
  rightLapel.position.set(0.11, 0.14, 0.215);
  rightLapel.rotation.z = 0.26;
  rightLapel.rotation.y = -0.18;
  torsoGroup.add(rightLapel);

  // Tie knot & blade
  const tieKnot = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.055, 0.04), tieMat);
  tieKnot.position.set(0, 0.3, 0.22);
  tieKnot.rotation.z = Math.PI / 4;
  torsoGroup.add(tieKnot);

  const tieBladeGeo = new THREE.ConeGeometry(0.042, 0.34, 4);
  const tieBlade = new THREE.Mesh(tieBladeGeo, tieMat);
  tieBlade.position.set(0, 0.11, 0.225);
  tieBlade.rotation.z = Math.PI;
  tieBlade.rotation.y = Math.PI / 4;
  tieBlade.scale.set(1, 1, 0.35);
  torsoGroup.add(tieBlade);

  // Pocket square + gold lapel pin
  const pocketSquare = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.045, 0.015), tieMat);
  pocketSquare.position.set(0.2, 0.14, 0.225);
  pocketSquare.rotation.z = -0.15;
  torsoGroup.add(pocketSquare);

  const lapelPin = new THREE.Mesh(new THREE.SphereGeometry(0.011, 12, 12), goldMat);
  lapelPin.position.set(-0.125, 0.22, 0.235);
  torsoGroup.add(lapelPin);

  // Arms (articulated at shoulders and elbows for natural gestures)
  const leftArmPivot = new THREE.Group();
  leftArmPivot.position.set(-0.4, 0.24, 0);
  torsoGroup.add(leftArmPivot);

  const upperArmGeo = new THREE.CylinderGeometry(0.085, 0.072, 0.36, 16);
  const leftUpperArm = new THREE.Mesh(upperArmGeo, suitMat);
  leftUpperArm.position.set(0, -0.18, 0);
  leftUpperArm.castShadow = true;
  leftArmPivot.add(leftUpperArm);

  const leftForearmPivot = new THREE.Group();
  leftForearmPivot.position.set(0, -0.36, 0);
  leftArmPivot.add(leftForearmPivot);

  const forearmGeo = new THREE.CylinderGeometry(0.07, 0.056, 0.34, 16);
  const leftForearm = new THREE.Mesh(forearmGeo, suitMat);
  leftForearm.position.set(0, -0.16, 0);
  leftForearm.castShadow = true;
  leftForearmPivot.add(leftForearm);

  const leftHand = new THREE.Mesh(new THREE.SphereGeometry(0.058, 16, 14), skinMat);
  leftHand.position.set(0, -0.35, 0.01);
  leftHand.scale.set(0.85, 1.15, 0.65);
  leftForearmPivot.add(leftHand);

  const rightArmPivot = new THREE.Group();
  rightArmPivot.position.set(0.4, 0.24, 0);
  torsoGroup.add(rightArmPivot);

  const rightUpperArm = new THREE.Mesh(upperArmGeo, suitMat);
  rightUpperArm.position.set(0, -0.18, 0);
  rightUpperArm.castShadow = true;
  rightArmPivot.add(rightUpperArm);

  const rightForearmPivot = new THREE.Group();
  rightForearmPivot.position.set(0, -0.36, 0);
  rightArmPivot.add(rightForearmPivot);

  const rightForearm = new THREE.Mesh(forearmGeo, suitMat);
  rightForearm.position.set(0, -0.16, 0);
  rightForearm.castShadow = true;
  rightForearmPivot.add(rightForearm);

  const rightHand = new THREE.Mesh(new THREE.SphereGeometry(0.058, 16, 14), skinMat);
  rightHand.position.set(0, -0.35, 0.01);
  rightHand.scale.set(0.85, 1.15, 0.65);
  rightForearmPivot.add(rightHand);

  // Subtle resting arm pose
  leftArmPivot.rotation.set(0.18, 0, 0.1);
  leftForearmPivot.rotation.set(-0.55, 0, -0.18);
  rightArmPivot.rotation.set(0.18, 0, -0.1);
  rightForearmPivot.rotation.set(-0.55, 0, 0.18);

  // --- NECK ---
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.082, 0.095, 0.18, 20), skinShadowMat);
  neck.position.set(0, 0.41, 0.01);
  neck.castShadow = true;
  torsoGroup.add(neck);

  // Shirt collar
  const collar = new THREE.Mesh(
    new THREE.CylinderGeometry(0.112, 0.122, 0.075, 24, 1, true, Math.PI * 0.18, Math.PI * 1.64),
    shirtMat
  );
  collar.position.set(0, 0.36, 0.01);
  collar.rotation.y = Math.PI;
  torsoGroup.add(collar);

  // --- HEAD ---
  const headPivot = new THREE.Group();
  headPivot.position.set(0, 0.56, 0.02);
  torsoGroup.add(headPivot);

  // Cranium + Cheekbones
  const craniumGeo = new THREE.SphereGeometry(0.205, 32, 28);
  craniumGeo.scale(0.92, 1.08, 0.98);
  const cranium = new THREE.Mesh(craniumGeo, skinMat);
  cranium.position.set(0, 0.09, 0);
  cranium.castShadow = true;
  headPivot.add(cranium);

  // Upper face / cheekbones
  const faceGeo = new THREE.SphereGeometry(0.185, 28, 24);
  faceGeo.scale(0.9, 0.92, 0.88);
  const faceMesh = new THREE.Mesh(faceGeo, skinMat);
  faceMesh.position.set(0, 0.05, 0.032);
  headPivot.add(faceMesh);

  // Ears
  const earGeo = new THREE.SphereGeometry(0.042, 14, 14);
  earGeo.scale(0.45, 0.95, 0.65);
  const leftEar = new THREE.Mesh(earGeo, skinShadowMat);
  leftEar.position.set(-0.185, 0.06, -0.01);
  headPivot.add(leftEar);

  const rightEar = new THREE.Mesh(earGeo, skinShadowMat);
  rightEar.position.set(0.185, 0.06, -0.01);
  headPivot.add(rightEar);

  // Nose
  const noseBridge = new THREE.Mesh(new THREE.BoxGeometry(0.028, 0.072, 0.038), skinShadowMat);
  noseBridge.position.set(0, 0.065, 0.195);
  noseBridge.rotation.x = -0.18;
  headPivot.add(noseBridge);

  const noseTip = new THREE.Mesh(new THREE.SphereGeometry(0.022, 14, 14), skinMat);
  noseTip.position.set(0, 0.032, 0.21);
  noseTip.scale.set(1.15, 0.85, 1.05);
  headPivot.add(noseTip);

  // Eyes (with tracking pupils & eyelids for blinking)
  const createEye = (x: number) => {
    const eyeGroup = new THREE.Group();
    eyeGroup.position.set(x, 0.095, 0.168);

    const sclera = new THREE.Mesh(new THREE.SphereGeometry(0.029, 18, 16), scleraMat);
    sclera.scale.set(1.1, 0.88, 0.72);
    eyeGroup.add(sclera);

    const pupilPivot = new THREE.Group();
    eyeGroup.add(pupilPivot);

    const iris = new THREE.Mesh(new THREE.SphereGeometry(0.016, 16, 16), irisMat);
    iris.position.set(0, 0, 0.017);
    iris.scale.set(1, 1, 0.45);
    pupilPivot.add(iris);

    const pupil = new THREE.Mesh(new THREE.SphereGeometry(0.009, 12, 12), pupilMat);
    pupil.position.set(0, 0, 0.021);
    pupil.scale.set(1, 1, 0.45);
    pupilPivot.add(pupil);

    // Upper eyelid
    const eyelid = new THREE.Mesh(
      new THREE.SphereGeometry(0.0315, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.55),
      skinShadowMat
    );
    eyelid.scale.set(1.12, 0.92, 0.78);
    eyelid.rotation.x = -1.25; // open position
    eyeGroup.add(eyelid);

    headPivot.add(eyeGroup);
    return { eyeGroup, pupilPivot, eyelid };
  };

  const leftEye = createEye(-0.068);
  const rightEye = createEye(0.068);

  // Eyebrows
  const browGeo = new THREE.BoxGeometry(0.064, 0.014, 0.018);
  const leftBrow = new THREE.Mesh(browGeo, hairMat);
  leftBrow.position.set(-0.068, 0.142, 0.18);
  leftBrow.rotation.z = 0.08;
  headPivot.add(leftBrow);

  const rightBrow = new THREE.Mesh(browGeo, hairMat);
  rightBrow.position.set(0.068, 0.142, 0.18);
  rightBrow.rotation.z = -0.08;
  headPivot.add(rightBrow);

  // Stylish Glasses
  const glassesGroup = new THREE.Group();
  glassesGroup.position.set(0, 0.095, 0.195);
  headPivot.add(glassesGroup);

  const rimGeo = new THREE.TorusGeometry(0.037, 0.0038, 10, 24);
  const leftRim = new THREE.Mesh(rimGeo, glassesFrameMat);
  leftRim.position.set(-0.068, 0, 0);
  leftRim.scale.set(1.15, 0.88, 1);
  glassesGroup.add(leftRim);

  const rightRim = new THREE.Mesh(rimGeo, glassesFrameMat);
  rightRim.position.set(0.068, 0, 0);
  rightRim.scale.set(1.15, 0.88, 1);
  glassesGroup.add(rightRim);

  const lensGeo = new THREE.CircleGeometry(0.035, 24);
  const leftLens = new THREE.Mesh(lensGeo, glassLensMat);
  leftLens.position.set(-0.068, 0, 0.001);
  leftLens.scale.set(1.12, 0.85, 1);
  glassesGroup.add(leftLens);

  const rightLens = new THREE.Mesh(lensGeo, glassLensMat);
  rightLens.position.set(0.068, 0, 0.001);
  rightLens.scale.set(1.12, 0.85, 1);
  glassesGroup.add(rightLens);

  const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.005, 0.005), glassesFrameMat);
  bridge.position.set(0, 0.006, 0);
  glassesGroup.add(bridge);

  // --- HAIR (Tailored executive side-part) ---
  const hairGroup = new THREE.Group();
  headPivot.add(hairGroup);

  const hairCap = new THREE.Mesh(
    new THREE.SphereGeometry(0.212, 28, 22, 0, Math.PI * 2, 0, Math.PI * 0.54),
    hairMat
  );
  hairCap.position.set(0, 0.1, -0.01);
  hairCap.scale.set(0.94, 1.08, 1.0);
  hairCap.rotation.x = -0.18;
  hairGroup.add(hairCap);

  const hairSweep = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.075, 0.16), hairMat);
  hairSweep.position.set(0.02, 0.255, 0.065);
  hairSweep.rotation.z = -0.1;
  hairSweep.rotation.x = 0.22;
  hairGroup.add(hairSweep);

  const leftSideburn = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.09, 0.06), hairMat);
  leftSideburn.position.set(-0.175, 0.09, 0.03);
  hairGroup.add(leftSideburn);

  const rightSideburn = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.09, 0.06), hairMat);
  rightSideburn.position.set(0.175, 0.09, 0.03);
  hairGroup.add(rightSideburn);

  // --- ARTICULATED JAW & MOUTH (for realistic lip-sync) ---
  const mouthInterior = new THREE.Mesh(new THREE.SphereGeometry(0.042, 16, 12), mouthInteriorMat);
  mouthInterior.position.set(0, -0.028, 0.162);
  mouthInterior.scale.set(1.2, 0.55, 0.7);
  headPivot.add(mouthInterior);

  const upperTeeth = new THREE.Mesh(new THREE.BoxGeometry(0.056, 0.014, 0.018), teethMat);
  upperTeeth.position.set(0, -0.016, 0.178);
  headPivot.add(upperTeeth);

  const upperLip = new THREE.Mesh(new THREE.BoxGeometry(0.068, 0.015, 0.022), lipMat);
  upperLip.position.set(0, -0.012, 0.188);
  headPivot.add(upperLip);

  const jawPivot = new THREE.Group();
  jawPivot.position.set(0, 0.01, 0.02);
  headPivot.add(jawPivot);

  const chinGeo = new THREE.SphereGeometry(0.138, 24, 18);
  chinGeo.scale(0.88, 0.78, 0.92);
  const chin = new THREE.Mesh(chinGeo, skinMat);
  chin.position.set(0, -0.068, 0.042);
  jawPivot.add(chin);

  const lowerLip = new THREE.Mesh(new THREE.BoxGeometry(0.062, 0.016, 0.022), lipMat);
  lowerLip.position.set(0, -0.036, 0.165);
  jawPivot.add(lowerLip);

  const lowerTeeth = new THREE.Mesh(new THREE.BoxGeometry(0.052, 0.012, 0.016), teethMat);
  lowerTeeth.position.set(0, -0.034, 0.156);
  jawPivot.add(lowerTeeth);

  // --- DESK PROP (Foreground financial desk) ---
  const deskMat = new THREE.MeshStandardMaterial({
    color: 0x161b22,
    roughness: 0.35,
    metalness: 0.25,
  });
  const desk = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.08, 0.75), deskMat);
  desk.position.set(0, 0.42, 0.42);
  desk.receiveShadow = true;
  root.add(desk);

  // Subtle glowing accent strip on desk
  const accentMat = new THREE.MeshStandardMaterial({
    color: 0x10b981,
    emissive: 0x059669,
    emissiveIntensity: 0.55,
    roughness: 0.3,
  });
  const deskTrim = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.012, 0.02), accentMat);
  deskTrim.position.set(0, 0.455, 0.79);
  root.add(deskTrim);

  // --- ANIMATION STATE ---
  let currentState: AvatarState = 'idle';
  let jawOpen = 0;
  let targetJawOpen = 0;
  let speechPulse = 0;
  let pointerX = 0;
  let pointerY = 0;
  let nextBlinkAt = 2.2;
  let blinkProgress = 0;
  let isBlinking = false;

  const setState = (state: AvatarState) => {
    currentState = state;
    if (state !== 'speaking') {
      targetJawOpen = 0;
      speechPulse = 0;
    }
  };

  const pulseSpeech = (intensity = 0.85) => {
    speechPulse = Math.max(speechPulse, Math.min(1, intensity));
  };

  const setPointerLook = (nx: number, ny: number) => {
    pointerX = Math.max(-1, Math.min(1, nx));
    pointerY = Math.max(-1, Math.min(1, ny));
  };

  const update = (delta: number, elapsed: number) => {
    const dt = Math.min(delta, 0.05);

    // 1. Breathing
    const breath = Math.sin(elapsed * 1.65) * 0.012;
    torsoGroup.position.y = 0.95 + breath;
    torsoGroup.rotation.x = Math.sin(elapsed * 0.8) * 0.015;

    // 2. Blinking
    if (!isBlinking && elapsed >= nextBlinkAt) {
      isBlinking = true;
      blinkProgress = 0;
      nextBlinkAt = elapsed + 2.4 + Math.random() * 3.2;
    }
    let lidAngle = -1.25;
    if (isBlinking) {
      blinkProgress += dt * 7.5;
      if (blinkProgress >= 1) {
        isBlinking = false;
      } else {
        const closeAmount = Math.sin(blinkProgress * Math.PI);
        lidAngle = THREE.MathUtils.lerp(-1.25, 0.15, closeAmount);
      }
    }
    leftEye.eyelid.rotation.x = lidAngle;
    rightEye.eyelid.rotation.x = lidAngle;

    // 3. Eye pupil tracking
    const lookX = pointerX * 0.16 + Math.sin(elapsed * 0.5) * 0.03;
    const lookY = pointerY * 0.12;
    leftEye.pupilPivot.rotation.set(-lookY, lookX, 0);
    rightEye.pupilPivot.rotation.set(-lookY, lookX, 0);

    // 4. Head, Brow & Arm Gestures by State
    let targetHeadX = -pointerY * 0.06 + Math.sin(elapsed * 0.7) * 0.02;
    let targetHeadY = pointerX * 0.12 + Math.sin(elapsed * 0.45) * 0.035;
    let targetHeadZ = Math.sin(elapsed * 0.6) * 0.02;
    let browLift = 0;

    let leftArmX = 0.18;
    let leftArmZ = 0.1;
    let leftForeX = -0.55;
    let rightArmX = 0.18;
    let rightArmZ = -0.1;
    let rightForeX = -0.55;

    if (currentState === 'listening') {
      // Attentive slight forward lean and subtle nod
      targetHeadX = 0.05 + Math.sin(elapsed * 2.1) * 0.025;
      targetHeadZ = 0.04;
      browLift = 0.008;
    } else if (currentState === 'thinking') {
      // Thoughtful upward/side glance
      targetHeadX = -0.07;
      targetHeadY = 0.16 + Math.sin(elapsed * 1.1) * 0.04;
      targetHeadZ = -0.05;
      browLift = -0.004;
      rightArmX = -0.15;
      rightForeX = -1.15; // hand raised thoughtfully
    } else if (currentState === 'speaking') {
      // Expressive conversational head + hand gestures
      targetHeadX = Math.sin(elapsed * 3.1) * 0.045;
      targetHeadY = pointerX * 0.08 + Math.sin(elapsed * 1.7) * 0.07;
      targetHeadZ = Math.sin(elapsed * 2.3) * 0.035;
      browLift = 0.006 + Math.abs(Math.sin(elapsed * 3.4)) * 0.006;

      leftArmX = 0.02 + Math.sin(elapsed * 2.4) * 0.12;
      leftForeX = -0.82 + Math.sin(elapsed * 3.1) * 0.16;
      rightArmX = 0.02 + Math.cos(elapsed * 2.2) * 0.14;
      rightForeX = -0.85 + Math.cos(elapsed * 2.9) * 0.18;
    }

    headPivot.rotation.x = THREE.MathUtils.lerp(headPivot.rotation.x, targetHeadX, dt * 6);
    headPivot.rotation.y = THREE.MathUtils.lerp(headPivot.rotation.y, targetHeadY, dt * 6);
    headPivot.rotation.z = THREE.MathUtils.lerp(headPivot.rotation.z, targetHeadZ, dt * 6);

    leftBrow.position.y = THREE.MathUtils.lerp(leftBrow.position.y, 0.142 + browLift, dt * 8);
    rightBrow.position.y = THREE.MathUtils.lerp(rightBrow.position.y, 0.142 + browLift, dt * 8);

    leftArmPivot.rotation.x = THREE.MathUtils.lerp(leftArmPivot.rotation.x, leftArmX, dt * 5);
    leftArmPivot.rotation.z = THREE.MathUtils.lerp(leftArmPivot.rotation.z, leftArmZ, dt * 5);
    leftForearmPivot.rotation.x = THREE.MathUtils.lerp(leftForearmPivot.rotation.x, leftForeX, dt * 5);

    rightArmPivot.rotation.x = THREE.MathUtils.lerp(rightArmPivot.rotation.x, rightArmX, dt * 5);
    rightArmPivot.rotation.z = THREE.MathUtils.lerp(rightArmPivot.rotation.z, rightArmZ, dt * 5);
    rightForearmPivot.rotation.x = THREE.MathUtils.lerp(rightForearmPivot.rotation.x, rightForeX, dt * 5);

    // 5. Lip-Sync / Jaw Animation
    if (currentState === 'speaking') {
      speechPulse = Math.max(0, speechPulse - dt * 3.8);
      const syllableWave =
        0.35 +
        0.3 * Math.abs(Math.sin(elapsed * 11.5)) +
        0.2 * Math.abs(Math.sin(elapsed * 17.3));
      targetJawOpen = Math.min(1, syllableWave * 0.65 + speechPulse * 0.55);
    } else {
      targetJawOpen = 0;
    }

    jawOpen = THREE.MathUtils.lerp(jawOpen, targetJawOpen, dt * 18);
    jawPivot.rotation.x = jawOpen * 0.24;
    jawPivot.position.y = 0.01 - jawOpen * 0.012;
    mouthInterior.scale.y = 0.35 + jawOpen * 0.95;
  };

  const dispose = () => {
    root.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry.dispose();
      }
    });
    [
      skinMat,
      skinShadowMat,
      hairMat,
      suitMat,
      suitLapelMat,
      shirtMat,
      tieMat,
      goldMat,
      glassesFrameMat,
      glassLensMat,
      scleraMat,
      irisMat,
      pupilMat,
      lipMat,
      mouthInteriorMat,
      teethMat,
      deskMat,
      accentMat,
    ].forEach((m) => m.dispose());
    scene.remove(root);
  };

  return {
    setState,
    pulseSpeech,
    setPointerLook,
    update,
    dispose,
  };
}
