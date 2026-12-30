// The three.js viewer's page (three.html, v2/docs/specs/three-viewer.md): today's viewer (main.ts) over the world.
import { failed, main } from "../main.ts";
import { WorldCompositor } from "./world.ts";

main((canvas, idx) => new WorldCompositor(canvas, idx)).catch(failed);
