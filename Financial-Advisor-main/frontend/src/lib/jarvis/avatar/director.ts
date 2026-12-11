import * as T from 'three';
import { avatarPhase, type AvatarState, type Phase } from './state';
import type { AvatarManifest } from './assets';

export type Quality = 'auto' | 'low' | 'medium' | 'high';
export interface Appearance { quality: Quality; reducedMotion: boolean; intensity: number; neutral: boolean }
export function seededRandom(seed: number) { return () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; }; }
/** Carry fractional RAF time forward; resetting to now undershoots 30 FPS at 60 Hz. */
export function nextFrameTime(now: number, previous: number, fps: number): number | null {
  const interval=1000/fps,elapsed=now-previous;
  return elapsed+.5<interval ? null : previous+Math.max(1,Math.floor((elapsed+.5)/interval))*interval;
}

/** One mixer owns the body. Face and prop are separate channels, never authorizing work. */
export class AvatarDirector {
  readonly mixer: T.AnimationMixer;
  private actions = new Map<string,T.AnimationAction>();
  private active?: T.AnimationAction;
  private phase?: Phase;
  private phaseTime = 0;
  private time = 0;
  private lastGesture = -10;
  private lastActivation?: string;
  private waveUntil = 0;
  private lid = 0;
  private slide = 0;
  private nextBlink = 3;
  private blinkStart = -10;
  private random: () => number;
  private face: T.Mesh[] = [];
  private hinge: T.Object3D;
  private laptop: T.Object3D;
  private originalLaptop: T.Vector3;
  constructor(private root: T.Object3D, clips: T.AnimationClip[], private manifest: AvatarManifest, seed=41) {
    this.random=seededRandom(seed);
    this.mixer=new T.AnimationMixer(root);
    for(const clip of clips) this.actions.set(clip.name,this.mixer.clipAction(clip));
    this.hinge=root.getObjectByName('laptopLidPivot')!;
    this.laptop=root.getObjectByName('Laptop')!;
    this.originalLaptop=this.laptop.position.clone();
    root.traverse(o=>{ if(o instanceof T.Mesh && o.morphTargetDictionary && o.morphTargetInfluences) this.face.push(o); });
    this.play('idle_breathe_A',true);
  }
  private play(name: string, loop: boolean) {
    const action=this.actions.get(name);
    if(!action || action===this.active) return;
    action.reset().setLoop(loop?T.LoopRepeat:T.LoopOnce,loop?Infinity:1);
    action.clampWhenFinished=true;
    action.setEffectiveTimeScale(1).setEffectiveWeight(1).play();
    if(this.active)action.crossFadeFrom(this.active,.22,false);
    this.active=action;
  }
  update(dt: number, state: AvatarState, settings: Appearance, nowMs: number) {
    dt=Math.min(.05,Math.max(0,dt)); this.time+=dt;this.phaseTime+=dt;
    const phase=avatarPhase(state), changed=phase!==this.phase;
    if(changed) {this.phase=phase;this.phaseTime=0;}
    const working=state.task==='running' && !['LISTENING','WAITING_APPROVAL','RECOVERING','CLARIFYING'].includes(phase);
    if(state.activationId!==this.lastActivation) {
      this.lastActivation=state.activationId;
      // Remount/reconnect restores pose without replaying historical greetings.
      if(state.activationId && nowMs-state.activationAt<1200 && !settings.reducedMotion) {this.play('greet_wave',false);this.waveUntil=this.time+1.8;}
    }
    if(state.interrupted || ['RECOVERING','WAITING_APPROVAL','CLARIFYING'].includes(phase))this.waveUntil=0;
    const waving=this.time<this.waveUntil;
    if(!waving) {
      const base=phase==='WAITING_APPROVAL'?'approval_wait':phase==='LISTENING'?'listen_idle':phase==='THINKING'?'think_idle':phase==='CLARIFYING'?'gesture_question':phase==='RECOVERING'?'concern_recover':phase==='PRESENTING'?'present_result':working?(this.phaseTime<1.7?'laptop_reach_and_open':this.phaseTime>10?'work_reading':'work_typing_A'):phase==='SPEAKING'?'speak_neutral':'idle_breathe_A';
      if(changed || !this.active || !this.active.isRunning() || (working && this.active.getClip().name==='laptop_reach_and_open' && this.phaseTime>=1.7) || (working && this.phaseTime>10 && this.active.getClip().name.startsWith('work_typing')))this.play(base,Boolean(this.manifest.clips[base]?.loop));
      if(!settings.reducedMotion && phase==='SPEAKING' && !working && this.time-this.lastGesture>5) {
        const gestures=['gesture_open_palm','gesture_two_hand','gesture_precision','gesture_reassure'];
        this.play(gestures[Math.floor(this.random()*gestures.length)],false);this.lastGesture=this.time;
      }
    }
    if(settings.reducedMotion) {
      for(const action of this.actions.values()) if(action!==this.active)action.stop();
      if(this.active){this.active.stopFading().setEffectiveWeight(1);this.active.time=Math.min(.35,this.active.getClip().duration/2);}
      this.mixer.update(0);
    }
    else this.mixer.update(dt*settings.intensity);
    // Prop never reparents: safe placement survives interruption/fast completion.
    const retain=['running','approval','waiting'].includes(state.task);
    const target=retain?1:0;
    const rate=settings.reducedMotion?20:3;
    this.lid=T.MathUtils.damp(this.lid,target,rate,dt);
    this.slide=T.MathUtils.damp(this.slide,target,rate,dt);
    this.hinge.rotation.x=-1.83*this.lid;
    this.laptop.position.copy(this.originalLaptop);this.laptop.position.x=.13*(1-this.slide);
    if(this.time>this.nextBlink) {this.blinkStart=this.time;this.nextBlink=this.time+3+this.random()*4;}
    const blink=Math.max(0,Math.sin((this.time-this.blinkStart)/.16*Math.PI));
    const isBlink=this.time-this.blinkStart<.16?blink:0;
    // Browser TTS has no PCM/phoneme stream. This bounded approximation only runs
    // between genuine onstart/end/cancel callbacks, never from runtime SPEAKING.
    const mouth=state.utteranceId ? Math.max(0,Math.sin(this.time*18))*.48 : 0;
    const smile=!settings.neutral && ['GREETING','PRESENTING','SPEAKING'].includes(phase) ? .18 : 0;
    for(const mesh of this.face) {
      const dict=mesh.morphTargetDictionary!,weights=mesh.morphTargetInfluences!;
      for(const [name,index] of Object.entries(dict)) {
        const target=name.includes('EyeBlink')?isBlink:name==='AA_VI_10_aa'?mouth:name==='AA_VI_13_O'?mouth*.22:name.includes('MouthSmile')?smile:name.includes('BrowInnerUp') && phase==='CLARIFYING' ? .15 : 0;
        weights[index]=state.utteranceId || !name.startsWith('AA_')?T.MathUtils.damp(weights[index],target,22,dt):0;
      }
    }
  }
  dispose() {this.mixer.stopAllAction();this.mixer.uncacheRoot(this.root);this.actions.clear();}
}
