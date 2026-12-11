import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js';
export interface AvatarManifest {
  version: number;
  model: string;
  clips: Record<string, { duration: number; loop: boolean }>;
  morphs: string[];
  anchors: string[];
  rig: Record<string, string>;
}
export function validateManifest(value: unknown): asserts value is AvatarManifest {
  const m = value as AvatarManifest;
  if (!m || m.version !== 1 || m.model !== '/assets/jarvis/executive-assistant.glb' || !m.clips || Object.keys(m.clips).length > 64 || !Array.isArray(m.morphs) || m.morphs.length > 64 || !Array.isArray(m.anchors) || !m.rig) throw new Error('Invalid local avatar manifest');
  for (const [id, clip] of Object.entries(m.clips)) if (!/^[a-z_]+[AB]?$/.test(id) || !Number.isFinite(clip.duration) || clip.duration <= 0 || clip.duration > 15 || typeof clip.loop !== 'boolean') throw new Error('Invalid animation metadata');
  if (!m.clips.greet_wave || !m.clips.work_typing_A || !m.clips.approval_wait) throw new Error('Missing essential animation');
}
export function validateGLB(bytes: ArrayBuffer) {
  if (bytes.byteLength < 28 || bytes.byteLength > 16_000_000) throw new Error('Invalid avatar payload size');
  const view = new DataView(bytes);
  if (view.getUint32(0, true) !== 0x46546c67 || view.getUint32(4, true) !== 2 || view.getUint32(8, true) !== bytes.byteLength || view.getUint32(16, true) !== 0x4e4f534a) throw new Error('Invalid GLB');
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 20, view.getUint32(12, true))));
  if (!Array.isArray(json.nodes) || json.nodes.length > 500 || (json.extensionsUsed || []).some((x: string) => !['KHR_materials_specular'].includes(x))) throw new Error('Unsupported asset capabilities');
  // No external resources, scripts, service calls, shader programs or tokenized URLs.
  if ([...(json.images || []), ...(json.buffers || [])].some(x => x.uri)) throw new Error('External asset resources forbidden');
}
export function validateLoadedAsset(asset: GLTF, m: AvatarManifest) {
  for (const id of Object.keys(m.clips)) {
    const clip = asset.animations.find(c => c.name === id);
    if (!clip || !clip.tracks.length || Math.abs(clip.duration - m.clips[id].duration) > .04) throw new Error(`Missing/invalid clip: ${id}`);
  }
  for (const name of [...m.anchors, ...Object.values(m.rig)]) if (!asset.scene.getObjectByName(name.replaceAll(' ', '_')) && !asset.scene.getObjectByName(name)) throw new Error(`Missing rig/anchor: ${name}`);
}
