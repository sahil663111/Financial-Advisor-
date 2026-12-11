import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { AvatarController, AvatarState } from './AdvisorAvatar';

export type AvatarModelChoice =
  | 'indian-sprite-3d'
  | 'male-talking-avatar'
  | 'human-talking-avatar'
  | 'dark-suit-executive'
  | 'blue-shirt-professional'
  | 'procedural-rigged';

export const AVATAR_MODELS: Record<
  AvatarModelChoice,
  { label: string; url?: string }
> = {
  'indian-sprite-3d': {
    label: 'Indian Advisor (From Sprite 3D)',
  },
  'male-talking-avatar': {
    label: 'Male Advisor (Lip-Sync & Expressions)',
    url: '/models/avatarsdk.glb',
  },
  'human-talking-avatar': {
    label: 'Female Advisor (Lip-Sync & Expressions)',
    url: '/models/human-talking-avatar.glb',
  },
  'dark-suit-executive': {
    label: 'Executive (Dark Suit 3D)',
    url: '/models/dark-suit-executive.glb',
  },
  'blue-shirt-professional': {
    label: 'Professional (Blue Shirt 3D)',
    url: '/models/blue-shirt-professional.glb',
  },
  'procedural-rigged': {
    label: 'Stylized Rigged Avatar',
  },
};

interface MorphTargetEntry {
  mesh: THREE.Mesh;
  index: number;
}

type MorphMap = Map<string, MorphTargetEntry[]>;

const VISEME_KEYS = [
  'viseme_aa',
  'viseme_E',
  'viseme_O',
  'viseme_I',
  'viseme_U',
  'viseme_PP',
  'viseme_FF',
  'viseme_SS',
  'viseme_DD',
  'viseme_nn',
  'viseme_RR',
  'viseme_TH',
  'viseme_CH',
  'viseme_kk',
];

interface DynamicUniforms {
  uTime: { value: number };
  uSpeak: { value: number };
  uListen: { value: number };
  uThink: { value: number };
  uLookX: { value: number };
  uLookY: { value: number };
  uMinY: { value: number };
  uHeight: { value: number };
}

function attachOrganicVertexShader(
  material: THREE.Material,
  uniforms: DynamicUniforms
) {
  const prevCompile = material.onBeforeCompile;
  material.onBeforeCompile = (shader, renderer) => {
    if (prevCompile) prevCompile(shader, renderer);
    Object.assign(shader.uniforms, uniforms);

    shader.vertexShader = shader.vertexShader.replace(
      '#include <common>',
      `#include <common>
      uniform float uTime;
      uniform float uSpeak;
      uniform float uListen;
      uniform float uThink;
      uniform float uLookX;
      uniform float uLookY;
      uniform float uMinY;
      uniform float uHeight;`
    );

    shader.vertexShader = shader.vertexShader.replace(
      '#include <begin_vertex>',
      `#include <begin_vertex>
      float hNorm = clamp((transformed.y - uMinY) / max(uHeight, 0.001), 0.0, 1.0);
      float torsoMask = smoothstep(0.42, 0.76, hNorm);
      float chestMask = smoothstep(0.52, 0.74, hNorm) * (1.0 - smoothstep(0.76, 0.90, hNorm));
      float headMask  = smoothstep(0.77, 0.95, hNorm);

      float breath = sin(uTime * 1.8) * 0.5 + 0.5;
      transformed.z += chestMask * breath * (uHeight * 0.012);
      transformed.y += torsoMask * breath * (uHeight * 0.006);

      float swayX = sin(uTime * 0.9) * 0.012 + sin(uTime * 2.3) * 0.014 * uSpeak;
      float leanZ = uListen * 0.032 + uSpeak * (0.018 + sin(uTime * 2.8) * 0.012);
      transformed.x += torsoMask * swayX * uHeight;
      transformed.z += torsoMask * leanZ * uHeight;

      float neckY = uMinY + uHeight * 0.78;
      vec3 rel = transformed - vec3(0.0, neckY, 0.0);

      float headYaw = uLookX * 0.14 + sin(uTime * 0.6) * 0.04 + uSpeak * sin(uTime * 2.1) * 0.11 + uThink * 0.18;
      float headPitch = -uLookY * 0.07 + uListen * (0.06 + sin(uTime * 2.6) * 0.035) + uSpeak * sin(uTime * 4.4) * 0.075 - uThink * 0.09;
      float headRoll = sin(uTime * 0.75) * 0.025 + uListen * 0.05 + uSpeak * sin(uTime * 2.7) * 0.055 - uThink * 0.06;

      float cy = cos(headYaw * headMask); float sy = sin(headYaw * headMask);
      rel.xz = mat2(cy, -sy, sy, cy) * rel.xz;
      float cx = cos(headPitch * headMask); float sx = sin(headPitch * headMask);
      rel.yz = mat2(cx, -sx, sx, cx) * rel.yz;
      float cz = cos(headRoll * headMask); float sz = sin(headRoll * headMask);
      rel.xy = mat2(cz, -sz, sz, cz) * rel.xy;

      transformed = rel + vec3(0.0, neckY, 0.0);`
    );
  };
  material.needsUpdate = true;
}

export function createGlbAdvisorAvatar(
  scene: THREE.Scene,
  modelUrl: string,
  onLoaded?: () => void,
  onError?: (err: string) => void
): AvatarController {
  const root = new THREE.Group();
  root.position.set(0, -1.05, 0);
  scene.add(root);

  // Foreground desk + reactive voice equalizer bars
  const deskMat = new THREE.MeshStandardMaterial({
    color: 0x161b22,
    roughness: 0.35,
    metalness: 0.25,
  });
  const desk = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.08, 0.75), deskMat);
  desk.position.set(0, 0.42, 0.48);
  desk.receiveShadow = true;
  root.add(desk);

  const accentMat = new THREE.MeshStandardMaterial({
    color: 0x10b981,
    emissive: 0x059669,
    emissiveIntensity: 0.5,
    roughness: 0.3,
  });
  const deskTrim = new THREE.Mesh(
    new THREE.BoxGeometry(2.6, 0.014, 0.022),
    accentMat
  );
  deskTrim.position.set(0, 0.455, 0.855);
  root.add(deskTrim);

  const eqBars: THREE.Mesh[] = [];
  const eqCount = 15;
  for (let i = 0; i < eqCount; i++) {
    const bar = new THREE.Mesh(
      new THREE.BoxGeometry(0.026, 0.03, 0.026),
      accentMat
    );
    const offset = (i - (eqCount - 1) / 2) * 0.052;
    bar.position.set(offset, 0.475, 0.64);
    root.add(bar);
    eqBars.push(bar);
  }

  const modelPivot = new THREE.Group();
  root.add(modelPivot);

  let mixer: THREE.AnimationMixer | null = null;
  let hasMorphTargets = false;
  const morphs: MorphMap = new Map();

  // Skeleton bone references (for rigged human GLBs)
  let spineBone: THREE.Object3D | null = null;
  let neckBone: THREE.Object3D | null = null;
  let headBone: THREE.Object3D | null = null;
  let leftEyeBone: THREE.Object3D | null = null;
  let rightEyeBone: THREE.Object3D | null = null;
  let leftArmBone: THREE.Object3D | null = null;
  let rightArmBone: THREE.Object3D | null = null;
  let leftForeArmBone: THREE.Object3D | null = null;
  let rightForeArmBone: THREE.Object3D | null = null;
  let jawBone: THREE.Object3D | null = null;

  const restRot = new Map<THREE.Object3D, THREE.Euler>();

  interface ArmCalibration {
    axis: 'x' | 'y' | 'z';
    sign: 1 | -1;
  }
  let leftArmDown: ArmCalibration = { axis: 'z', sign: -1 };
  let rightArmDown: ArmCalibration = { axis: 'z', sign: 1 };

  const calibrateLowerAxis = (
    arm: THREE.Object3D,
    child: THREE.Object3D
  ): ArmCalibration => {
    const rest = arm.rotation.clone();
    const p = new THREE.Vector3();
    arm.updateMatrixWorld(true);
    child.getWorldPosition(p);
    const baseY = p.y;

    let bestAxis: 'x' | 'y' | 'z' = 'z';
    let bestSign: 1 | -1 = 1;
    let lowestY = baseY;

    for (const axis of ['x', 'y', 'z'] as const) {
      for (const sign of [1, -1] as const) {
        arm.rotation.copy(rest);
        arm.rotation[axis] = rest[axis] + sign * 0.7;
        arm.updateMatrixWorld(true);
        child.getWorldPosition(p);
        if (p.y < lowestY) {
          lowestY = p.y;
          bestAxis = axis;
          bestSign = sign;
        }
      }
    }
    arm.rotation.copy(rest);
    arm.updateMatrixWorld(true);
    return { axis: bestAxis, sign: bestSign };
  };

  const shaderUniforms: DynamicUniforms = {
    uTime: { value: 0 },
    uSpeak: { value: 0 },
    uListen: { value: 0 },
    uThink: { value: 0 },
    uLookX: { value: 0 },
    uLookY: { value: 0 },
    uMinY: { value: 0 },
    uHeight: { value: 1 },
  };

  let currentState: AvatarState = 'idle';
  let speechPulse = 0;
  let activeVisemeIndex = 0;
  let visemeTimer = 0;
  let pointerX = 0;
  let pointerY = 0;
  let nextBlinkAt = 2.0;
  let blinkProgress = 0;
  let isBlinking = false;
  let disposed = false;

  const setMorph = (name: string, target: number, lerpSpeed: number, dt: number) => {
    const entries = morphs.get(name);
    if (!entries) return;
    for (const { mesh, index } of entries) {
      if (mesh.morphTargetInfluences) {
        mesh.morphTargetInfluences[index] = THREE.MathUtils.lerp(
          mesh.morphTargetInfluences[index],
          target,
          Math.min(1, dt * lerpSpeed)
        );
      }
    }
  };

  const loader = new GLTFLoader();
  loader.load(
    modelUrl,
    (gltf) => {
      if (disposed) return;

      const model = gltf.scene;

      const box = new THREE.Box3().setFromObject(model);
      const size = new THREE.Vector3();
      box.getSize(size);

      const targetHeight = 1.78;
      const scale = size.y > 0 ? targetHeight / size.y : 1;
      model.scale.setScalar(scale);

      const scaledBox = new THREE.Box3().setFromObject(model);
      const scaledCenter = new THREE.Vector3();
      scaledBox.getCenter(scaledCenter);

      model.position.x -= scaledCenter.x;
      model.position.z -= scaledCenter.z + 0.06;
      model.position.y -= scaledBox.min.y;

      let localMinY = Infinity;
      let localMaxY = -Infinity;

      model.traverse((obj) => {
        if (obj instanceof THREE.Mesh) {
          obj.castShadow = true;
          obj.receiveShadow = true;

          if (obj.geometry) {
            obj.geometry.computeBoundingBox();
            const bb = obj.geometry.boundingBox;
            if (bb) {
              localMinY = Math.min(localMinY, bb.min.y);
              localMaxY = Math.max(localMaxY, bb.max.y);
            }
          }

          if (obj.morphTargetDictionary && obj.morphTargetInfluences) {
            for (const [key, idx] of Object.entries(obj.morphTargetDictionary)) {
              hasMorphTargets = true;
              const list = morphs.get(key) ?? [];
              list.push({ mesh: obj, index: idx });
              morphs.set(key, list);
            }
          }
        }

        const n = obj.name.toLowerCase();
        if (!spineBone && (n === 'spine2' || n === 'spine1' || n === 'spine' || n.includes('mixamorigspine1'))) {
          spineBone = obj;
        } else if (!neckBone && (n === 'neck' || n.includes('mixamorigneck'))) {
          neckBone = obj;
        } else if (!headBone && (n === 'head' || n.includes('mixamorighead'))) {
          headBone = obj;
        } else if (!leftEyeBone && (n === 'lefteye' || n.includes('eye_l'))) {
          leftEyeBone = obj;
        } else if (!rightEyeBone && (n === 'righteye' || n.includes('eye_r'))) {
          rightEyeBone = obj;
        } else if (!leftArmBone && (n === 'leftarm' || n === 'upperarm_l' || n.includes('mixamorigleftarm'))) {
          leftArmBone = obj;
        } else if (!rightArmBone && (n === 'rightarm' || n === 'upperarm_r' || n.includes('mixamorigrightarm'))) {
          rightArmBone = obj;
        } else if (!leftForeArmBone && (n === 'leftforearm' || n === 'lowerarm_l' || n.includes('mixamorigleftforearm'))) {
          leftForeArmBone = obj;
        } else if (!rightForeArmBone && (n === 'rightforearm' || n === 'lowerarm_r' || n.includes('mixamorigrightforearm'))) {
          rightForeArmBone = obj;
        } else if (!jawBone && n.includes('jaw')) {
          jawBone = obj;
        }
      });

      // Record rest rotations of bones so we add offsets cleanly
      [
        spineBone,
        neckBone,
        headBone,
        leftEyeBone,
        rightEyeBone,
        leftArmBone,
        rightArmBone,
        leftForeArmBone,
        rightForeArmBone,
        jawBone,
      ].forEach((b) => {
        if (b) restRot.set(b, b.rotation.clone());
      });

      // Only apply organic vertex shader to unrigged static GLB meshes
      if (!headBone && !hasMorphTargets) {
        if (Number.isFinite(localMinY) && Number.isFinite(localMaxY)) {
          shaderUniforms.uMinY.value = localMinY;
          shaderUniforms.uHeight.value = Math.max(0.01, localMaxY - localMinY);
        }
        const patched = new Set<THREE.Material>();
        model.traverse((obj) => {
          if (obj instanceof THREE.Mesh) {
            const mats = Array.isArray(obj.material)
              ? obj.material
              : [obj.material];
            for (const mat of mats) {
              if (mat && !patched.has(mat)) {
                patched.add(mat);
                attachOrganicVertexShader(mat, shaderUniforms);
              }
            }
          }
        });
      }

      modelPivot.add(model);
      model.updateMatrixWorld(true);

      if (leftArmBone && leftForeArmBone) {
        leftArmDown = calibrateLowerAxis(leftArmBone, leftForeArmBone);
      }
      if (rightArmBone && rightForeArmBone) {
        rightArmDown = calibrateLowerAxis(rightArmBone, rightForeArmBone);
      }

      if (gltf.animations && gltf.animations.length > 0) {
        mixer = new THREE.AnimationMixer(model);
        const action = mixer.clipAction(gltf.animations[0]);
        action.play();
      }

      onLoaded?.();
    },
    undefined,
    (err) => {
      if (disposed) return;
      onError?.(err instanceof Error ? err.message : 'Failed to load 3D model');
    }
  );

  const setState = (state: AvatarState) => {
    currentState = state;
    if (state !== 'speaking') {
      speechPulse = 0;
    }
  };

  const pulseSpeech = (intensity = 0.85) => {
    speechPulse = Math.max(speechPulse, Math.min(1, intensity));
    activeVisemeIndex = (activeVisemeIndex + 1 + Math.floor(Math.random() * 3)) % VISEME_KEYS.length;
    visemeTimer = 0.14;
  };

  const setPointerLook = (nx: number, ny: number) => {
    pointerX = Math.max(-1, Math.min(1, nx));
    pointerY = Math.max(-1, Math.min(1, ny));
  };

  const update = (delta: number, elapsed: number) => {
    const dt = Math.min(delta, 0.05);
    mixer?.update(dt);

    // 1. Eye Blinking (real ARKit eyeBlinkLeft / eyeBlinkRight)
    if (!isBlinking && elapsed >= nextBlinkAt) {
      isBlinking = true;
      blinkProgress = 0;
      nextBlinkAt = elapsed + 2.2 + Math.random() * 3.4;
    }
    let blinkWeight = 0;
    if (isBlinking) {
      blinkProgress += dt * 7.5;
      if (blinkProgress >= 1) {
        isBlinking = false;
      } else {
        blinkWeight = Math.sin(blinkProgress * Math.PI);
      }
    }
    setMorph('eyeBlinkLeft', blinkWeight, 35, dt);
    setMorph('eyeBlinkRight', blinkWeight, 35, dt);

    // 2. Facial Expressions (smile, eyebrows, squinting)
    const smileTarget =
      currentState === 'idle'
        ? 0.22
        : currentState === 'listening'
          ? 0.28
          : currentState === 'speaking'
            ? 0.18 + Math.max(0, Math.sin(elapsed * 2.2)) * 0.15
            : 0.05;
    setMorph('mouthSmileLeft', smileTarget, 6, dt);
    setMorph('mouthSmileRight', smileTarget, 6, dt);

    const browUpTarget =
      currentState === 'speaking'
        ? 0.15 + Math.abs(Math.sin(elapsed * 3.1)) * 0.28
        : currentState === 'listening'
          ? 0.22
          : 0.04;
    setMorph('browInnerUp', browUpTarget, 7, dt);

    const browDownTarget = currentState === 'thinking' ? 0.35 : 0;
    setMorph('browDownLeft', browDownTarget, 6, dt);
    setMorph('browDownRight', browDownTarget, 6, dt);

    // 3. Natural conversational Viseme Lip-Sync (keep mouth opening subtle, never wide open)
    if (currentState === 'speaking') {
      speechPulse = Math.max(0, speechPulse - dt * 3.8);
      visemeTimer -= dt;
      if (visemeTimer <= 0) {
        activeVisemeIndex =
          (activeVisemeIndex + 1 + Math.floor(Math.random() * 2)) %
          VISEME_KEYS.length;
        visemeTimer = 0.085 + Math.random() * 0.065;
      }

      const wave = 0.5 + 0.5 * Math.sin(elapsed * 13.0);
      const energy = Math.min(0.36, 0.14 + wave * 0.14 + speechPulse * 0.08);
      const activeKey = VISEME_KEYS[activeVisemeIndex];

      for (const vKey of VISEME_KEYS) {
        setMorph(vKey, vKey === activeKey ? energy : 0, 22, dt);
      }
      // Do not stack jawOpen on top of visemes; only use a tiny fallback if model lacks visemes
      const hasVisemes = morphs.has('viseme_aa');
      setMorph('jawOpen', hasVisemes ? 0.03 * wave : energy * 0.45, 20, dt);
      setMorph('mouthClose', (1 - wave) * 0.12, 18, dt);
    } else {
      for (const vKey of VISEME_KEYS) {
        setMorph(vKey, 0, 16, dt);
      }
      setMorph('jawOpen', 0, 16, dt);
      setMorph('mouthClose', 0, 16, dt);
    }

    // 4. Rigged Skeleton Bone Animations (Spine, Neck, Head, Eyes, Arms)
    if (spineBone && restRot.has(spineBone)) {
      const r = restRot.get(spineBone)!;
      const breathX = Math.sin(elapsed * 1.7) * 0.015;
      const leanX = currentState === 'listening' ? 0.04 : 0;
      const swayY = currentState === 'speaking' ? Math.sin(elapsed * 1.6) * 0.04 : 0;
      spineBone.rotation.x = THREE.MathUtils.lerp(spineBone.rotation.x, r.x + breathX + leanX, dt * 5);
      spineBone.rotation.y = THREE.MathUtils.lerp(spineBone.rotation.y, r.y + swayY, dt * 5);
    }

    if (headBone && restRot.has(headBone)) {
      const r = restRot.get(headBone)!;
      let hYaw = pointerX * 0.18 + Math.sin(elapsed * 0.55) * 0.04;
      let hPitch = -pointerY * 0.09 + Math.sin(elapsed * 0.8) * 0.02;
      let hRoll = Math.sin(elapsed * 0.65) * 0.02;

      if (currentState === 'listening') {
        hPitch += 0.05 + Math.sin(elapsed * 2.4) * 0.03;
        hRoll += 0.04;
      } else if (currentState === 'thinking') {
        hYaw += 0.16;
        hPitch -= 0.08;
        hRoll -= 0.06;
      } else if (currentState === 'speaking') {
        hYaw += Math.sin(elapsed * 2.0) * 0.1;
        hPitch += Math.sin(elapsed * 3.8) * 0.06;
        hRoll += Math.sin(elapsed * 2.5) * 0.045;
      }

      headBone.rotation.y = THREE.MathUtils.lerp(headBone.rotation.y, r.y + hYaw, dt * 6);
      headBone.rotation.x = THREE.MathUtils.lerp(headBone.rotation.x, r.x + hPitch, dt * 6);
      headBone.rotation.z = THREE.MathUtils.lerp(headBone.rotation.z, r.z + hRoll, dt * 6);
    }

    if (neckBone && restRot.has(neckBone)) {
      const r = restRot.get(neckBone)!;
      neckBone.rotation.y = THREE.MathUtils.lerp(neckBone.rotation.y, r.y + pointerX * 0.08, dt * 5);
    }

    if (leftEyeBone && restRot.has(leftEyeBone)) {
      const r = restRot.get(leftEyeBone)!;
      leftEyeBone.rotation.y = THREE.MathUtils.lerp(leftEyeBone.rotation.y, r.y + pointerX * 0.14, dt * 10);
      leftEyeBone.rotation.x = THREE.MathUtils.lerp(leftEyeBone.rotation.x, r.x - pointerY * 0.1, dt * 10);
    }
    if (rightEyeBone && restRot.has(rightEyeBone)) {
      const r = restRot.get(rightEyeBone)!;
      rightEyeBone.rotation.y = THREE.MathUtils.lerp(rightEyeBone.rotation.y, r.y + pointerX * 0.14, dt * 10);
      rightEyeBone.rotation.x = THREE.MathUtils.lerp(rightEyeBone.rotation.x, r.x - pointerY * 0.1, dt * 10);
    }

    // Lower arms from A/T-pose into relaxed conversational posture + speaking gestures
    if (leftArmBone && restRot.has(leftArmBone)) {
      const r = restRot.get(leftArmBone)!;
      const gesture = currentState === 'speaking' ? Math.sin(elapsed * 2.3) * 0.08 : 0;
      const targetAngle = r[leftArmDown.axis] + leftArmDown.sign * 1.18 + gesture;
      leftArmBone.rotation[leftArmDown.axis] = THREE.MathUtils.lerp(
        leftArmBone.rotation[leftArmDown.axis],
        targetAngle,
        dt * 6
      );
    }
    if (rightArmBone && restRot.has(rightArmBone)) {
      const r = restRot.get(rightArmBone)!;
      const gesture = currentState === 'speaking' ? Math.cos(elapsed * 2.1) * 0.08 : 0;
      const targetAngle = r[rightArmDown.axis] + rightArmDown.sign * 1.18 + gesture;
      rightArmBone.rotation[rightArmDown.axis] = THREE.MathUtils.lerp(
        rightArmBone.rotation[rightArmDown.axis],
        targetAngle,
        dt * 6
      );
    }
    if (leftForeArmBone && restRot.has(leftForeArmBone)) {
      const r = restRot.get(leftForeArmBone)!;
      const gesture = currentState === 'speaking' ? Math.sin(elapsed * 3.0) * 0.14 : 0;
      leftForeArmBone.rotation.x = THREE.MathUtils.lerp(leftForeArmBone.rotation.x, r.x - 0.55 + gesture, dt * 5);
    }
    if (rightForeArmBone && restRot.has(rightForeArmBone)) {
      const r = restRot.get(rightForeArmBone)!;
      const gesture = currentState === 'speaking' ? Math.cos(elapsed * 2.8) * 0.16 : 0;
      rightForeArmBone.rotation.x = THREE.MathUtils.lerp(rightForeArmBone.rotation.x, r.x - 0.55 + gesture, dt * 5);
    }

    // 5. Fallback organic vertex shader uniforms (for unrigged GLBs)
    shaderUniforms.uTime.value = elapsed;
    shaderUniforms.uLookX.value = THREE.MathUtils.lerp(shaderUniforms.uLookX.value, pointerX, dt * 6);
    shaderUniforms.uLookY.value = THREE.MathUtils.lerp(shaderUniforms.uLookY.value, pointerY, dt * 6);
    shaderUniforms.uSpeak.value = THREE.MathUtils.lerp(shaderUniforms.uSpeak.value, currentState === 'speaking' ? 1 : 0, dt * 6);
    shaderUniforms.uListen.value = THREE.MathUtils.lerp(shaderUniforms.uListen.value, currentState === 'listening' ? 1 : 0, dt * 6);
    shaderUniforms.uThink.value = THREE.MathUtils.lerp(shaderUniforms.uThink.value, currentState === 'thinking' ? 1 : 0, dt * 5);

    // 6. Desk equalizer & accent glow
    const talkEnergy =
      currentState === 'speaking'
        ? 0.35 + 0.35 * Math.abs(Math.sin(elapsed * 10.5)) + speechPulse * 0.55
        : currentState === 'listening'
          ? 0.25 + 0.15 * Math.sin(elapsed * 5)
          : 0.08;

    if (currentState === 'listening') {
      accentMat.color.setHex(0xef4444);
      accentMat.emissive.setHex(0xdc2626);
    } else if (currentState === 'thinking') {
      accentMat.color.setHex(0xf59e0b);
      accentMat.emissive.setHex(0xd97706);
    } else {
      accentMat.color.setHex(0x10b981);
      accentMat.emissive.setHex(0x059669);
    }
    accentMat.emissiveIntensity = 0.4 + talkEnergy * 0.9;

    eqBars.forEach((bar, i) => {
      const centerDist = 1 - Math.abs(i - (eqCount - 1) / 2) / (eqCount / 2);
      const wave =
        currentState === 'speaking'
          ? Math.abs(Math.sin(elapsed * 9.5 + i * 0.7)) * (0.6 + speechPulse)
          : currentState === 'listening'
            ? Math.abs(Math.sin(elapsed * 4.5 + i * 0.5)) * 0.45
            : currentState === 'thinking'
              ? Math.abs(Math.sin(elapsed * 3.0 + i * 0.6)) * 0.35
              : 0.12;
      const targetScaleY = 0.35 + wave * (1.2 + centerDist * 1.8);
      bar.scale.y = THREE.MathUtils.lerp(bar.scale.y, targetScaleY, dt * 16);
      bar.position.y = 0.465 + bar.scale.y * 0.015;
    });

    if (jawBone) {
      jawBone.rotation.x = THREE.MathUtils.lerp(
        jawBone.rotation.x,
        currentState === 'speaking' ? talkEnergy * 0.22 : 0,
        dt * 18
      );
    }
  };

  const dispose = () => {
    disposed = true;
    mixer?.stopAllAction();
    root.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry.dispose();
        if (Array.isArray(obj.material)) {
          obj.material.forEach((m) => m.dispose());
        } else {
          obj.material?.dispose();
        }
      }
    });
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
