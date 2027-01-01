// The planes of Findel as a small service for the published map (v2/docs/specs/extras.md rule 10): one place in the world asks adsb.lol, all who look share its answer.
// Not put online yet. Try it: cd v2/planes && npx wrangler dev. A key, if there is one: npx wrangler secret put ADSB_KEY.
import { DurableObject } from "cloudflare:workers";
import { FEED, Sky, type Reply } from "../web/src/planes/findel.ts";

interface Env { SKY: DurableObjectNamespace<FindelSky>; ADSB_KEY?: string; ORIGINS: string }

export class FindelSky extends DurableObject<Env> {
  private sky = new Sky(() => fetch(FEED, { headers: { "User-Agent": "map-build/1.0", ...(this.env.ADSB_KEY ? { "x-api-key": this.env.ADSB_KEY } : {}) }, signal: AbortSignal.timeout(10_000) }));
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    // it may be put away while nobody looks: when it may ask again is kept, or each waking would ask anew
    void ctx.blockConcurrencyWhile(async () => { const s = await ctx.storage.get<string>("sky"); if (s) this.sky.load(s); });
    this.sky.keep = (s) => { void ctx.storage.put("sky", s); };
  }
  now(): Promise<Reply> { return this.sky.now(); }
}

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const from = req.headers.get("Origin") ?? "", head: Record<string, string> = { "Cache-Control": "no-store", Vary: "Origin", ...(env.ORIGINS.split(" ").includes(from) ? { "Access-Control-Allow-Origin": from } : {}) };
    if (new URL(req.url).pathname !== "/planes") return new Response(null, { status: 404 });
    if (req.method !== "GET") return new Response(null, { status: 405 });
    return Response.json(await env.SKY.getByName("findel").now(), { headers: head });
  },
} satisfies ExportedHandler<Env>;
