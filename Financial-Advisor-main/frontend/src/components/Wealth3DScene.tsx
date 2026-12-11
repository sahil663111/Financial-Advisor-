'use client';

import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { formatINR } from '@/lib/utils';

export interface Wealth3DItem {
  name: string;
  category: string;
  amount: number;
  kind: 'ASSET' | 'LIABILITY';
  color?: string;
}

export interface Glide3DPoint {
  age: number;
  equity_pct: number;
  debt_pct: number;
  gold_pct: number;
  risk_score: number;
}

interface Wealth3DSceneProps {
  mode: 'wealth' | 'glide_path';
  items: Wealth3DItem[];
  glideCurve: Glide3DPoint[];
  currentAge: number;
  autoRotate?: boolean;
}

interface HoveredMeta {
  title: string;
  subtitle: string;
  valueText: string;
  x: number;
  y: number;
}

export default function Wealth3DScene({
  mode,
  items,
  glideCurve,
  currentAge,
  autoRotate = true,
}: Wealth3DSceneProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<HoveredMeta | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 420;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#030712');
    scene.fog = new THREE.FogExp2('#030712', 0.032);

    const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 150);
    let radius = 14;
    let theta = 0.65;
    let phi = 1.05;

    const updateCamera = () => {
      camera.position.x = radius * Math.sin(phi) * Math.cos(theta);
      camera.position.y = Math.max(2.2, radius * Math.cos(phi));
      camera.position.z = radius * Math.sin(phi) * Math.sin(theta);
      camera.lookAt(0, 1.5, 0);
    };
    updateCamera();

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    // Lighting
    const ambient = new THREE.AmbientLight(0xc7d2fe, 0.75);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.4);
    keyLight.position.set(10, 16, 12);
    scene.add(keyLight);

    const rimLight = new THREE.PointLight(0x6366f1, 2.2, 35);
    rimLight.position.set(-8, 6, -8);
    scene.add(rimLight);

    const accentLight = new THREE.PointLight(0x10b981, 1.5, 30);
    accentLight.position.set(8, 5, 8);
    scene.add(accentLight);

    // Subtle Grid Floor
    const grid = new THREE.GridHelper(24, 24, 0x4f46e5, 0x1e293b);
    grid.position.y = 0;
    scene.add(grid);

    // Starfield particles
    const starGeo = new THREE.BufferGeometry();
    const starCount = 260;
    const starPositions = new Float32Array(starCount * 3);
    for (let i = 0; i < starCount; i++) {
      starPositions[i * 3] = (Math.random() - 0.5) * 45;
      starPositions[i * 3 + 1] = Math.random() * 20 + 1;
      starPositions[i * 3 + 2] = (Math.random() - 0.5) * 45;
    }
    starGeo.setAttribute('position', new THREE.BufferAttribute(starPositions, 3));
    const starMat = new THREE.PointsMaterial({ color: 0x818cf8, size: 0.08, transparent: true, opacity: 0.7 });
    const stars = new THREE.Points(starGeo, starMat);
    scene.add(stars);

    // Interactive Meshes Group
    const group = new THREE.Group();
    scene.add(group);
    const interactiveMeshes: THREE.Mesh[] = [];
    const disposables: { dispose: () => void }[] = [starGeo, starMat];

    if (mode === 'wealth') {
      const safeItems = items.length
        ? items
        : [{ name: 'Portfolio', category: 'ASSETS', amount: 100000, kind: 'ASSET' as const, color: '#6366f1' }];

      const maxAmt = Math.max(...safeItems.map((i) => Math.max(i.amount, 1)), 1);
      const count = safeItems.length;
      const ringRadius = Math.max(3.6, Math.min(6.2, count * 0.65));

      // Orbit ring base
      const ringGeo = new THREE.RingGeometry(ringRadius - 0.06, ringRadius + 0.06, 72);
      const ringMat = new THREE.MeshBasicMaterial({ color: 0x4f46e5, side: THREE.DoubleSide, transparent: true, opacity: 0.45 });
      const ring = new THREE.Mesh(ringGeo, ringMat);
      ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.02;
      group.add(ring);
      disposables.push(ringGeo, ringMat);

      safeItems.forEach((item, idx) => {
        const angle = (idx / count) * Math.PI * 2;
        const normH = Math.max(0.6, (item.amount / maxAmt) * 6.0);
        const geo = new THREE.CylinderGeometry(0.45, 0.55, normH, 24);
        const colHex = item.color || (item.kind === 'LIABILITY' ? '#ef4444' : '#6366f1');
        const mat = new THREE.MeshStandardMaterial({
          color: colHex,
          emissive: colHex,
          emissiveIntensity: 0.18,
          roughness: 0.25,
          metalness: 0.55,
        });
        const mesh = new THREE.Mesh(geo, mat);
        mesh.position.set(
          Math.cos(angle) * ringRadius,
          normH / 2,
          Math.sin(angle) * ringRadius
        );
        mesh.userData = {
          baseColor: colHex,
          title: item.name,
          subtitle: `${item.kind} · ${item.category.replace(/_/g, ' ')}`,
          valueText: formatINR(item.amount, true),
        };
        group.add(mesh);
        interactiveMeshes.push(mesh);
        disposables.push(geo, mat);
      });

      // Central Net Worth Core Sphere
      const netVal = safeItems.reduce((acc, i) => acc + (i.kind === 'ASSET' ? i.amount : -i.amount), 0);
      const coreGeo = new THREE.IcosahedronGeometry(1.15, 1);
      const coreColor = netVal >= 0 ? '#10b981' : '#ef4444';
      const coreMat = new THREE.MeshStandardMaterial({
        color: coreColor,
        emissive: coreColor,
        emissiveIntensity: 0.35,
        wireframe: true,
      });
      const core = new THREE.Mesh(coreGeo, coreMat);
      core.position.set(0, 2.2, 0);
      core.userData = {
        baseColor: coreColor,
        title: 'Net Worth Core',
        subtitle: 'Assets minus Liabilities',
        valueText: formatINR(netVal, true),
      };
      group.add(core);
      interactiveMeshes.push(core);
      disposables.push(coreGeo, coreMat);
    } else {
      // 3D Age-Risk Glide Path Landscape
      const pts = glideCurve.length ? glideCurve : [];
      const spacing = 1.15;
      const startX = -((pts.length - 1) * spacing) / 2;

      pts.forEach((pt, idx) => {
        const x = startX + idx * spacing;
        const isCurrent = Math.abs(pt.age - currentAge) <= 2;

        // Equity Bar (back row z = -1.2)
        const eqH = Math.max(0.3, (pt.equity_pct / 100) * 5.2);
        const eqGeo = new THREE.BoxGeometry(0.65, eqH, 0.65);
        const eqCol = isCurrent ? '#f59e0b' : '#6366f1';
        const eqMat = new THREE.MeshStandardMaterial({
          color: eqCol,
          emissive: eqCol,
          emissiveIntensity: isCurrent ? 0.55 : 0.18,
          roughness: 0.25,
          metalness: 0.45,
        });
        const eqMesh = new THREE.Mesh(eqGeo, eqMat);
        eqMesh.position.set(x, eqH / 2, -1.1);
        eqMesh.userData = {
          baseColor: eqCol,
          title: `Age ${pt.age} — Equity Target`,
          subtitle: `Risk Score ${pt.risk_score}/100${isCurrent ? ' (Current Age)' : ''}`,
          valueText: `${pt.equity_pct}% Equity`,
        };
        group.add(eqMesh);
        interactiveMeshes.push(eqMesh);
        disposables.push(eqGeo, eqMat);

        // Debt Bar (front row z = 1.1)
        const dbH = Math.max(0.3, (pt.debt_pct / 100) * 5.2);
        const dbGeo = new THREE.BoxGeometry(0.65, dbH, 0.65);
        const dbCol = isCurrent ? '#34d399' : '#10b981';
        const dbMat = new THREE.MeshStandardMaterial({
          color: dbCol,
          emissive: dbCol,
          emissiveIntensity: isCurrent ? 0.45 : 0.15,
          roughness: 0.3,
          metalness: 0.4,
        });
        const dbMesh = new THREE.Mesh(dbGeo, dbMat);
        dbMesh.position.set(x, dbH / 2, 1.1);
        dbMesh.userData = {
          baseColor: dbCol,
          title: `Age ${pt.age} — Fixed Income`,
          subtitle: `Capital safety allocation`,
          valueText: `${pt.debt_pct}% Debt / FD`,
        };
        group.add(dbMesh);
        interactiveMeshes.push(dbMesh);
        disposables.push(dbGeo, dbMat);
      });
    }

    // Orbit Drag + Raycasting Hover
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2(-99, -99);
    let isDragging = false;
    let prevX = 0;
    let prevY = 0;
    let activeMesh: THREE.Mesh | null = null;

    const onPointerDown = (e: PointerEvent) => {
      isDragging = true;
      prevX = e.clientX;
      prevY = e.clientY;
    };

    const onPointerMove = (e: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      if (isDragging) {
        const dx = e.clientX - prevX;
        const dy = e.clientY - prevY;
        prevX = e.clientX;
        prevY = e.clientY;
        theta += dx * 0.008;
        phi = Math.max(0.35, Math.min(1.42, phi - dy * 0.008));
        updateCamera();
      }

      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(interactiveMeshes, false);

      if (activeMesh && (!hits.length || hits[0].object !== activeMesh)) {
        const mat = activeMesh.material as THREE.MeshStandardMaterial;
        mat.emissiveIntensity = 0.18;
        activeMesh = null;
      }

      if (hits.length > 0) {
        const hitMesh = hits[0].object as THREE.Mesh;
        activeMesh = hitMesh;
        (hitMesh.material as THREE.MeshStandardMaterial).emissiveIntensity = 0.65;
        const d = hitMesh.userData;
        setHovered({
          title: d.title,
          subtitle: d.subtitle,
          valueText: d.valueText,
          x: e.clientX - rect.left,
          y: e.clientY - rect.top,
        });
        renderer.domElement.style.cursor = 'pointer';
      } else {
        setHovered(null);
        renderer.domElement.style.cursor = isDragging ? 'grabbing' : 'grab';
      }
    };

    const onPointerUp = () => {
      isDragging = false;
    };

    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      radius = Math.max(7, Math.min(26, radius + e.deltaY * 0.01));
      updateCamera();
    };

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 420;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };

    const dom = renderer.domElement;
    dom.addEventListener('pointerdown', onPointerDown);
    dom.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    dom.addEventListener('wheel', onWheel, { passive: false });
    window.addEventListener('resize', onResize);

    let rafId = 0;
    const animate = () => {
      rafId = requestAnimationFrame(animate);
      if (autoRotate && !isDragging) {
        theta += 0.0025;
        updateCamera();
      }
      stars.rotation.y += 0.0005;
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(rafId);
      dom.removeEventListener('pointerdown', onPointerDown);
      dom.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      dom.removeEventListener('wheel', onWheel);
      window.removeEventListener('resize', onResize);
      disposables.forEach((d) => d.dispose());
      renderer.dispose();
    };
  }, [mode, items, glideCurve, currentAge, autoRotate]);

  return (
    <div className="relative w-full h-[430px] rounded-2xl overflow-hidden border border-slate-800 bg-slate-950">
      <div ref={containerRef} className="w-full h-full" />

      {/* Controls hint */}
      <div className="absolute bottom-3 left-3 px-3 py-1.5 rounded-lg bg-slate-900/80 backdrop-blur border border-slate-800 text-[11px] text-slate-400 pointer-events-none">
        Drag to orbit 360° · Scroll to zoom · Hover pillars to inspect
      </div>

      {/* Hover HUD Tooltip */}
      {hovered && (
        <div
          className="absolute z-10 pointer-events-none px-3.5 py-2.5 rounded-xl bg-slate-900/95 backdrop-blur border border-indigo-500/40 shadow-2xl text-xs min-w-[170px]"
          style={{
            left: Math.min(hovered.x + 14, 520),
            top: Math.max(12, hovered.y - 54),
          }}
        >
          <p className="font-semibold text-white">{hovered.title}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">{hovered.subtitle}</p>
          <p className="text-sm font-bold text-indigo-400 mt-1">{hovered.valueText}</p>
        </div>
      )}
    </div>
  );
}
