import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import * as THREE from 'three';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
const require=createRequire(import.meta.url),ts=require('typescript');
const base=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const cache=new Map();
function load(name) {
 if(cache.has(name))return cache.get(name);
 const filename=path.join(base,'src/lib/jarvis/avatar',name+'.ts');
 const js=ts.transpileModule(fs.readFileSync(filename,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 const compiled={exports:{}};
 new vm.Script(`(function(require,module,exports){${js}\n})`).runInThisContext()(id=>id.startsWith('.')?load(id.replace('./','')):id==='three'?THREE:require(id),compiled,compiled.exports);
 cache.set(name,compiled.exports);return compiled.exports;
}
const {avatarReducer:reduce,initialAvatarState:initial,avatarPhase:phase}=load('state');
const {validateManifest,validateGLB,validateLoadedAsset}=load('assets');
const {AvatarDirector,seededRandom,nextFrameTime}=load('director');
const manifest=JSON.parse(fs.readFileSync(path.join(base,'public/assets/jarvis/manifest.json')));
const raw=fs.readFileSync(path.join(base,'public/assets/jarvis/executive-assistant.glb'));
const arrayBuffer=b=>b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength);
const event=(type,seq=1,payload={},run_id='run_a')=>({type:'event',event:{version:1,type,seq,payload,run_id,timestamp:'2026-12-11T00:00:00Z'}});
const started=()=>reduce(initial,event('run.started'));
const run=(status='COMPLETED',extras={})=>({run_id:'run_a',status,step_results:[],ui_actions:[],pending_approvals:[],...extras});

test('Frame cap carries RAF rounding forward instead of dropping to 20 FPS',()=>{
 let previous=0,count=0;
 for(let frame=1;frame<=600;frame++){const next=nextFrameTime(frame*(1000/60)+(frame%3)*.05,previous,30);if(next!==null){count++;previous=next;}}
 assert.ok(count>=299 && count<=301,`30 FPS over ten seconds; got ${count}`);
});

test('A01 actual GLB, integrity, clips, anchors, morphs and bounded manifest',()=>{
 validateManifest(manifest);validateGLB(arrayBuffer(raw));
 assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),manifest.sha256);
 const json=JSON.parse(raw.subarray(20,20+raw.readUInt32LE(12)));
 assert.equal(json.animations.length,30);
 for(const id of Object.keys(manifest.clips))assert.ok(json.animations.find(c=>c.name===id)?.channels.length);
 for(const name of manifest.anchors)assert.ok(json.nodes.some(n=>n.name===name));
 assert.equal(json.meshes[0].extras.targetNames.length,13);assert.ok(json.skins[0].joints.length>=52);
 assert.throws(()=>validateManifest({...manifest,model:'https://evil.invalid/a.glb'}));
 assert.throws(()=>validateGLB(new ArrayBuffer(4)));
});
test('A02/A03/A04 wake dedup, calibration ignored, interruptible greeting',()=>{
 let s=reduce(initial,{type:'wake',id:'activation',at:100});
 assert.strictEqual(reduce(s,{type:'wake',id:'activation',at:100}),s);
 s=reduce(s,{type:'conversation',value:'listening'});assert.equal(phase(s),'LISTENING');
 assert.equal(phase(reduce(initial,event('calibration.clap'))),'STANDBY');
});
test('A05/A06/A07 actual speech IDs, stale end, text-only silence',()=>{
 let s=reduce(initial,{type:'speech.start',id:'old'});s=reduce(s,{type:'speech.start',id:'new'});
 assert.equal(reduce(s,{type:'speech.end',id:'old'}).utteranceId,'new');
 assert.equal(reduce(s,{type:'speech.end',id:'new'}).utteranceId,undefined);
 assert.equal(reduce(s,{type:'speech.stop'}).utteranceId,undefined);
 assert.equal(reduce(initial,{type:'snapshot',run:run()}).utteranceId,undefined);
});
test('A08/A09/A10/A11 cancelled planned run and approval/failure are not success',()=>{
 let s=reduce(started(),event('step.started',2));assert.equal(phase(s),'WORKING');
 s=reduce(s,event('approval.required',3));assert.equal(phase(s),'WAITING_APPROVAL');
 s=reduce(s,event('run.completed',4,{status:'AWAITING_APPROVAL'}));assert.equal(s.task,'approval');
 assert.equal(reduce(s,{type:'outcome',runId:'run_a',status:'FAILED'}).task,'failed');
 assert.equal(reduce(started(),event('run.cancelled',2)).task,'cancelled');
});
test('A12 receipts gate success; QUEUED, unsupported and failed outcomes never pass',()=>{
 for(const status of ['FAILED','UNSUPPORTED','QUEUED','DISPATCHED']) {
  let s=reduce(started(),{type:'snapshot',run:run('COMPLETED',{ui_actions:[{action_id:'a'}]})});
  assert.equal(s.task,'waiting');s=reduce(s,{type:'receipt',runId:'run_a',actionId:'a',status});assert.equal(s.task,'failed');
 }
 let s=reduce(started(),{type:'snapshot',run:run('COMPLETED',{ui_actions:[{action_id:'a'}]})});
 assert.equal(reduce(s,{type:'receipt',runId:'run_a',actionId:'a',status:'SUCCEEDED'}).task,'succeeded');
});
test('A13/A16/A24 duplicate, replay and old runs cannot hijack current presentation',()=>{
 let s=reduce(started(),event('step.started',2));assert.strictEqual(reduce(s,event('step.started',2)),s);
 s=reduce(s,event('run.started',1,{},'run_b'));assert.equal(s.runId,'run_b');
 assert.equal(reduce(s,event('run.completed',3,{status:'COMPLETED'})).runId,'run_b');
 assert.strictEqual(reduce(s,{type:'snapshot',run:run()}),s);
 s=reduce(s,{type:'snapshot',run:run('COMPLETED',{run_id:'run_b',step_results:[{status:'SUCCEEDED'}]})});
 assert.equal(reduce(s,event('run.started',2,{},'run_b')).task,'succeeded');
});
test('A20/A23/A27 logout clears session, unsafe presentation metadata inert, conversation does not type',()=>{
 let s=reduce(started(),event('response.metadata',2,{tone:'evil',approval:true,code:'execute()'}));assert.equal(s.task,'none');
 assert.equal(phase(reduce(s,{type:'conversation',value:'thinking'})),'THINKING');
 s=reduce(s,{type:'reset',disabled:true});assert.equal(s.runId,undefined);assert.deepEqual(s.cursors,{});assert.equal(phase(s),'DISABLED');
});

async function geometryAsset() {
 // Real mesh/skin/clips and mixer, with texture fetch removed for Node's DOM-free harness.
 const json=JSON.parse(raw.subarray(20,20+raw.readUInt32LE(12)));
 for(const m of json.materials) {delete m.normalTexture;delete m.occlusionTexture;delete m.emissiveTexture;delete m.pbrMetallicRoughness.baseColorTexture;delete m.pbrMetallicRoughness.metallicRoughnessTexture;delete m.extensions;}
 delete json.images;delete json.textures;
 const offset=20+raw.readUInt32LE(12),binary=raw.subarray(offset+8);
 const j=Buffer.from(JSON.stringify(json)),pad=Buffer.alloc((j.length+3)&~3,32);j.copy(pad);
 const header=Buffer.alloc(20);header.writeUInt32LE(0x46546c67);header.writeUInt32LE(2,4);header.writeUInt32LE(28+pad.length+binary.length,8);header.writeUInt32LE(pad.length,12);header.writeUInt32LE(0x4e4f534a,16);
 const bin=Buffer.alloc(8);bin.writeUInt32LE(binary.length);bin.writeUInt32LE(0x004e4942,4);
 return new GLTFLoader().parseAsync(arrayBuffer(Buffer.concat([header,pad,bin,binary])), '');
}
test('A14/A15/A17/A28/A29 real mixer, wave, laptop opening, pause, fast cancel, silent lips, disposal',async()=>{
 const asset=await geometryAsset();validateLoadedAsset(asset,manifest);
 const director=new AvatarDirector(asset.scene,asset.animations,manifest);
 const settings={quality:'medium',reducedMotion:false,intensity:1,neutral:false};
 let s=reduce(initial,{type:'wake',id:'one',at:100});
 const wrist=asset.scene.getObjectByName('Bip01_R_Hand');const before=wrist.quaternion.clone();
 for(let i=0;i<25;i++)director.update(1/30,s,settings,100+i*33);
 assert.ok(before.angleTo(wrist.quaternion)>.2,'actual wrist wave');
 s=reduce(started(),event('step.started',2));
 for(let i=0;i<90;i++)director.update(1/30,s,settings,2000+i*33);
 const hinge=asset.scene.getObjectByName('laptopLidPivot');assert.ok(hinge.rotation.x<-1.7);
 const face=[];asset.scene.traverse(o=>{if(o.morphTargetInfluences)face.push(o);});
 for(const m of face)assert.equal(m.morphTargetInfluences[m.morphTargetDictionary.AA_VI_10_aa],0);
 s=reduce(s,{type:'speech.start',id:'live'});let max=0;
 for(let i=0;i<30;i++){director.update(1/30,s,settings,6000);max=Math.max(max,...face.map(m=>m.morphTargetInfluences[m.morphTargetDictionary.AA_VI_10_aa]));}
 assert.ok(max>.1);s=reduce(s,{type:'speech.stop'});director.update(1/30,s,settings,6000);
 for(const m of face)assert.equal(m.morphTargetInfluences[m.morphTargetDictionary.AA_VI_10_aa],0);
 s=reduce(s,event('run.cancelled',3));
 for(let i=0;i<90;i++)director.update(1/30,s,settings,7000);
 assert.ok(Math.abs(hinge.rotation.x)<.01);assert.equal(asset.scene.getObjectByName('Laptop').parent,asset.scene);
 director.update(1/30,s,{...settings,reducedMotion:true},8000);director.dispose();
 const random1=seededRandom(77),random2=seededRandom(77);assert.equal(random1(),random2());
});
