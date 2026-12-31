// The three.js page moved by hand in a large window on a dense screen, in winter (three-viewer.md rule 17): pictures a second, the slowest
// twentieth (ms) and the width drawn, for each of four moves; then at rest. node scripts/three_hand.mjs <page> [scales] [WxHxdensity]
// The built page is measured (scripts/phone.mjs serves it).
import { chromium } from "playwright"; import { BROWSER_ARGS } from "./shot.mjs";
const U=process.argv[2],zs=(process.argv[3]??"0.043,0.1,0.2,0.5,1").split(","),[W,H,D]=(process.argv[4]??"2552x1321x2").split("x").map(Number),q=process.argv[5]??"";
const b=await chromium.launch({headless:true,args:BROWSER_ARGS});
for(const z of zs){const c=await b.newContext({viewport:{width:W,height:H},deviceScaleFactor:D}),p=await c.newPage();
 await p.goto(`${U}?${q}&x=60500&y=33300&z=${z}&hour=13&weather=clear&date=2026-12-31`);await p.waitForFunction(()=>window.__v2?.open,null,{timeout:60000});
 await p.waitForFunction(()=>window.__v2.lacking()===0&&window.__v2.vehicles,null,{timeout:40000}).catch(()=>{});await p.waitForTimeout(1500);
 const r=await p.evaluate(async()=>{const h=window.__v2,w=h.world,m=document.getElementById("map"),out=[];const ev=(n,x,y)=>m.dispatchEvent(new PointerEvent(n,{pointerId:1,clientX:x,clientY:y,bubbles:true,isPrimary:true,button:0,buttons:1}));
  m.setPointerCapture=()=>{};m.releasePointerCapture=()=>{};
  for(let k=0;k<4;k++){const f=[];ev("pointerdown",1000,600);await new Promise(ok=>{let l=0,i=0,a=performance.now();const st=t=>{if(l)f.push(t-l);l=t;i++;ev("pointermove",1000+(k%2?-1:1)*i*5,600+i);if(performance.now()-a>1200)ok();else requestAnimationFrame(st)};requestAnimationFrame(st)});ev("pointerup",0,0);f.sort((a,b)=>a-b);out.push([Math.round(1000*f.length/f.reduce((a,b)=>a+b,0)),Math.round(f[f.length*.95|0]),h.comp.W]);await new Promise(r=>setTimeout(r,600))}
  const n0=h.frames;await new Promise(r=>setTimeout(r,1500));
  return{fps_p95_width:out.map(o=>o.join("/")).join("  "),rest:[h.comp.W,h.comp.H],still_fps:Math.round((h.frames-n0)/1.5),calls:w.worldStats.calls,Mtri:+(w.worldStats.triangles/1e6).toFixed(1),MB:Math.round(w.stats.tilesMB)}});
 console.log("z",z,JSON.stringify(r));await c.close()}await b.close();
