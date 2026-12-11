'use client';
import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { AvatarController, AvatarState, createAdvisorAvatar } from '@/scene/avatar/AdvisorAvatar';
import {
  AVATAR_MODELS,
  AvatarModelChoice,
  createGlbAdvisorAvatar,
} from '@/scene/avatar/GlbAdvisorAvatar';
import { createSpriteCharacterAvatar } from '@/scene/avatar/SpriteCharacterAvatar';

interface AvatarCanvasProps {
  avatarState: AvatarState;
  speechPulseCounter: number;
  modelChoice: AvatarModelChoice;
}

export const AvatarCanvas: React.FC<AvatarCanvasProps> = ({
  avatarState,
  speechPulseCounter,
  modelChoice,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const controllerRef = useRef<AvatarController | null>(null);
  const avatarStateRef = useRef<AvatarState>(avatarState);
  avatarStateRef.current = avatarState;
  const [isLoadingModel, setIsLoadingModel] = useState(false);
  const [modelError, setModelError] = useState<string | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    sceneRef.current = scene;
    scene.background = new THREE.Color(0x0b1220);
    scene.fog = new THREE.FogExp2(0x0b1220, 0.14);

    const camera = new THREE.PerspectiveCamera(
      34,
      container.clientWidth / Math.max(1, container.clientHeight),
      0.1,
      50
    );
    camera.position.set(0, 0.54, 1.88);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(Math.max(320, container.clientWidth), Math.max(320, container.clientHeight));
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0.48, 0);
    controls.enableDamping = true;
    controls.dampingFactor = 0.06;
    controls.minDistance = 1.3;
    controls.maxDistance = 3.6;
    controls.minPolarAngle = Math.PI * 0.32;
    controls.maxPolarAngle = Math.PI * 0.56;
    controls.minAzimuthAngle = -Math.PI * 0.28;
    controls.maxAzimuthAngle = Math.PI * 0.28;
    controls.update();

    // Studio Lighting
    const hemiLight = new THREE.HemisphereLight(0xdbeafe, 0x0f172a, 0.75);
    scene.add(hemiLight);

    const keyLight = new THREE.DirectionalLight(0xfff7ed, 1.9);
    keyLight.position.set(1.6, 2.4, 2.2);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(1024, 1024);
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight(0x93c5fd, 0.75);
    fillLight.position.set(-1.8, 1.2, 1.6);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight(0x10b981, 0.9);
    rimLight.position.set(0, 1.8, -2.0);
    scene.add(rimLight);

    // Subtle office backdrop wall + soft floor
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(14, 14),
      new THREE.MeshStandardMaterial({ color: 0x090f1a, roughness: 0.85 })
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -1.05;
    floor.receiveShadow = true;
    scene.add(floor);

    const backWall = new THREE.Mesh(
      new THREE.PlaneGeometry(12, 8),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.9 })
    );
    backWall.position.set(0, 1.4, -1.6);
    scene.add(backWall);

    // Subtle glowing financial chart backdrop bars (decorative 3D office art)
    const barMat = new THREE.MeshStandardMaterial({
      color: 0x10b981,
      emissive: 0x047857,
      emissiveIntensity: 0.35,
      roughness: 0.4,
    });
    const barHeights = [0.22, 0.35, 0.28, 0.48, 0.62, 0.56, 0.78];
    const barsGroup = new THREE.Group();
    barsGroup.position.set(0.95, 0.35, -1.45);
    const bgBars: THREE.Mesh[] = [];
    barHeights.forEach((h, idx) => {
      const bar = new THREE.Mesh(new THREE.BoxGeometry(0.06, h, 0.03), barMat);
      bar.position.set(idx * 0.095, h / 2, 0);
      barsGroup.add(bar);
      bgBars.push(bar);
    });
    scene.add(barsGroup);

    const handlePointerMove = (e: PointerEvent) => {
      const rect = container.getBoundingClientRect();
      const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      const ny = -(((e.clientY - rect.top) / rect.height) * 2 - 1);
      controllerRef.current?.setPointerLook(nx, ny);
    };
    container.addEventListener('pointermove', handlePointerMove);

    const handleResize = () => {
      if (!container) return;
      const w = Math.max(320, container.clientWidth);
      const h = Math.max(320, container.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    };
    const resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(container);

    const clock = new THREE.Clock();
    let frameId = 0;

    const animate = () => {
      frameId = requestAnimationFrame(animate);
      const delta = clock.getDelta();
      const elapsed = clock.elapsedTime;
      controllerRef.current?.update(delta, elapsed);

      // Subtle living studio motion: background chart bars & rim light pulse
      const st = avatarStateRef.current;
      rimLight.intensity =
        st === 'speaking'
          ? 1.15 + Math.sin(elapsed * 6) * 0.35
          : st === 'listening'
            ? 1.1
            : 0.85;
      bgBars.forEach((bar, idx) => {
        const pulse = 1 + Math.sin(elapsed * 1.4 + idx * 0.65) * 0.1;
        bar.scale.y = pulse;
      });

      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(frameId);
      resizeObserver.disconnect();
      container.removeEventListener('pointermove', handlePointerMove);
      controls.dispose();
      controllerRef.current?.dispose();
      controllerRef.current = null;
      sceneRef.current = null;
      barMat.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  // Swap 3D avatar model cleanly when modelChoice changes
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return;

    controllerRef.current?.dispose();
    controllerRef.current = null;
    setModelError(null);

    const spec = AVATAR_MODELS[modelChoice];
    if (spec.url) {
      setIsLoadingModel(true);
      controllerRef.current = createGlbAdvisorAvatar(
        scene,
        spec.url,
        () => setIsLoadingModel(false),
        (err) => {
          setIsLoadingModel(false);
          setModelError(err);
        }
      );
    } else if (modelChoice === 'indian-sprite-3d') {
      setIsLoadingModel(false);
      controllerRef.current = createSpriteCharacterAvatar(scene);
    } else {
      setIsLoadingModel(false);
      controllerRef.current = createAdvisorAvatar(scene);
    }

    controllerRef.current.setState(avatarState);

    return () => {
      controllerRef.current?.dispose();
      controllerRef.current = null;
    };
  }, [modelChoice]);

  useEffect(() => {
    controllerRef.current?.setState(avatarState);
  }, [avatarState]);

  useEffect(() => {
    if (speechPulseCounter > 0) {
      controllerRef.current?.pulseSpeech(0.9);
    }
  }, [speechPulseCounter]);

  return (
    <div
      ref={containerRef}
      className="relative w-full h-full min-h-[420px] cursor-grab active:cursor-grabbing"
      title="Drag to orbit, scroll to zoom"
    >
      {isLoadingModel && (
        <div className="absolute inset-0 z-10 flex items-center justify-center bg-slate-950/75 text-white text-xs font-medium pointer-events-none">
          Loading 3D Advisor Model...
        </div>
      )}
      {modelError && (
        <div className="absolute inset-0 z-10 flex items-center justify-center bg-rose-950/80 text-rose-200 text-xs font-medium px-4 text-center">
          {modelError}
        </div>
      )}
    </div>
  );
};

