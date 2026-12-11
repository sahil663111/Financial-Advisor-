import * as THREE from 'three';
import { AvatarController, AvatarState } from './AdvisorAvatar';

/**
 * Rigged 3D character modeled after the user's uploaded sprite sheet:
 * - Warm South Asian skin tone, short dark parted hair, neat mustache
 * - Beige & dusty-blue striped long-sleeve sweater, blue jeans, grey sneakers
 * - Full articulated head, blinking eyes, lip-sync jaw, and conversational hand gestures
 */
export function createSpriteCharacterAvatar(scene: THREE.Scene): AvatarController {
  const root = new THREE.Group();
  root.position.set(0, -1.05, 0);
  scene.add(root);

  // Materials matched to the sprite sheet
  const skinMat = new THREE.MeshStandardMaterial({
    color: 0xd69e7a,
    roughness: 0.56,
    metalness: 0.02,
  });
  const skinShadowMat = new THREE.MeshStandardMaterial({
    color: 0xbd8360,
    roughness: 0.62,
    metalness: 0.02,
  });
  const hairMat = new THREE.MeshStandardMaterial({
    color: 0x1e1b18,
    roughness: 0.72,
    metalness: 0.06,
  });
  const shirtBeigeMat = new THREE.MeshStandardMaterial({
    color: 0xd8cab2,
    roughness: 0.78,
    metalness: 0.02,
  });
  const shirtBlueMat = new THREE.MeshStandardMaterial({
    color: 0x6f98b2,
    roughness: 0.76,
    metalness: 0.03,
  });
  const jeansMat = new THREE.MeshStandardMaterial({
    color: 0x36597c,
    roughness: 0.82,
    metalness: 0.04,
  });
  const shoeMat = new THREE.MeshStandardMaterial({
    color: 0x52575e,
    roughness: 0.7,
    metalness: 0.08,
  });
  const soleMat = new THREE.MeshStandardMaterial({
    color: 0xd1d5db,
    roughness: 0.6,
  });
  const scleraMat = new THREE.MeshStandardMaterial({
    color: 0xfafafa,
    roughness: 0.22,
  });
  const irisMat = new THREE.MeshStandardMaterial({
    color: 0x2b1d14,
    roughness: 0.25,
  });
  const pupilMat = new THREE.MeshStandardMaterial({
    color: 0x090909,
    roughness: 0.15,
  });
  const lipMat = new THREE.MeshStandardMaterial({
    color: 0xa6695b,
    roughness: 0.55,
  });
  const mouthInteriorMat = new THREE.MeshStandardMaterial({
    color: 0x3b1214,
    roughness: 0.9,
  });
  const teethMat = new THREE.MeshStandardMaterial({
    color: 0xf5f5f4,
    roughness: 0.3,
  });

  // --- LEGS & SNEAKERS (Full-body sprite proportions) ---
  const hipGroup = new THREE.Group();
  hipGroup.position.set(0, 0.88, 0);
  root.add(hipGroup);

  const pelvis = new THREE.Mesh(
    new THREE.CylinderGeometry(0.165, 0.17, 0.16, 20),
    jeansMat
  );
  pelvis.scale.set(1.18, 1, 0.76);
  pelvis.castShadow = true;
  hipGroup.add(pelvis);

  const createLeg = (x: number) => {
    const legGroup = new THREE.Group();
    legGroup.position.set(x, -0.06, 0);

    const thigh = new THREE.Mesh(
      new THREE.CylinderGeometry(0.086, 0.072, 0.42, 16),
      jeansMat
    );
    thigh.position.set(0, -0.21, 0);
    thigh.castShadow = true;
    legGroup.add(thigh);

    const shin = new THREE.Mesh(
      new THREE.CylinderGeometry(0.07, 0.056, 0.38, 16),
      jeansMat
    );
    shin.position.set(0, -0.59, 0);
    shin.castShadow = true;
    legGroup.add(shin);

    const shoe = new THREE.Mesh(
      new THREE.BoxGeometry(0.095, 0.06, 0.21),
      shoeMat
    );
    shoe.position.set(0, -0.78, 0.045);
    shoe.castShadow = true;
    legGroup.add(shoe);

    const sole = new THREE.Mesh(
      new THREE.BoxGeometry(0.098, 0.018, 0.215),
      soleMat
    );
    sole.position.set(0, -0.815, 0.045);
    legGroup.add(sole);

    hipGroup.add(legGroup);
    return legGroup;
  };

  createLeg(-0.095);
  createLeg(0.095);

  // --- TORSO (Beige & Dusty-Blue Striped Sweater from Sprite) ---
  const torsoGroup = new THREE.Group();
  torsoGroup.position.set(0, 1.24, 0);
  root.add(torsoGroup);

  // Lower blue section
  const lowerTorsoGeo = new THREE.CylinderGeometry(0.185, 0.17, 0.26, 24);
  lowerTorsoGeo.scale(1.18, 1, 0.74);
  const lowerTorso = new THREE.Mesh(lowerTorsoGeo, shirtBlueMat);
  lowerTorso.position.set(0, -0.15, 0);
  lowerTorso.castShadow = true;
  torsoGroup.add(lowerTorso);

  // Middle beige stripe
  const midStripeGeo = new THREE.CylinderGeometry(0.194, 0.185, 0.08, 24);
  midStripeGeo.scale(1.18, 1, 0.74);
  const midStripe = new THREE.Mesh(midStripeGeo, shirtBeigeMat);
  midStripe.position.set(0, 0.02, 0);
  midStripe.castShadow = true;
  torsoGroup.add(midStripe);

  // Upper blue stripe
  const upperBlueGeo = new THREE.CylinderGeometry(0.205, 0.194, 0.085, 24);
  upperBlueGeo.scale(1.18, 1, 0.74);
  const upperBlue = new THREE.Mesh(upperBlueGeo, shirtBlueMat);
  upperBlue.position.set(0, 0.102, 0);
  upperBlue.castShadow = true;
  torsoGroup.add(upperBlue);

  // Top beige chest/shoulders
  const topChestGeo = new THREE.CylinderGeometry(0.195, 0.205, 0.15, 24);
  topChestGeo.scale(1.2, 1, 0.74);
  const topChest = new THREE.Mesh(topChestGeo, shirtBeigeMat);
  topChest.position.set(0, 0.218, 0);
  topChest.castShadow = true;
  torsoGroup.add(topChest);

  // Shoulders
  const shoulderGeo = new THREE.SphereGeometry(0.082, 16, 14);
  const leftShoulder = new THREE.Mesh(shoulderGeo, shirtBeigeMat);
  leftShoulder.position.set(-0.24, 0.23, 0);
  torsoGroup.add(leftShoulder);

  const rightShoulder = new THREE.Mesh(shoulderGeo, shirtBeigeMat);
  rightShoulder.position.set(0.24, 0.23, 0);
  torsoGroup.add(rightShoulder);

  // --- ARMS (Beige long-sleeve shirt + hands) ---
  const createArm = (side: -1 | 1) => {
    const armPivot = new THREE.Group();
    armPivot.position.set(side * 0.255, 0.23, 0);
    torsoGroup.add(armPivot);

    const upperArm = new THREE.Mesh(
      new THREE.CylinderGeometry(0.062, 0.054, 0.28, 16),
      shirtBeigeMat
    );
    upperArm.position.set(0, -0.14, 0);
    upperArm.castShadow = true;
    armPivot.add(upperArm);

    const forearmPivot = new THREE.Group();
    forearmPivot.position.set(0, -0.28, 0);
    armPivot.add(forearmPivot);

    const forearm = new THREE.Mesh(
      new THREE.CylinderGeometry(0.053, 0.044, 0.26, 16),
      shirtBeigeMat
    );
    forearm.position.set(0, -0.13, 0);
    forearm.castShadow = true;
    forearmPivot.add(forearm);

    const hand = new THREE.Mesh(
      new THREE.SphereGeometry(0.046, 14, 12),
      skinMat
    );
    hand.position.set(0, -0.28, 0.01);
    hand.scale.set(0.85, 1.15, 0.65);
    forearmPivot.add(hand);

    return { armPivot, forearmPivot };
  };

  const leftArm = createArm(-1);
  const rightArm = createArm(1);

  // --- NECK ---
  const neck = new THREE.Mesh(
    new THREE.CylinderGeometry(0.066, 0.076, 0.14, 18),
    skinShadowMat
  );
  neck.position.set(0, 0.34, 0.01);
  neck.castShadow = true;
  torsoGroup.add(neck);

  // --- HEAD ---
  const headPivot = new THREE.Group();
  headPivot.position.set(0, 0.48, 0.01);
  torsoGroup.add(headPivot);

  const craniumGeo = new THREE.SphereGeometry(0.165, 28, 24);
  craniumGeo.scale(0.92, 1.07, 0.96);
  const cranium = new THREE.Mesh(craniumGeo, skinMat);
  cranium.position.set(0, 0.08, 0);
  cranium.castShadow = true;
  headPivot.add(cranium);

  // Ears
  const earGeo = new THREE.SphereGeometry(0.034, 12, 12);
  earGeo.scale(0.45, 0.95, 0.65);
  const leftEar = new THREE.Mesh(earGeo, skinShadowMat);
  leftEar.position.set(-0.152, 0.055, -0.01);
  headPivot.add(leftEar);
  const rightEar = new THREE.Mesh(earGeo, skinShadowMat);
  rightEar.position.set(0.152, 0.055, -0.01);
  headPivot.add(rightEar);

  // Nose
  const noseBridge = new THREE.Mesh(
    new THREE.BoxGeometry(0.024, 0.058, 0.032),
    skinShadowMat
  );
  noseBridge.position.set(0, 0.06, 0.155);
  noseBridge.rotation.x = -0.16;
  headPivot.add(noseBridge);

  const noseTip = new THREE.Mesh(
    new THREE.SphereGeometry(0.019, 12, 12),
    skinMat
  );
  noseTip.position.set(0, 0.034, 0.168);
  noseTip.scale.set(1.15, 0.85, 1.05);
  headPivot.add(noseTip);

  // Eyes (with blinking & tracking)
  const createEye = (x: number) => {
    const eyeGroup = new THREE.Group();
    eyeGroup.position.set(x, 0.085, 0.135);

    const sclera = new THREE.Mesh(
      new THREE.SphereGeometry(0.024, 16, 14),
      scleraMat
    );
    sclera.scale.set(1.1, 0.86, 0.72);
    eyeGroup.add(sclera);

    const pupilPivot = new THREE.Group();
    eyeGroup.add(pupilPivot);

    const iris = new THREE.Mesh(
      new THREE.SphereGeometry(0.014, 14, 14),
      irisMat
    );
    iris.position.set(0, 0, 0.014);
    iris.scale.set(1, 1, 0.45);
    pupilPivot.add(iris);

    const pupil = new THREE.Mesh(
      new THREE.SphereGeometry(0.008, 10, 10),
      pupilMat
    );
    pupil.position.set(0, 0, 0.017);
    pupil.scale.set(1, 1, 0.45);
    pupilPivot.add(pupil);

    const eyelid = new THREE.Mesh(
      new THREE.SphereGeometry(
        0.026,
        14,
        10,
        0,
        Math.PI * 2,
        0,
        Math.PI * 0.55
      ),
      skinShadowMat
    );
    eyelid.scale.set(1.12, 0.9, 0.78);
    eyelid.rotation.x = -1.25;
    eyeGroup.add(eyelid);

    headPivot.add(eyeGroup);
    return { pupilPivot, eyelid };
  };

  const leftEye = createEye(-0.055);
  const rightEye = createEye(0.055);

  // Thick dark eyebrows (matching sprite)
  const browGeo = new THREE.BoxGeometry(0.052, 0.013, 0.016);
  const leftBrow = new THREE.Mesh(browGeo, hairMat);
  leftBrow.position.set(-0.055, 0.125, 0.148);
  leftBrow.rotation.z = 0.06;
  headPivot.add(leftBrow);

  const rightBrow = new THREE.Mesh(browGeo, hairMat);
  rightBrow.position.set(0.055, 0.125, 0.148);
  rightBrow.rotation.z = -0.06;
  headPivot.add(rightBrow);

  // Short neatly parted dark hair (matching sprite)
  const hairCap = new THREE.Mesh(
    new THREE.SphereGeometry(0.172, 24, 20, 0, Math.PI * 2, 0, Math.PI * 0.54),
    hairMat
  );
  hairCap.position.set(0, 0.09, -0.008);
  hairCap.scale.set(0.95, 1.08, 1.0);
  hairCap.rotation.x = -0.22;
  headPivot.add(hairCap);

  const hairFront = new THREE.Mesh(
    new THREE.BoxGeometry(0.22, 0.055, 0.13),
    hairMat
  );
  hairFront.position.set(0.012, 0.215, 0.05);
  hairFront.rotation.z = -0.08;
  hairFront.rotation.x = 0.2;
  headPivot.add(hairFront);

  // --- MUSTACHE & ARTICULATED MOUTH / JAW ---
  const mustache = new THREE.Mesh(
    new THREE.BoxGeometry(0.066, 0.014, 0.018),
    hairMat
  );
  mustache.position.set(0, 0.006, 0.158);
  headPivot.add(mustache);

  const mouthInterior = new THREE.Mesh(
    new THREE.SphereGeometry(0.032, 14, 10),
    mouthInteriorMat
  );
  mouthInterior.position.set(0, -0.018, 0.138);
  mouthInterior.scale.set(1.15, 0.45, 0.65);
  headPivot.add(mouthInterior);

  const upperTeeth = new THREE.Mesh(
    new THREE.BoxGeometry(0.044, 0.01, 0.014),
    teethMat
  );
  upperTeeth.position.set(0, -0.008, 0.15);
  headPivot.add(upperTeeth);

  const upperLip = new THREE.Mesh(
    new THREE.BoxGeometry(0.054, 0.012, 0.018),
    lipMat
  );
  upperLip.position.set(0, -0.006, 0.158);
  headPivot.add(upperLip);

  const jawPivot = new THREE.Group();
  jawPivot.position.set(0, 0.008, 0.015);
  headPivot.add(jawPivot);

  const chinGeo = new THREE.SphereGeometry(0.112, 20, 16);
  chinGeo.scale(0.88, 0.78, 0.92);
  const chin = new THREE.Mesh(chinGeo, skinMat);
  chin.position.set(0, -0.056, 0.032);
  jawPivot.add(chin);

  const lowerLip = new THREE.Mesh(
    new THREE.BoxGeometry(0.05, 0.013, 0.018),
    lipMat
  );
  lowerLip.position.set(0, -0.028, 0.14);
  jawPivot.add(lowerLip);

  // --- ANIMATION STATE ---
  let currentState: AvatarState = 'idle';
  let jawOpen = 0;
  let targetJawOpen = 0;
  let speechPulse = 0;
  let pointerX = 0;
  let pointerY = 0;
  let nextBlinkAt = 2.0;
  let blinkProgress = 0;
  let isBlinking = false;

  const setState = (state: AvatarState) => {
    currentState = state;
    if (state !== 'speaking') {
      targetJawOpen = 0;
      speechPulse = 0;
    }
  };

  const pulseSpeech = (intensity = 0.75) => {
    speechPulse = Math.max(speechPulse, Math.min(1, intensity));
  };

  const setPointerLook = (nx: number, ny: number) => {
    pointerX = Math.max(-1, Math.min(1, nx));
    pointerY = Math.max(-1, Math.min(1, ny));
  };

  const update = (delta: number, elapsed: number) => {
    const dt = Math.min(delta, 0.05);

    // Breathing
    const breath = Math.sin(elapsed * 1.7) * 0.009;
    torsoGroup.position.y = 1.24 + breath;

    // Blinking
    if (!isBlinking && elapsed >= nextBlinkAt) {
      isBlinking = true;
      blinkProgress = 0;
      nextBlinkAt = elapsed + 2.4 + Math.random() * 3.0;
    }
    let lidAngle = -1.25;
    if (isBlinking) {
      blinkProgress += dt * 7.5;
      if (blinkProgress >= 1) {
        isBlinking = false;
      } else {
        lidAngle = THREE.MathUtils.lerp(-1.25, 0.15, Math.sin(blinkProgress * Math.PI));
      }
    }
    leftEye.eyelid.rotation.x = lidAngle;
    rightEye.eyelid.rotation.x = lidAngle;

    // Eye tracking
    const lookX = pointerX * 0.16 + Math.sin(elapsed * 0.5) * 0.03;
    const lookY = pointerY * 0.12;
    leftEye.pupilPivot.rotation.set(-lookY, lookX, 0);
    rightEye.pupilPivot.rotation.set(-lookY, lookX, 0);

    // Head & Arm Gestures
    let targetHeadX = -pointerY * 0.06 + Math.sin(elapsed * 0.7) * 0.02;
    let targetHeadY = pointerX * 0.14 + Math.sin(elapsed * 0.45) * 0.035;
    let targetHeadZ = Math.sin(elapsed * 0.6) * 0.02;
    let browLift = 0;

    let lArmX = 0.08;
    let lArmZ = -0.14;
    let lForeX = -0.22;
    let rArmX = 0.08;
    let rArmZ = 0.14;
    let rForeX = -0.22;

    if (currentState === 'listening') {
      targetHeadX = 0.05 + Math.sin(elapsed * 2.2) * 0.025;
      targetHeadZ = 0.035;
      browLift = 0.007;
    } else if (currentState === 'thinking') {
      targetHeadX = -0.07;
      targetHeadY = 0.16;
      targetHeadZ = -0.05;
      rArmX = -0.25;
      rForeX = -1.1;
    } else if (currentState === 'speaking') {
      targetHeadX = Math.sin(elapsed * 3.2) * 0.04;
      targetHeadY = pointerX * 0.08 + Math.sin(elapsed * 1.8) * 0.07;
      targetHeadZ = Math.sin(elapsed * 2.3) * 0.03;
      browLift = 0.005 + Math.abs(Math.sin(elapsed * 3.2)) * 0.005;

      lArmX = -0.05 + Math.sin(elapsed * 2.4) * 0.1;
      lArmZ = -0.18;
      lForeX = -0.65 + Math.sin(elapsed * 3.0) * 0.14;

      rArmX = -0.05 + Math.cos(elapsed * 2.2) * 0.12;
      rArmZ = 0.18;
      rForeX = -0.68 + Math.cos(elapsed * 2.9) * 0.16;
    }

    headPivot.rotation.x = THREE.MathUtils.lerp(headPivot.rotation.x, targetHeadX, dt * 6);
    headPivot.rotation.y = THREE.MathUtils.lerp(headPivot.rotation.y, targetHeadY, dt * 6);
    headPivot.rotation.z = THREE.MathUtils.lerp(headPivot.rotation.z, targetHeadZ, dt * 6);

    leftBrow.position.y = THREE.MathUtils.lerp(leftBrow.position.y, 0.125 + browLift, dt * 8);
    rightBrow.position.y = THREE.MathUtils.lerp(rightBrow.position.y, 0.125 + browLift, dt * 8);

    leftArm.armPivot.rotation.x = THREE.MathUtils.lerp(leftArm.armPivot.rotation.x, lArmX, dt * 5);
    leftArm.armPivot.rotation.z = THREE.MathUtils.lerp(leftArm.armPivot.rotation.z, lArmZ, dt * 5);
    leftArm.forearmPivot.rotation.x = THREE.MathUtils.lerp(leftArm.forearmPivot.rotation.x, lForeX, dt * 5);

    rightArm.armPivot.rotation.x = THREE.MathUtils.lerp(rightArm.armPivot.rotation.x, rArmX, dt * 5);
    rightArm.armPivot.rotation.z = THREE.MathUtils.lerp(rightArm.armPivot.rotation.z, rArmZ, dt * 5);
    rightArm.forearmPivot.rotation.x = THREE.MathUtils.lerp(rightArm.forearmPivot.rotation.x, rForeX, dt * 5);

    // Subtle natural lip-sync
    if (currentState === 'speaking') {
      speechPulse = Math.max(0, speechPulse - dt * 4.0);
      const wave = 0.5 + 0.5 * Math.sin(elapsed * 13.0);
      targetJawOpen = Math.min(0.45, 0.14 + wave * 0.18 + speechPulse * 0.13);
    } else {
      targetJawOpen = 0;
    }

    jawOpen = THREE.MathUtils.lerp(jawOpen, targetJawOpen, dt * 18);
    jawPivot.rotation.x = jawOpen * 0.22;
    jawPivot.position.y = 0.008 - jawOpen * 0.009;
    mouthInterior.scale.y = 0.25 + jawOpen * 0.7;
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
      shirtBeigeMat,
      shirtBlueMat,
      jeansMat,
      shoeMat,
      soleMat,
      scleraMat,
      irisMat,
      pupilMat,
      lipMat,
      mouthInteriorMat,
      teethMat,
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
