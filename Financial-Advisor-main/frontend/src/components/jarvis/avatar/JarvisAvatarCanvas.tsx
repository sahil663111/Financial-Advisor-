'use client';

import { useEffect, useRef } from 'react';
import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { AvatarDirector, nextFrameTime, type Appearance } from '@/lib/jarvis/avatar/director';
import { validateGLB, validateLoadedAsset, validateManifest } from '@/lib/jarvis/avatar/assets';
import type { AvatarState } from '@/lib/jarvis/avatar/state';

function disposeScene(scene: T.Object3D) {
  const geometries=new Set<T.BufferGeometry>(),materials=new Set<T.Material>(),textures=new Set<T.Texture>();
  scene.traverse(object=>{
    if(!(object instanceof T.Mesh))return;
    geometries.add(object.geometry);
    for(const material of Array.isArray(object.material)?object.material:[object.material]) {
      materials.add(material);
      for(const value of Object.values(material))if(value instanceof T.Texture)textures.add(value);
    }
    if(object instanceof T.SkinnedMesh)object.skeleton.dispose();
  });
  textures.forEach(t=>{t.dispose();const image=t.image as {close?:()=>void}|undefined;image?.close?.();});
  materials.forEach(m=>m.dispose());geometries.forEach(g=>g.dispose());
}

export default function JarvisAvatarCanvas({ state, appearance, light, onUnavailable }: {
  state: AvatarState; appearance: Appearance; light: boolean; onUnavailable: () => void;
}) {
  const host=useRef<HTMLDivElement>(null);
  const latest=useRef({state,appearance,light});
  useEffect(()=>{latest.current={state,appearance,light};},[state,appearance,light]);
  useEffect(()=>{
    const element=host.current;
    if(!element)return;
    let renderer: T.WebGLRenderer | undefined,director: AvatarDirector | undefined,model: T.Object3D | undefined;
    let frame=0,disposed=false,last=0,lastDraw=0,lastStats=0,frameCount=0,firstDraw=0;
    const frameTimes:number[]=[];
    const intervals:number[]=[];
    let adaptiveRatio=1.25;
    const controller=new AbortController();
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(33,1,.05,20);
    camera.position.set(.12,1.47,1.72);camera.lookAt(0,1.40,.1);
    const ambient=new T.HemisphereLight('#e8f5ff','#607080',2.2);scene.add(ambient);
    const key=new T.DirectionalLight('#fff4e6',3);key.position.set(-2,3,4);scene.add(key);
    const rim=new T.DirectionalLight('#7ad7e6',1.7);rim.position.set(2,2,-2);scene.add(rim);
    const resize=()=>{if(!renderer)return;const {width,height}=element.getBoundingClientRect();if(width<1||height<1)return;renderer.setSize(width,height,false);camera.aspect=width/height;camera.updateProjectionMatrix();};
    const observer=new ResizeObserver(resize);observer.observe(element);
    const lost=(event:Event)=>{event.preventDefault();onUnavailable();};
    const tick=(now:number)=>{
      if(disposed || document.hidden)return;
      frame=requestAnimationFrame(tick);
      const {state,appearance,light}=latest.current;
      const fps=appearance.quality==='low'?20:appearance.quality==='high'?60:30;
      const drawTime=nextFrameTime(now,lastDraw,fps);
      if(drawTime===null)return;
      if(last) {intervals.push(now-last);if(intervals.length>300)intervals.shift();}
      const dt=last?Math.min(.05,(now-last)/1000):0;last=now;lastDraw=drawTime;
      if(!renderer || !director)return;
      const start=performance.now();
      const ratio=appearance.quality==='low'?1:appearance.quality==='high'?Math.min(devicePixelRatio,2):appearance.quality==='auto'?adaptiveRatio:1.5;
      if(renderer.getPixelRatio()!==ratio){renderer.setPixelRatio(ratio);resize();}
      ambient.intensity=light?2.7:2.2;
      const deskView=['running','approval','waiting'].includes(state.task);
      camera.position.x=T.MathUtils.damp(camera.position.x,deskView?.55:.12,3,dt);
      camera.position.y=T.MathUtils.damp(camera.position.y,deskView?1.65:1.47,3,dt);
      camera.position.z=T.MathUtils.damp(camera.position.z,deskView?1.85:1.72,3,dt);
      camera.lookAt(0,1.40,.1);
      director.update(dt,state,appearance,Date.now());
      renderer.render(scene,camera);
      frameTimes.push(performance.now()-start);if(frameTimes.length>300)frameTimes.shift();
      if(!firstDraw){firstDraw=now;lastStats=now;}
      frameCount++;
      if(now-lastStats>3000 && intervals.length>=20) {
        const sorted=[...frameTimes].sort((a,b)=>a-b),p95=sorted[Math.floor(sorted.length*.95)]||0;
        const sortedIntervals=[...intervals].sort((a,b)=>a-b);
        element.dataset.frameMsP95=(sortedIntervals[Math.floor(sortedIntervals.length*.95)]||0).toFixed(2);
        element.dataset.drawCalls=String(renderer.info.render.calls);
        element.dataset.renderMsP95=p95.toFixed(2);element.dataset.frames=String(frameCount);element.dataset.triangles=String(renderer.info.render.triangles);element.dataset.geometries=String(renderer.info.memory.geometries);element.dataset.textures=String(renderer.info.memory.textures);element.dataset.fps=((frameCount-1)/Math.max(.001,(now-firstDraw)/1000)).toFixed(1);
        if(appearance.quality==='auto' && p95>25)adaptiveRatio=1;
        lastStats=now;
      }
    };
    const visibility=()=>{cancelAnimationFrame(frame);last=0;if(!document.hidden&&!disposed)frame=requestAnimationFrame(tick);};
    document.addEventListener('visibilitychange',visibility);
    const load=async()=>{
      try {
        renderer=new T.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'});
        renderer.outputColorSpace=T.SRGBColorSpace;renderer.setClearColor(0,0);
        renderer.domElement.setAttribute('aria-hidden','true');
        renderer.domElement.style.cssText='width:100%;height:100%;display:block';
        renderer.domElement.addEventListener('webglcontextlost',lost);
        element.appendChild(renderer.domElement);resize();
        const response=await fetch('/assets/jarvis/manifest.json',{signal:controller.signal});
        if(!response.ok)throw new Error('Avatar manifest unavailable');
        const manifest=await response.json();validateManifest(manifest);
        const assetResponse=await fetch(manifest.model,{signal:controller.signal});
        if(!assetResponse.ok)throw new Error('Avatar model unavailable');
        const bytes=await assetResponse.arrayBuffer();validateGLB(bytes);
        const asset=await new GLTFLoader().parseAsync(bytes,'');
        model=asset.scene;
        if(disposed){disposeScene(model);return;}
        validateLoadedAsset(asset,manifest);
        model.rotation.y=Math.PI;scene.add(model);
        director=new AvatarDirector(model,asset.animations,manifest);
        element.dataset.loaded='true';
        frame=requestAnimationFrame(tick);
      } catch {if(!disposed)onUnavailable();}
    };
    void load();
    return ()=>{
      disposed=true;controller.abort();cancelAnimationFrame(frame);observer.disconnect();
      document.removeEventListener('visibilitychange',visibility);
      director?.dispose();if(model)disposeScene(model);
      if(renderer){renderer.domElement.removeEventListener('webglcontextlost',lost);renderer.dispose();renderer.forceContextLoss();renderer.domElement.remove();}
      scene.clear();
    };
  },[onUnavailable]);
  return <div ref={host} className="h-full w-full" data-testid="jarvis-avatar-canvas" aria-hidden="true" />;
}
