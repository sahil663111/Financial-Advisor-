// Real Chrome + production app + isolated FastAPI/MongoMock backend.
// Start backend/scripts/serve_avatar_test.py, build with NEXT_PUBLIC_API_URL=http://127.0.0.1:8013,
// next start -p 3013, Chrome --headless=new --remote-debugging-port=9235.
// No real accounts, financial data, provider calls or physical microphone claims.
import {createRequire} from 'node:module';
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),WebSocket=require('next/dist/compiled/ws');
const origin=process.env.AVATAR_TEST_URL||'http://127.0.0.1:3013';
const port=process.env.AVATAR_CDP_PORT||9235;
const artifacts=path.resolve('../docs/jarvis/avatar/evidence');await fs.mkdir(artifacts,{recursive:true});
const targets=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
await new Promise((resolve,reject)=>{ws.once('open',resolve);ws.once('error',reject);});
let id=0;const pending=new Map(),errors=[],results=[];
ws.on('message',bytes=>{const m=JSON.parse(bytes.toString());if(m.id){const p=pending.get(m.id);pending.delete(m.id);if(m.error)p?.reject(new Error(m.error.message));else p?.resolve(m.result);}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text+': '+(m.params.exceptionDetails.exception?.description||''));});
function cdp(method,params={}) {return new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}));});}
async function evaluate(expression) {const r=await cdp('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw new Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;}
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function waitFor(expression,ms=15000) {const start=Date.now();while(Date.now()-start<ms){const result=await evaluate(expression);if(result)return result;await sleep(150);}throw new Error(`Timed out: ${expression}`);}
async function capture(name) {const {data}=await cdp('Page.captureScreenshot',{format:'png'});await fs.writeFile(path.join(artifacts,`${name}.png`),Buffer.from(data,'base64'));}
async function command(text) {
 const count=await evaluate(`document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap').length`);
 await evaluate(`(()=>{const input=document.querySelector('input[aria-label="JARVIS command input"]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(input,${JSON.stringify(text)});input.dispatchEvent(new Event('input',{bubbles:true}));input.form.requestSubmit();return true;})()`);
 if(process.env.AVATAR_TEST_DELAY==='1' && text==='Yes, please') {
  await waitFor(`document.querySelector('[data-testid="jarvis-avatar"]').dataset.phase==='WORKING'`,10000);
  await sleep(2100);await capture('03-active-work-synthetic-latency');
  results.push({flow:'Real expense tool under explicit synthetic latency, live WORKING state',status:'PASS'});
 }
 await waitFor(`document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap').length>=${count+2} && Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap')).at(-1)?.textContent.trim().length>0`,30000);
 return evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap')).at(-1)?.textContent`);
}
try {
 await cdp('Page.enable');await cdp('Runtime.enable');await cdp('Network.enable');
 await cdp('Page.navigate',{url:'about:blank'});await sleep(200);
 await cdp('Network.clearBrowserCookies');
 await cdp('Emulation.setDeviceMetricsOverride',{width:1366,height:768,deviceScaleFactor:1,mobile:false});
 await cdp('Page.navigate',{url:origin+'/login'});await waitFor(`document.readyState==='complete' && !!document.querySelector('form')`);
 // Let the unauthenticated hydration/refresh settle before registration sets
 // fresh cookies. Each rerun uses a new synthetic identity.
 await sleep(800);
 await evaluate(`(()=>{localStorage.removeItem('access_token');localStorage.removeItem('refresh_token');return true;})()`);
 const registered=await evaluate(`(async()=>{const r=await fetch('/api/v1/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:'avatar_'+Date.now()+'@example.com',password:'AvatarTest!1234',full_name:'Avatar Test',account_type:'INDIVIDUAL'})});const data=await r.json();if(data.access_token)localStorage.setItem('access_token',data.access_token);if(data.refresh_token)localStorage.setItem('refresh_token',data.refresh_token);return r.ok;})()`);
 assert.ok(registered,'isolated registration');
 await cdp('Page.navigate',{url:origin+'/individual/dashboard'});
 await waitFor(`!!document.querySelector('[data-testid="jarvis-shell"]')`,30000);
 await evaluate(`document.querySelector('[data-testid="jarvis-shell"] button').click()`);
 await waitFor(`document.querySelector('[data-testid="jarvis-avatar-canvas"]')?.dataset.loaded==='true'`,30000);
 await sleep(1000);await capture('01-ready');results.push({flow:'Production human model render',status:'PASS'});
 // Mute before conversation: no live speech service or phantom mouth motion.
 await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] button')).find(b=>b.textContent==='Mute speech')?.click()`);
 if(process.env.AVATAR_FAKE_AUDIO==='1') {
  await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] nav button')).find(b=>b.textContent.includes('Voice')).click()`);
  await evaluate(`(()=>{const checkbox=document.querySelector('[data-testid="jarvis-shell"] input[type="checkbox"]');if(!checkbox.checked)checkbox.click();Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] button')).find(b=>b.textContent.includes('Arm Standby')).click();return true;})()`);
  await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] nav button')).find(b=>b.textContent==='Console').click()`);
  await waitFor(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap')).some(p=>/Good morning|Good afternoon|Good evening/.test(p.textContent))`,15000);
  await sleep(350);await capture('00-synthetic-clap-wave');
  await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] button')).find(b=>b.textContent==='Turn off mic').click()`);
  results.push({flow:'Synthetic WAV through real mic graph, clap detector, wake adapter and greeting',status:'PASS',physical:false});
 }
 const hello=await command('Hello Jarvis');assert.ok(hello && !/Execution error/i.test(hello));
 assert.notEqual(await evaluate(`document.querySelector('[data-testid="jarvis-avatar"]').dataset.phase`),'WORKING');
 results.push({flow:'Natural greeting, text-only, no laptop tool',status:'PASS'});await capture('02-conversation');
 const advice=await command("I think I'm spending too much");assert.ok(advice);results.push({flow:'Advice response',status:'PASS'});
 const follow=await command('Yes, please');assert.ok(follow);results.push({flow:'Conversational follow-up',status:'PASS'});
 const nav=await command('Open expenses and show only food from last month');
 await waitFor(`location.pathname==='/individual/expenses'`);assert.ok(nav);
 await capture('03-navigation');results.push({flow:'Actual navigation and filter',status:'PASS'});
 await command('Add 450 for dinner at Swiggy');
 await waitFor(`document.querySelector('[data-testid="jarvis-avatar"]').textContent.includes('Approval') || document.querySelector('[data-testid="jarvis-avatar"]').textContent.includes('approval')`);
 await capture('04-approval');results.push({flow:'Mutation proposal pauses avatar',status:'PASS'});
 await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] nav button')).find(b=>b.textContent.includes('Approvals')).click()`);
 const approve=await evaluate(`(()=>{const b=Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] button')).find(b=>/Confirm|Approve/.test(b.textContent));if(b)b.click();return !!b;})()`);assert.ok(approve);
 await sleep(1000);
 await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] nav button')).find(b=>b.textContent==='Console').click()`);
 await waitFor(`Array.from(document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap')).some(p=>/saved|added|recorded/i.test(p.textContent))`);
 await waitFor(`document.querySelector('[data-testid="jarvis-avatar-canvas"]')?.dataset.loaded==='true'`);
 await sleep(300);
 await capture('05-result');results.push({flow:'Actual approval and commit response',status:'PASS'});
 const records=await evaluate(`(async()=>{const r=await fetch('/api/v1/individual/expenses/',{credentials:'include'});const data=await r.json();const items=Array.isArray(data)?data:(data.data||data.items||data.expenses||[]);return items.filter(x=>x.amount===450).length;})()`);
 assert.equal(records,1,'approved expense persisted exactly once in isolated backend');
 results.push({flow:'Committed expense read back exactly once',status:'PASS'});
 for(const [width,height,label] of [[360,800,'mobile'],[1920,1080,'desktop']]) {
  await cdp('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width===360});await sleep(400);await capture(`06-${label}`);
  assert.ok(await evaluate(`(()=>{const r=document.querySelector('[data-testid="jarvis-shell"] section').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight;})()`));
 }
 results.push({flow:'360px and 1920px responsive panel',status:'PASS'});
 await waitFor(`document.querySelector('[data-testid="jarvis-avatar-canvas"]')?.dataset.loaded==='true'`);
 const sustain=Number(process.env.AVATAR_SUSTAIN_SECONDS||10);
 for(let elapsed=0;elapsed<sustain;elapsed+=10){await sleep(Math.min(10,sustain-elapsed)*1000);console.log(`Avatar sustain ${Math.min(elapsed+10,sustain)}s/${sustain}s`);}
 const metrics=await evaluate(`({...document.querySelector('[data-testid="jarvis-avatar-canvas"]').dataset})`);
 const assetLoads=await evaluate(`performance.getEntriesByType('resource').filter(e=>e.name.includes('/assets/jarvis/')).map(e=>({asset:e.name.split('/assets/jarvis/')[1],durationMs:e.duration,transferBytes:e.transferSize,encodedBytes:e.encodedBodySize}))`);
 await capture('05-result');
 const beforeModeSwitch=await evaluate(`document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap').length`);
 for(const mode of ['orb','text','human']) {
  await evaluate(`(()=>{const select=document.querySelector('select[aria-label="Avatar appearance"]');select.value=${JSON.stringify(mode)};select.dispatchEvent(new Event('change',{bubbles:true}));return true;})()`);
  await waitFor(mode==='human'?`document.querySelector('[data-testid="jarvis-avatar-canvas"]')?.dataset.loaded==='true'`:`!document.querySelector('[data-testid="jarvis-avatar-canvas"]')`);
 }
 assert.equal(await evaluate(`document.querySelectorAll('[data-testid="jarvis-shell"] p.whitespace-pre-wrap').length`),beforeModeSwitch);
 results.push({flow:'Human/orb/text switches preserve conversation',status:'PASS'});
 await evaluate(`(()=>{const label=Array.from(document.querySelectorAll('[data-testid="jarvis-avatar"] label')).find(l=>l.textContent.includes('Reduced motion'));const input=label.querySelector('input');if(!input.checked)input.click();return true;})()`);
 assert.ok(await evaluate(`Array.from(document.querySelectorAll('[data-testid="jarvis-avatar"] label')).find(l=>l.textContent.includes('Reduced motion')).querySelector('input').checked`));
 results.push({flow:'Reduced-motion preference in real UI',status:'PASS'});
 await command('Switch to dark mode');await waitFor(`document.documentElement.dataset.theme==='dark'`);await capture('08-dark-theme');
 await command('Switch to light mode');await waitFor(`document.documentElement.dataset.theme==='light'`);
 results.push({flow:'Real theme controls in both palettes',status:'PASS'});
 // Force real context loss. Text and proposal controls must remain usable.
 await evaluate(`(()=>{const canvas=document.querySelector('[data-testid="jarvis-avatar-canvas"] canvas');const gl=canvas.getContext('webgl2');gl.getExtension('WEBGL_lose_context').loseContext();return true;})()`);
 await waitFor(`document.querySelector('[data-testid="jarvis-avatar"]').textContent.includes('3D unavailable')`);assert.ok(await evaluate(`!!document.querySelector('input[aria-label="JARVIS command input"]')`));
 await capture('07-fallback');results.push({flow:'Actual WebGL context loss fallback',status:'PASS'});
 const version=await cdp('Browser.getVersion');
 await fs.writeFile(path.join(artifacts,'browser-results.json'),JSON.stringify({status:errors.length?'FAIL':'PASS',version:version.product,renderer:'Headless Chrome, software WebGL permitted',data:'Synthetic account, real local API and in-memory DB',sustainSeconds:sustain,results,metrics,assetLoads,errors},null,2));
 await fs.rm(path.join(artifacts,'failure.png'),{force:true});
 assert.deepEqual(errors,[]);console.log(JSON.stringify({results,metrics,errors},null,2));
} catch(error) {
 await capture('failure').catch(()=>{});
 await fs.writeFile(path.join(artifacts,'browser-results.json'),JSON.stringify({status:'FAIL',results,errors,error:error.message},null,2));
 throw error;
} finally {ws.close();}
