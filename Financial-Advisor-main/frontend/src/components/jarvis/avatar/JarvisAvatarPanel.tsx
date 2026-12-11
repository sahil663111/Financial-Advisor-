'use client';

import dynamic from 'next/dynamic';
import { Component, useCallback, useEffect, useState, type ReactNode } from 'react';
import { useAuth } from '@/contexts/AuthContext';
import { useTheme } from '@/contexts/ThemeContext';
import { useJarvis } from '@/contexts/JarvisContext';
import { avatarPhase, phaseLabels } from '@/lib/jarvis/avatar/state';
import type { Appearance, Quality } from '@/lib/jarvis/avatar/director';
import JarvisOrb from '../JarvisOrb';

const Canvas=dynamic(()=>import('./JarvisAvatarCanvas'),{ssr:false,loading:()=> <p className="p-4 text-xs">Loading local human model…</p>});
class AvatarBoundary extends Component<{children:ReactNode;fallback:ReactNode},{failed:boolean}> {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  render(){return this.state.failed?this.props.fallback:this.props.children;}
}
interface Preferences extends Appearance { mode:'human'|'orb'|'text' }
const defaults:Preferences={mode:'human',quality:'auto',reducedMotion:false,intensity:1,neutral:false};
export default function JarvisAvatarPanel() {
  const {user}=useAuth(),{colorMode}=useTheme();
  const {avatar,runtimeState,micLevel,prefs,updatePrefs,stopSpeechAndMic,disarmAudioStandby,audioDiagnostics}=useJarvis();
  const [settings,setSettings]=useState<Preferences>(defaults),[failed,setFailed]=useState(false),[ready,setReady]=useState(false);
  const key=`jarvis-avatar-v1:${user?.id || ''}`;
  useEffect(()=>{
    let cancelled=false;
    let next={...defaults,reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches};
    try {
      const saved=JSON.parse(localStorage.getItem(key)||'null');
      if(saved && ['human','orb','text'].includes(saved.mode) && ['auto','low','medium','high'].includes(saved.quality))next={mode:saved.mode,quality:saved.quality,reducedMotion:typeof saved.reducedMotion==='boolean'?saved.reducedMotion:next.reducedMotion,intensity:[.5,1].includes(saved.intensity)?saved.intensity:1,neutral:!!saved.neutral};
    } catch { /* Appearance storage can be unavailable. */ }
    // Hydrate after the initial server/client markup has matched.
    Promise.resolve().then(()=>{if(!cancelled){setSettings(next);setReady(true);}});
    return ()=>{cancelled=true;};
  },[key]);
  const change=(partial:Partial<Preferences>)=>{const next={...settings,...partial};setSettings(next);try{localStorage.setItem(key,JSON.stringify(next));}catch{}};
  const unavailable=useCallback(()=>setFailed(true),[]);
  const phase=avatarPhase(avatar);
  const fallback=<div className="flex h-full items-center justify-center gap-3"><JarvisOrb state={runtimeState} micLevel={micLevel}/><p className="max-w-52 text-xs">3D unavailable. Text, voice and approvals remain available.</p></div>;
  return <div className={`shrink-0 border-b border-slate-700 ${colorMode==='light'?'bg-slate-100 text-slate-900':'bg-slate-900 text-slate-100'}`} data-testid="jarvis-avatar" data-phase={phase}>
    <div className="flex flex-wrap items-center gap-2 px-3 py-2 text-[11px]">
      <label>Appearance <select aria-label="Avatar appearance" value={settings.mode} onChange={e=>change({mode:e.target.value as Preferences['mode']})} className="rounded border border-slate-500 bg-inherit p-1"><option value="human">Human avatar</option><option value="orb">Orb</option><option value="text">Text only</option></select></label>
      <button type="button" className="rounded border border-slate-500 px-2 py-1" onClick={()=>{stopSpeechAndMic();void updatePrefs({tts_enabled:!prefs.tts_enabled});}}>{prefs.tts_enabled?'Mute speech':'Enable speech'}</button>
      <button type="button" className="rounded border border-slate-500 px-2 py-1" onClick={disarmAudioStandby}>Turn off mic</button>
    </div>
    {ready && settings.mode!=='text' && <div className="h-[clamp(135px,24vh,220px)]" data-testid="jarvis-avatar-viewport">
      {settings.mode==='orb'?<div className="flex h-full items-center justify-center"><JarvisOrb state={runtimeState} micLevel={micLevel}/></div>:failed?fallback:<AvatarBoundary fallback={fallback}><Canvas state={avatar} appearance={settings} light={colorMode==='light'} onUnavailable={unavailable}/></AvatarBoundary>}
    </div>}
    <p className="px-3 pb-1 text-xs font-medium" role="status" aria-live="polite">{phaseLabels[phase]}{avatar.task==='approval' && phase!=='WAITING_APPROVAL'?' · Approval required':''} · Mic {audioDiagnostics.trackState==='live'?'capture active':'off'}</p>
    <details className="px-3 pb-2 text-[11px]"><summary className="cursor-pointer">Avatar settings</summary>
      <div className="flex flex-wrap gap-3 pt-2">
        <label>Quality <select aria-label="Avatar quality" className="border rounded bg-inherit" value={settings.quality} onChange={e=>change({quality:e.target.value as Quality})}>{['auto','low','medium','high'].map(q=><option key={q}>{q}</option>)}</select></label>
        <label><input type="checkbox" checked={settings.reducedMotion} onChange={e=>change({reducedMotion:e.target.checked})}/> Reduced motion</label>
        <label><input type="checkbox" checked={settings.neutral} onChange={e=>change({neutral:e.target.checked})}/> Neutral expression</label>
        <label>Gestures <select aria-label="Gesture intensity" className="border rounded bg-inherit" value={settings.intensity} onChange={e=>change({intensity:Number(e.target.value)})}><option value={1}>Normal</option><option value={.5}>Subtle</option></select></label>
      </div>
    </details>
  </div>;
}
