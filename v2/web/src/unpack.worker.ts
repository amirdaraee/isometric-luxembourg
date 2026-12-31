// Unpacks a data tile off the page's thread (data.ts fetchBin): inflate, then undo the per-byte row delta of
// pack_bin. A tile's 1 MB loop, or the shadow map's 16 MB, on the page's thread stopped a frame (the owner,
// 3 Dec 2026: "it stutters").
import { undelta } from "./delta.ts";
import { retry } from "./loadq.ts";
import { shape, type Shape } from "./three/unblock.ts";

// With a url the worker fetches it too (the three.js viewer): each step on the page's thread waited for the picture being drawn.
self.onmessage = async (e: MessageEvent<{ id: number; buf?: ArrayBuffer; url?: string; rows: number; bpp: number; as?: Shape | "image" }>) => {
  const { id, url, rows, bpp, as } = e.data;
  let buf = e.data.buf;
  try {
    if (url) {
      const r = await retry(() => fetch(url));
      if (!r.ok) {
        if (as && as !== "image") throw new Error(`${url}: ${r.status}`);
        (self as unknown as Worker).postMessage({ id, out: null }); return;
      }
      if (as === "image") {
        const img = await createImageBitmap(await r.blob(), { premultiplyAlpha: "none", colorSpaceConversion: "none" });
        (self as unknown as Worker).postMessage({ id, out: img }, [img]); return;
      }
      buf = await r.arrayBuffer();
    }
    const ds = new DecompressionStream("deflate");
    const out = new Uint8Array(await new Response(new Blob([buf!]).stream().pipeThrough(ds)).arrayBuffer());
    if (as && as !== "image") {                                                    // a block of the three.js viewer
      if (out.length !== rows * bpp) throw new Error("damaged block");
      const made = shape(as, out.buffer);
      (self as unknown as Worker).postMessage({ id, out: made }, Object.values(made).filter(ArrayBuffer.isView).map((a) => a.buffer as ArrayBuffer));
      return;
    }
    undelta(out, rows, bpp);
    (self as unknown as Worker).postMessage({ id, out }, [out.buffer]);
  } catch (err) {
    (self as unknown as Worker).postMessage({ id, error: String(err) });
  }
};
