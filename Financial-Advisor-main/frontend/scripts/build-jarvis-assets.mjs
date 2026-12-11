// Offline, deterministic authoring: MIT Rocketbox mesh + original baked gestures/desk.
// Usage: node scripts/build-jarvis-assets.mjs path/to/rocketbox-business-male-01.vrm
import fs from 'node:fs';
import crypto from 'node:crypto';
import * as T from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
const source = process.argv[2] || 'scripts/rocketbox-source/rocketbox-business-male-01.vrm';
const bytes = fs.readFileSync(source);
const g = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)).toString());
const binOffset = 20 + bytes.readUInt32LE(12);
const chunks = [bytes.subarray(binOffset + 8, binOffset + 8 + bytes.readUInt32LE(binOffset))];
let length = chunks[0].length;
const out = 'public/assets/jarvis';
fs.mkdirSync(out, { recursive: true });
// Raw glTF skinning/PBR suffices: no separate VRM runtime or executable extensions.
delete g.extensions.VRM;
g.extensionsUsed = g.extensionsUsed.filter(x => x !== 'VRM');
const morphNames = g.meshes[0].extras.targetNames;
const retained = [10,11,12,13,14,15,16,17,23,24,39,58,59];
for (const m of g.meshes) {
  m.extras.targetNames = retained.map(i => morphNames[i]);
  m.weights = retained.map(() => 0);
  for (const p of m.primitives) p.targets = retained.map(i => p.targets[i]);
}
g.nodes.forEach(n => { if (n.weights) n.weights = retained.map(() => 0); });
const rig = Object.fromEntries(JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12))).extensions.VRM.humanoid.humanBones.map(b => [b.bone, b.node]));
function accessor(array, type, componentType = 5126) {
  const pad = (4 - length % 4) % 4;
  if (pad) { chunks.push(Buffer.alloc(pad)); length += pad; }
  const b = Buffer.from(array.buffer, array.byteOffset, array.byteLength);
  const view = g.bufferViews.push({ buffer: 0, byteOffset: length, byteLength: b.length }) - 1;
  chunks.push(b); length += b.length;
  const width = { SCALAR:1, VEC2:2, VEC3:3, VEC4:4 }[type];
  const a = { bufferView: view, componentType, count: array.length / width, type };
  if (type === 'SCALAR' || type === 'VEC3') {
    a.min = Array.from({length:width}, (_,i) => { let v=Infinity; for(let k=i;k<array.length;k+=width) v=Math.min(v,array[k]); return v; });
    a.max = Array.from({length:width}, (_,i) => { let v=-Infinity; for(let k=i;k<array.length;k+=width) v=Math.max(v,array[k]); return v; });
  }
  return g.accessors.push(a)-1;
}
function node(name, translation = [0,0,0], parent) {
  const i = g.nodes.push({name,translation,children:[]})-1;
  if (parent !== undefined) (g.nodes[parent].children ||= []).push(i);
  else g.scenes[0].nodes.push(i);
  return i;
}
function material(name, color, metal=0) { return g.materials.push({name,pbrMetallicRoughness:{baseColorFactor:[...new T.Color(color).toArray(),1],metallicFactor:metal,roughnessFactor:.65}})-1; }
const aluminum=material('Laptop graphite','#242B34',.6), keys=material('Keyboard','#101724'), screen=material('Screen — no financial data','#12404b'), deskMat=material('Desk navy','#17263D');
function geometryNode(name, geom, position, mat, parent) {
  const attributes = {POSITION:accessor(geom.attributes.position.array,'VEC3'),NORMAL:accessor(geom.attributes.normal.array,'VEC3')};
  const mesh = g.meshes.push({name,primitives:[{attributes,indices:accessor(new Uint16Array(geom.index.array),'SCALAR',5123),material:mat}]})-1;
  const id=node(name,position,parent); g.nodes[id].mesh=mesh; geom.dispose(); return id;
}
function box(name, size, position, mat, parent) { return geometryNode(name,new T.BoxGeometry(...size),position,mat,parent); }
box('deskRest',[1.18,.045,.67],[0,1.0,-.39],deskMat);
const laptop = node('Laptop',[0,1.035,-.43]);
box('LaptopBase',[.52,.024,.34],[0,0,0],aluminum,laptop);
const keyParts=[];
for (let row=0;row<4;row++) for(let col=0;col<12;col++) keyParts.push(new T.BoxGeometry(.031,.006,.025).translate((col-5.5)*.039,.016,-.025-row*.031));
geometryNode('Keyboard',mergeGeometries(keyParts),[0,0,0],keys,laptop);keyParts.forEach(p=>p.dispose());
box('touchpad',[.14,.003,.06],[0,.014,.1],keys,laptop);
const hinge=node('laptopLidPivot',[0,.012,-.17],laptop);
box('Lid',[.52,.015,.34],[0,0,.17],aluminum,hinge);
box('Screen',[.475,.003,.285],[0,-.009,.17],screen,hinge);
for(const [name,pos] of Object.entries({leftGrip:[-.25,0,0],rightGrip:[.25,0,0],leftKeyboard:[-.12,.035,.04],rightKeyboard:[.12,.035,.04]})) node(name,pos,laptop);
const objects=g.nodes.map(n=>{ const o=new T.Object3D(); o.name=n.name; if(n.translation)o.position.fromArray(n.translation);if(n.rotation)o.quaternion.fromArray(n.rotation);if(n.scale)o.scale.fromArray(n.scale);return o; });
g.nodes.forEach((n,i)=>n.children?.forEach(c=>objects[i].add(objects[c])));
const root=new T.Object3D();g.scenes[0].nodes.forEach(i=>root.add(objects[i]));root.updateMatrixWorld(true);
const pos=i=>objects[i].getWorldPosition(new T.Vector3());
function aim(i, direction, axis) {
  const q=new T.Quaternion().setFromUnitVectors(axis.clone().normalize(),direction.clone().normalize());
  const parent=objects[i].parent.getWorldQuaternion(new T.Quaternion()).invert();
  objects[i].quaternion.copy(parent.multiply(q));root.updateMatrixWorld(true);
}
function arm(side, target, wave=false, roll=0) {
  const sign=side==='right'?1:-1, upper=rig[side+'UpperArm'], lower=rig[side+'LowerArm'], hand=rig[side+'Hand'];
  const s=pos(upper), t=new T.Vector3(...target), d=t.clone().sub(s), dist=Math.min(.552,Math.max(.12,d.length()));d.normalize();
  const l1=objects[lower].position.length(),l2=objects[hand].position.length();
  const x=(dist*dist+l1*l1-l2*l2)/(2*dist),h=Math.sqrt(Math.max(0,l1*l1-x*x));
  const pole=new T.Vector3(sign*.8,-.5,.2);pole.addScaledVector(d,-pole.dot(d)).normalize();
  const elbow=s.clone().addScaledVector(d,x).addScaledVector(pole,h);
  aim(upper,elbow.sub(s),new T.Vector3(sign,0,0));
  aim(lower,t.sub(pos(lower)),new T.Vector3(sign,0,0));
  const desired=new T.Quaternion().setFromEuler(new T.Euler(wave?-.18:0,wave?0:sign*Math.PI/2,wave?sign*(Math.PI/2+roll):0));
  objects[hand].quaternion.copy(objects[hand].parent.getWorldQuaternion(new T.Quaternion()).invert().multiply(desired));
  root.updateMatrixWorld(true);
}
const library = {
 idle_breathe_A:[6,true],idle_breathe_B:[7,true],wake_attention:[.6,false],greet_wave:[1.8,false],greet_nod:[.8,false],listen_idle:[6,true],listen_nod:[.7,false],listen_tilt:[.9,false],think_enter:[.6,false],think_idle:[4,true],speak_neutral:[5,true],gesture_open_palm:[1.4,false],gesture_two_hand:[1.7,false],gesture_precision:[1,false],gesture_reassure:[1.3,false],gesture_question:[1.2,false],acknowledge_task:[.7,false],laptop_reach_and_open:[1.7,false],work_typing_A:[4,true],work_typing_B:[4.5,true],work_touchpad:[1.2,false],work_reading:[4,true],work_glance_user:[.9,false],work_pause:[.5,false],approval_wait:[5,true],laptop_close_and_stow:[1.5,false],present_result:[1.3,false],concern_recover:[1.1,false],cancel_ack:[.7,false],sleep_goodbye:[1.2,false]
};
g.animations=[];
// Every body clip owns the same channels; facial blendshapes have a separate owner.
const animated=[rig.head,rig.chest,rig.leftUpperArm,rig.leftLowerArm,rig.leftHand,rig.rightUpperArm,rig.rightLowerArm,rig.rightHand,...Object.entries(rig).filter(([key])=> /(?:Index|Middle|Ring|Little|Thumb)/.test(key)).map(([,id])=>id)];
for(const [name,[duration,loop]] of Object.entries(library)) {
 const frames=Math.ceil(duration*30),times=[],tracks=new Map(animated.map(i=>[i,[]]));
 for(let frame=0;frame<=frames;frame++) {
  const t=frame/frames*duration,u=t/duration,envelope=Math.sin(Math.PI*u)**2;
  times.push(t); animated.forEach(i=>objects[i].quaternion.identity());root.updateMatrixWorld(true);
  let left=[-.29,1.075,-.15],right=[.29,1.075,-.15],wave=false,roll=0;
  const working=name.startsWith('work_')||name==='laptop_reach_and_open';
  if(working) { left=[-.12,1.087,-.30];right=[.12,1.087,-.30];objects[rig.head].rotation.x=-.22; }
  if(name.startsWith('work_typing')) { left[1]+=.005*Math.sin(t*12);right[1]+=.005*Math.cos(t*13); }
  if(name==='work_touchpad') right=[.02,1.08,-.25];
  if(name==='greet_wave'||name==='sleep_goodbye') { right=[.36,1.14+.48*Math.min(1,envelope*3),-.16];wave=true;roll=.16*Math.sin(t*13)*envelope; }
  if(name.startsWith('gesture_')||name==='present_result') {right=[.30,1.10+.14*envelope,-.22-.08*envelope]; if(name==='gesture_two_hand')left=[-.30,1.1+.14*envelope,-.25];}
  if(name==='laptop_reach_and_open') { right=[.22,1.087+.31*Math.sin(Math.PI*Math.max(0,Math.min(1,(u-.2)/.7))),-.30-.22*envelope]; }
  if(name.includes('nod')||name==='acknowledge_task'||name==='cancel_ack')objects[rig.head].rotation.x=-.09*envelope;
  if(name==='listen_tilt'||name==='gesture_question') objects[rig.head].rotation.z=.08*envelope;
  if(name.startsWith('think'))objects[rig.head].rotation.y=.12;
  objects[rig.chest].rotation.x=.006*Math.sin(u*Math.PI*2);
  arm('left',left);arm('right',right,wave,roll);
  for(const [key,id] of Object.entries(rig)) if(/(?:Index|Middle|Ring|Little).*Proximal/.test(key))objects[id].rotation.z=(key.startsWith('right')?1:-1)*(name.startsWith('work_typing')?.12+.11*Math.sin(t*12+id):.06);
  for(const id of animated)tracks.get(id).push(...objects[id].quaternion.toArray());
 }
 const input=accessor(new Float32Array(times),'SCALAR'),samplers=[],channels=[];
 for(const [id,values] of tracks) {samplers.push({input,output:accessor(new Float32Array(values),'VEC4'),interpolation:'LINEAR'});channels.push({sampler:samplers.length-1,target:{node:id,path:'rotation'}});}
 g.animations.push({name,samplers,channels,extras:{loop}});
}
// Bake resting pose so loading never flashes a T-pose.
const idle=g.animations[0];for(const ch of idle.channels) {const a=g.accessors[idle.samplers[ch.sampler].output];const v=g.bufferViews[a.bufferView];const all=Buffer.concat(chunks);g.nodes[ch.target.node].rotation=Array.from(new Float32Array(all.buffer,all.byteOffset+v.byteOffset,4));}
g.buffers=[{byteLength:length}];
g.asset.generator='JARVIS offline authoring / Microsoft Rocketbox + original procedural-baked motion';
const json=Buffer.from(JSON.stringify(g)),jp=Buffer.alloc((json.length+3)&~3,32);json.copy(jp);
const bin=Buffer.concat(chunks),bp=Buffer.alloc((bin.length+3)&~3);bin.copy(bp);
const header=Buffer.alloc(20);header.writeUInt32LE(0x46546c67);header.writeUInt32LE(2,4);header.writeUInt32LE(28+jp.length+bp.length,8);header.writeUInt32LE(jp.length,12);header.writeUInt32LE(0x4e4f534a,16);
const bh=Buffer.alloc(8);bh.writeUInt32LE(bp.length);bh.writeUInt32LE(0x004e4942,4);
const glb=Buffer.concat([header,jp,bh,bp]);fs.writeFileSync(`${out}/executive-assistant.glb`,glb);
const manifest={version:1,model:'/assets/jarvis/executive-assistant.glb',license:'/assets/jarvis/LICENSE-Rocketbox.md',sourceSHA256:crypto.createHash('sha256').update(bytes).digest('hex'),sha256:crypto.createHash('sha256').update(glb).digest('hex'),bytes:glb.length,quality:'licensed human base; locally authored motion, visual review required',axes:'meters, Y up, -Z forward; scene rotated PI at runtime',rig:Object.fromEntries(Object.entries(rig).map(([key,id])=>[key,g.nodes[id].name])),clips:Object.fromEntries(Object.entries(library).map(([id,[duration,loop]])=>[id,{duration,loop}])),morphs:retained.map(i=>morphNames[i]),anchors:['leftGrip','rightGrip','leftKeyboard','rightKeyboard','touchpad','deskRest','laptopLidPivot'],capabilities:{skinnedHuman:true,facialMorphs:true,approximateLipSync:true,phonemeTiming:false,laptop:true,pointAtChart:false},triangles:g.meshes.reduce((sum,m)=>sum+m.primitives.reduce((s,p)=>s+(p.indices===undefined?g.accessors[p.attributes.POSITION].count:g.accessors[p.indices].count)/3,0),0),textures:g.images.length};
fs.writeFileSync(`${out}/manifest.json`,JSON.stringify(manifest,null,2)+'\n');console.log(JSON.stringify({bytes:glb.length,clips:g.animations.length,triangles:manifest.triangles}));
