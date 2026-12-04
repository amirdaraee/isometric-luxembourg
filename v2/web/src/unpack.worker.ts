// Unpacks a data tile off the page's thread (data.ts fetchBin): inflate, then undo the per-byte row delta of
// pack_bin. A tile's 1 MB loop, or the shadow map's 16 MB, on the page's thread stopped a frame (the owner,
// 3 Dec 2026: "it stutters").
import { undelta } from "./delta.ts";

self.onmessage = async (e: MessageEvent<{ id: number; buf: ArrayBuffer; rows: number; bpp: number }>) => {
  const { id, buf, rows, bpp } = e.data;
  try {
    const ds = new DecompressionStream("deflate");
    const out = new Uint8Array(await new Response(new Blob([buf]).stream().pipeThrough(ds)).arrayBuffer());
    undelta(out, rows, bpp);
    (self as unknown as Worker).postMessage({ id, out }, [out.buffer]);
  } catch (err) {
    (self as unknown as Worker).postMessage({ id, error: String(err) });
  }
};
