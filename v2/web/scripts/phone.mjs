// The three.js viewer for a real phone on the same Wi-Fi: node scripts/phone.mjs <built viewer> <area> <port> <report.jsonl>
// (the viewer: npx vite build --outDir <folder>). It shares the built page and the area's world, and nothing else, and writes down
// what the phone tells of itself every two seconds: pictures a second, the longest pause, memory, errors.
import { appendFileSync, createReadStream, readFileSync, realpathSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve, sep } from "node:path";
import { gzipSync } from "node:zlib";
import { FEED, Sky } from "../src/planes/findel.ts";
const [dist, area, port, report] = process.argv.slice(2), three = resolve(import.meta.dirname, "../../../data/v2", area, "three");
const world = join(three, JSON.parse(readFileSync(join(three, "current.json"), "utf8")).folder);
// the planes of Findel (v2/docs/specs/extras.md rule 10): PLANES_FEED is for a test's own feed
const sky = new Sky(() => fetch(process.env.PLANES_FEED ?? FEED, { headers: { "User-Agent": "map-build/1.0" }, signal: AbortSignal.timeout(10000) }));
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".webp": "image/webp", ".avif": "image/avif", ".woff2": "font/woff2", ".mp3": "audio/mpeg" };
const TELL = `<script>(()=>{const id=Math.random().toString(36).slice(2,7),E=[];let n=0,last=0,worst=0,drawn=0,s0=performance.now();
addEventListener("error",e=>E.push(String(e.message)));addEventListener("unhandledrejection",e=>E.push(String(e.reason)));
const f=t=>{if(last)worst=Math.max(worst,t-last);last=t;n++;requestAnimationFrame(f)};requestAnimationFrame(f);
const tell=()=>{const h=window.__v2||{},t=performance.now(),W=h.world,d=h.frames||0;let gl="";try{const g=h.comp.gl,x=g.getExtension("WEBGL_debug_renderer_info");gl=g.getParameter(x?x.UNMASKED_RENDERER_WEBGL:g.RENDERER);if(g.isContextLost())E.push("context lost")}catch{}
fetch("/report",{method:"POST",keepalive:true,body:JSON.stringify({id,at:Math.round(t),screen:[innerWidth,innerHeight,devicePixelRatio],open:h.openMs&&Math.round(h.openMs),cars:!!h.vehicles,ticks:Math.round(n*1000/(t-s0)),drawn:Math.round((d-drawn)*1000/(t-s0)),pause:Math.round(worst),scale:h.view&&+h.view.scale.toFixed(3),px:h.comp&&[h.comp.W,h.comp.H],gpuMB:W&&Math.round(W.stats.tilesMB),tri:W&&W.worldStats.triangles,gl,err:h.error||undefined,errors:E.splice(0),ua:navigator.userAgent})}).catch(()=>{});n=0;worst=0;drawn=d;s0=t};
setInterval(tell,2000)})()</script>`;
const send = (root, path, req, res) => {
  const p = resolve(root, "." + path);
  let real; try { real = realpathSync(p); } catch { res.writeHead(404).end(); return; }
  if (!p.startsWith(root + sep) || !statSync(real).isFile()) { res.writeHead(403).end(); return; }
  const type = TYPES[extname(p)] ?? "application/octet-stream", head = { "Content-Type": type, "Cache-Control": /\/(blocks|plan)\//.test(path) ? "max-age=86400" : "no-cache" };
  if (/html|javascript|css|json/.test(type)) {
    let b = readFileSync(real);
    if (type === "text/html") b = Buffer.from(b.toString().replace("<head>", "<head>" + TELL));
    res.writeHead(200, { ...head, "Content-Encoding": "gzip" }).end(gzipSync(b)); return;
  }
  res.writeHead(200, { ...head, "Content-Length": statSync(real).size }); createReadStream(real).pipe(res);
};
createServer((req, res) => {
  let path; try { path = decodeURIComponent(new URL(req.url, "http://x").pathname); } catch { res.writeHead(400).end(); return; }
  if (path === "/report" && req.method === "POST") {
    let b = ""; req.on("data", (c) => { b += c; if (b.length > 20000) req.destroy(); });
    req.on("end", () => { try { appendFileSync(report, JSON.stringify(JSON.parse(b)) + "\n"); } catch { /* not a report */ } res.writeHead(204).end(); }); return;
  }
  if (req.method !== "GET" && req.method !== "HEAD") { res.writeHead(405).end(); return; }
  if (path === "/planes") { sky.now().then((a) => res.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" }).end(JSON.stringify(a)), () => res.writeHead(502).end()); return; }
  if (path.startsWith("/world/x/")) {
    let x; try { x = join(three, "extras", JSON.parse(readFileSync(join(three, "extras", "current.json"), "utf8")).folder); } catch { res.writeHead(404).end(); return; }
    send(x, path.slice(8), req, res); return;
  }
  if (path.startsWith("/world/")) send(world, path.slice(6), req, res); else send(resolve(dist), path === "/" ? "/three.html" : path, req, res);
}).listen(+port, "0.0.0.0", () => console.log(`http://<this computer>:${port}/`));
