// The city's sound in the three.js viewer: real recordings, each from where it happens on the screen (v2/docs/specs/sound.md). Nothing is loaded until the sound is turned on.
// How loud the beds are is sound.ts mix(), as it was; what is new is what they are made of, and the single sounds: a tram that passes, a bell, a bird.
import { mix, strokes, type Mix, type Scene } from "../sound.ts";

export interface Clip { kind: string; file: string; /** seconds */ s: number; /** how loud it is played, 0 to 1 */ gain: number; /** a bed: played on and on */ bed?: boolean }
/** Something on the screen that is heard: which, how far to the left or right (-1 to 1), and how near (0 to 1). */
export interface Source { kind: string; pan: number; loud: number }
export interface Heard extends Scene { storm: boolean; snow: boolean; from: Source[] }

export const REST_S = 60;         // no single sound comes again within this
const CROSS_S = 4;                // a bed's end runs into its next beginning for so long
/** Which clip of a kind may be played now: the one longest silent, or none. `last`: when each began (s). */
export function pickClip(clips: Clip[], kind: string, last: Map<string, number>, t: number): Clip | null {
  const free = clips.filter((c) => c.kind === kind && !c.bed && t - (last.get(c.file) ?? -Infinity) >= REST_S + c.s);
  return free.sort((a, b) => (last.get(a.file) ?? -Infinity) - (last.get(b.file) ?? -Infinity))[0] ?? null;
}
/** The birds that may sing: in spring's and early summer's first and last light the blackbird, by night the owl, the sparrow all year. */
export function birds(s: Scene): string[] {
  const out: string[] = [];
  if (s.el < -6) return s.share.trees > 0.08 ? ["owl"] : [];
  if (s.month >= 3 && s.month <= 7 && s.el < 14) out.push("blackbird");
  if (s.month >= 1 && s.month <= 6) out.push("tit");
  out.push("sparrow");
  return out;
}
/** How loud each bed is for what is seen. */
export function beds(s: Heard): Record<string, number> {
  const m: Mix = mix(s), near = Math.max(0, Math.min(1, (Math.log2(Math.max(s.pxPerM, 0.05)) + 2) / 5)), by = (k: string) => Math.max(0, ...s.from.filter((x) => x.kind === k).map((x) => x.loud));
  const awake = s.hour > 8 && s.hour < 23 ? 1 : s.hour > 7 ? 0.4 : 0;
  return { wind: Math.max(0, m.wind - 0.12) * (s.snow ? 1 : 0.8), traffic: m.city * (s.snow ? 0.5 : 1), river: Math.max(m.water, by("fountain") * near * 0.7), rain: s.snow ? 0 : m.rain, crickets: m.crickets, crowd: by("crowd") * awake * (1 - 0.8 * m.rain) * near };
}

interface Live { kind: string; src: AudioBufferSourceNode; gain: GainNode; pan: StereoPannerNode; base: number }
export class Recorded {
  private ac: AudioContext | null = null;
  master: GainNode | null = null;
  volume = 0.5;
  level: Record<string, number> = {};
  /** what has been played, for the checks: [kind, second] */
  played: [string, number][] = [];
  private bedGain = new Map<string, GainNode>();
  private buffers = new Map<string, Promise<AudioBuffer | null>>();
  private last = new Map<string, number>();
  private live: Live[] = [];
  private nextBird = 0; private nextThunder = 0; private struck = -1;
  private readonly clips: Clip[]; private readonly url: (file: string) => string;
  constructor(clips: Clip[], url: (file: string) => string) { this.clips = clips; this.url = url; }

  get on(): boolean { return !!this.ac && this.ac.state === "running"; }
  async start() {
    if (!this.ac) {
      this.ac = new AudioContext();
      this.master = this.ac.createGain(); this.master.gain.value = this.volume;
      const soft = this.ac.createDynamicsCompressor(); this.master.connect(soft).connect(this.ac.destination);       // (many at once are never harsh)
    }
    await this.ac.resume();
  }
  async stop() { await this.ac?.suspend(); }

  private load(file: string): Promise<AudioBuffer | null> {
    let b = this.buffers.get(file);
    if (!b) {
      b = fetch(this.url(file)).then((r) => r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))).then((a) => this.ac!.decodeAudioData(a)).catch(() => { setTimeout(() => this.buffers.delete(file), 30000); return null; });
      this.buffers.set(file, b);
    }
    return b;
  }
  /** A bed: begun somewhere in its midst, its end faded into the next recording's beginning (its own, where there is one only). */
  private async bed(kind: string, g: GainNode) {
    const all = (await Promise.all(this.clips.filter((c) => c.bed && c.kind === kind).map((c) => this.load(c.file)))).filter((b): b is AudioBuffer => !!b), ac = this.ac!;
    if (!all.length) { this.bedGain.delete(kind); return; }
    let turn = 0;
    const go = (at: number, from: number) => {
      const b = all[turn++ % all.length];
      const s = ac.createBufferSource(), f = ac.createGain(), end = at + b.duration - from;
      s.buffer = b; s.connect(f).connect(g);
      f.gain.setValueAtTime(0, at); f.gain.linearRampToValueAtTime(1, at + CROSS_S); f.gain.setValueAtTime(1, end - CROSS_S); f.gain.linearRampToValueAtTime(0, end);
      s.start(at, from);
      s.onended = () => s.disconnect();
      setTimeout(function wait() { if (ac.currentTime > end - CROSS_S - 2) go(end - CROSS_S, 0); else setTimeout(wait, 1000); }, 1000);
    };
    go(ac.currentTime + 0.05, Math.random() * all[0].duration * 0.5);
  }
  private async once(kind: string, loud: number, pan: number, c = pickClip(this.clips, kind, this.last, this.ac!.currentTime), at = 0) {
    if (!c) return;
    const ac = this.ac!;
    this.last.set(c.file, ac.currentTime);
    const b = await this.load(c.file);
    if (!b) return;
    const src = ac.createBufferSource(), gain = ac.createGain(), p = ac.createStereoPanner();
    src.buffer = b; gain.gain.value = loud * c.gain; p.pan.value = pan;
    src.connect(gain).connect(p).connect(this.master!);
    src.start(ac.currentTime + at);
    this.played.push([kind, ac.currentTime + at]);
    const l: Live = { kind, src, gain, pan: p, base: c.gain };
    this.live.push(l);
    src.onended = () => { this.live = this.live.filter((x) => x !== l); p.disconnect(); };
  }

  /** What is seen now, once a second. */
  update(s: Heard) {
    if (!this.on) return;
    const ac = this.ac!, t = ac.currentTime;
    this.level = beds(s);
    for (const [k, v] of Object.entries(this.level)) {
      const c = this.clips.find((x) => x.bed && x.kind === k);
      if (!c) continue;
      let g = this.bedGain.get(k);
      if (!g) {
        if (v < 0.03) continue;                     // (a bed never heard is never loaded)
        g = ac.createGain(); g.gain.value = 0; g.connect(this.master!); this.bedGain.set(k, g);
        void this.bed(k, g);
      }
      g.gain.setTargetAtTime(v * c.gain, t, 1.2);
    }
    // what passes is heard from where it is, for as long as it is there
    for (const kind of ["tram", "train", "plane"]) {
      const x = s.from.filter((y) => y.kind === kind).sort((a, b) => b.loud - a.loud)[0], l = this.live.find((y) => y.kind === kind);
      if (l) { l.gain.gain.setTargetAtTime((x?.loud ?? 0) * l.base, t, x ? 0.6 : 1.5); if (x) l.pan.pan.setTargetAtTime(x.pan, t, 0.6); }
      else if (x && x.loud > 0.12) void this.once(kind, x.loud, x.pan);
    }
    const calls = birds(s), m = mix(s), loud = s.el < -6 ? 0.5 : m.birds;
    if (calls.length && loud > 0.12 && t >= this.nextBird) { this.nextBird = t + 7 + Math.random() * 14; void this.once(calls[Math.floor(Math.random() * calls.length)], loud * (0.5 + Math.random() * 0.5), Math.random() * 1.4 - 0.7); }
    if (s.storm && t >= this.nextThunder) { this.nextThunder = t + 18 + Math.random() * 30; void this.once("thunder", 0.9, Math.random() - 0.5); }
    // the hour, struck on a real bell: louder the nearer the cathedral is
    const h = Math.floor(s.hour + 1e-6), n = strokes(s.hour), bell = s.from.find((x) => x.kind === "bell"), c = this.clips.find((x) => x.kind === "bell");
    if (c && bell && n && (s.hour - h) * 60 < 0.5 && this.struck !== h) {
      this.struck = h;
      for (let i = 0; i < n; i++) void this.once("bell", bell.loud, bell.pan, c, 0.3 + i * 2.6);
      const all = this.clips.find((x) => x.kind === "peal");                     // (at noon and at seven in the evening all the bells, after the strokes)
      if (all && (h === 12 || h === 19)) void this.once("peal", bell.loud * 0.8, bell.pan, all, 2 + n * 2.6);
    }
  }
}
