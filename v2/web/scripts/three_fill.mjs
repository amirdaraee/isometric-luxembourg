// How long after a move the view is whole (stand-ins, ms) and has all it wants (sharp, ms), in a large window in winter (three-viewer.md rule 17);
// longs: the pauses over 100 ms, when:how long. PROF=1 adds what the page's own time went to. node scripts/three_fill.mjs <page> [MB/s,latency ms]
// (the built page, served by scripts/phone.mjs; the slowed line does not reach the workers, which fetch the map).
import { chromium } from "playwright"; import { BROWSER_ARGS } from "./shot.mjs";
const U=process.argv[2],[mbs,lat]=(process.argv[3]??"0,0").split(",").map(Number);
const b=await chromium.launch({headless:true,args:BROWSER_ARGS});
const c=await b.newContext({viewport:{width:2552,height:1321},deviceScaleFactor:2}),p=await c.newPage(),d=await c.newCDPSession(p);
await d.send("Network.enable");await d.send("Network.setCacheDisabled",{cacheDisabled:true});
if(mbs)await d.send("Network.emulateNetworkConditions",{offline:false,downloadThroughput:mbs*1e6,uploadThroughput:1e6,latency:lat});
let reqs=0,bytes=0;d.on("Network.loadingFinished",e=>{reqs++;bytes+=e.encodedDataLength});
await p.goto(`${U}?x=60500&y=33300&z=0.134&hour=13&weather=clear&date=2026-12-31`);
await p.waitForFunction(()=>window.__v2?.open&&window.__v2.vehicles,null,{timeout:90000});await p.waitForTimeout(mbs?6000:2500);
for(const [name,x,y,z] of [["zoom in to 0.5",60500,33300,.5],["pan next door 0.5",63200,32000,.5],["jump 0.5",56000,30000,.5],["zoom to 1",56000,30000,1],["pan 1",57800,30600,1],["out to 0.3",57800,30600,.3],["far 0.134",61000,36000,.134]]){
 const r0=reqs,b0=bytes;if(process.env.PROF){await d.send("Profiler.enable");await d.send("Profiler.start");}
 const r=await p.evaluate(async([x,y,z])=>{const h=window.__v2,v=h.view,k=v.scale,x0=v.cx,y0=v.cy,z1=z*h.comp.W/innerWidth,t0=performance.now();const longs=[];let whole=0,sharp=0,maxq=0,fr=h.frames,worst=0,l=t0;
  const sh=()=>z*(h.comp.W/innerWidth);
  for(let i=1;i<=12;i++){const s=i/12;v.cx=x0+(x-x0)*s;v.cy=y0+(y-y0)*s;v.scale=(k*(h.comp.W/innerWidth)/(z1/z)) ** (1-s)*sh()**s;h.redraw?.();await new Promise(requestAnimationFrame)}
  const t1=performance.now();
  while(performance.now()-t1<25000){await new Promise(requestAnimationFrame);const t=performance.now();worst=Math.max(worst,t-l);if(t-l>100)longs.push(Math.round(t-t1)+":"+Math.round(t-l));l=t;maxq=Math.max(maxq,h.world.uploads.length);if(!whole&&h.world.whole)whole=t-t1;if(h.lacking()===0){sharp=t-t1;break}}
  return{longs:longs.join(" "),whole:Math.round(whole),sharp:Math.round(sharp),maxq,frames:h.frames-fr,worst:Math.round(worst),MB:Math.round(h.world.stats.tilesMB)}},[x,y,z]);
 if(!process.env.PROF){console.log(name.padEnd(18),JSON.stringify(r));continue}const {profile:P}=await d.send("Profiler.stop");const N=new Map(P.nodes.map(n=>[n.id,n])),T={};P.samples.forEach((s,i)=>{const f=N.get(s).callFrame;const k=(f.functionName||"anon")+":"+f.columnNumber;T[k]=(T[k]??0)+P.timeDeltas[i]/1000});
 console.log(name.padEnd(18),JSON.stringify(r),"req",reqs-r0,((bytes-b0)/1e6).toFixed(1)+"MB |",Object.entries(T).sort((a,b)=>b[1]-a[1]).slice(0,7).map(([k,v])=>k+" "+v.toFixed(0)).join(" "))}
await b.close();
