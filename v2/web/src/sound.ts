// The city's sound (the owner, 4 Dec 2026: "I want some dynamic ambient sound"; asked, they chose sound made in the
// browser): nothing is downloaded, every sound is made by the Web Audio API from noise and tones, and each follows what
// the map shows. Off until the reader turns it on (a browser plays nothing before a click anyway).
//
//   wind      noise through a band that wanders, louder with the weather's wind and from afar
//   city      a low hum of traffic, by the hour's traffic and the streets on screen; quieter from afar
//   water     the rivers' rush where water is on screen, near
//   rain      a hiss while it rains
//   birds     chirps now and then by day, more where there are trees
//   crickets  on a summer's night, in the green
//   bells     the hour struck by a church bell, from 7 to 22

export interface Scene {
  pxPerM: number;     // CSS px a metre on screen: how near
  hour: number;       // Luxembourg time, 0 to 24
  el: number;         // the sun's height (degrees)
  month: number;      // 1 to 12
  wind: number;       // m/s
  rain: number;       // 0 to 1
  traffic: number;    // the hour's traffic, 0 to 1 (vehicles.ts busyAt)
  share: { water: number; trees: number; streets: number; green: number };   // what the screen shows, 0 to 1 each
}

export interface Mix { wind: number; city: number; water: number; rain: number; birds: number; crickets: number }

const clamp = (v: number) => Math.max(0, Math.min(1, v));

/** How loud each sound is for a scene (0 to 1 each; the master volume is apart). */
export function mix(s: Scene): Mix {
  const near = clamp((Math.log2(Math.max(s.pxPerM, 0.05)) + 2) / 5);   // 0 from afar (0.25 px a metre), 1 near (8)
  const day = clamp((s.el + 4) / 10);
  const summer = s.month >= 5 && s.month <= 9 ? 1 : 0;
  return {
    wind: clamp(0.18 + 0.1 * s.wind) * (0.55 + 0.45 * (1 - near)),
    city: clamp(0.2 + 0.8 * s.traffic) * (0.25 + 0.75 * clamp(s.share.streets * 3)) * (0.5 + 0.5 * near),
    water: clamp(s.share.water * 6) * near,
    rain: clamp(s.rain),
    birds: day * clamp(0.25 + s.share.trees * 2) * (0.35 + 0.65 * near) * (1 - 0.7 * clamp(s.rain * 2)),
    crickets: summer * (1 - day) * clamp(s.share.green * 3) * near,
  };
}

/** Whether the bells strike at `hour` (Luxembourg time), and how many strokes: on the hour from 7 to 22, the hour's
 * number on a twelve-hour clock. */
export function strokes(hour: number): number {
  const h = Math.floor(hour + 1e-6);
  return h >= 7 && h <= 22 ? ((h + 11) % 12) + 1 : 0;
}

/** The sound engine: a graph of noise sources and filters, its levels set from mix() as the view changes. */
export class Ambience {
  private ac: AudioContext | null = null;
  master: GainNode | null = null;
  private g: Record<keyof Mix, GainNode> | null = null;
  private windBand: BiquadFilterNode | null = null;
  private nextChirp = 0;
  private nextCricket = 0;
  private struck = -1;
  level: Mix = { wind: 0, city: 0, water: 0, rain: 0, birds: 0, crickets: 0 };
  volume = 0.5;

  get on(): boolean { return !!this.ac && this.ac.state === "running"; }

  /** Start (from a click: a browser lets a page make sound only after one). */
  async start() {
    if (!this.ac) this.build();
    await this.ac!.resume();
  }

  async stop() { if (this.ac) await this.ac.suspend(); }

  private noise(ac: AudioContext, brown = false): AudioBufferSourceNode {
    const n = ac.sampleRate * 4, b = ac.createBuffer(1, n, ac.sampleRate), d = b.getChannelData(0);
    let last = 0;
    for (let i = 0; i < n; i++) {
      const w = Math.random() * 2 - 1;
      if (brown) { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else d[i] = w;
    }
    const src = ac.createBufferSource();
    src.buffer = b; src.loop = true; src.start();
    return src;
  }

  private build() {
    const ac = new AudioContext();
    this.ac = ac;
    this.master = ac.createGain();
    this.master.gain.value = this.volume;
    this.master.connect(ac.destination);
    const gain = () => { const x = ac.createGain(); x.gain.value = 0; x.connect(this.master!); return x; };
    this.g = { wind: gain(), city: gain(), water: gain(), rain: gain(), birds: gain(), crickets: gain() };
    // wind: white noise through a band that wanders slowly
    const wb = ac.createBiquadFilter();
    wb.type = "bandpass"; wb.frequency.value = 420; wb.Q.value = 0.9;
    this.noise(ac).connect(wb).connect(this.g.wind);
    this.windBand = wb;
    // city: brown noise, low
    const cl = ac.createBiquadFilter();
    cl.type = "lowpass"; cl.frequency.value = 220;
    const cg = ac.createGain(); cg.gain.value = 0.9;
    this.noise(ac, true).connect(cl).connect(cg).connect(this.g.city);
    // water: noise in the middle band, its level shaken fast (the river's rush and its bubbling)
    const wf = ac.createBiquadFilter();
    wf.type = "bandpass"; wf.frequency.value = 1400; wf.Q.value = 0.6;
    const shake = ac.createGain(); shake.gain.value = 0.6;
    const lfo = ac.createOscillator(); lfo.frequency.value = 7.3;
    const lfoG = ac.createGain(); lfoG.gain.value = 0.25;
    lfo.connect(lfoG).connect(shake.gain); lfo.start();
    this.noise(ac).connect(wf).connect(shake).connect(this.g.water);
    // rain: high noise
    const rf = ac.createBiquadFilter();
    rf.type = "highpass"; rf.frequency.value = 2500;
    const rg = ac.createGain(); rg.gain.value = 0.45;
    this.noise(ac).connect(rf).connect(rg).connect(this.g.rain);
  }

  /** A bird's chirp: a quick sweep of a tone, a few in a phrase. */
  private chirp(t: number) {
    const ac = this.ac!, n = 2 + Math.floor(Math.random() * 4), f0 = 2600 + Math.random() * 2200;
    for (let i = 0; i < n; i++) {
      const o = ac.createOscillator(), a = ac.createGain(), s = t + i * (0.09 + Math.random() * 0.05);
      o.type = "sine";
      o.frequency.setValueAtTime(f0 * (0.9 + Math.random() * 0.2), s);
      o.frequency.exponentialRampToValueAtTime(f0 * (1.25 + Math.random() * 0.3), s + 0.06);
      a.gain.setValueAtTime(0, s);
      a.gain.linearRampToValueAtTime(0.12, s + 0.01);
      a.gain.exponentialRampToValueAtTime(0.001, s + 0.08);
      o.connect(a).connect(this.g!.birds);
      o.start(s); o.stop(s + 0.1);
    }
  }

  /** A cricket's trill: a train of short pulses of a high tone. */
  private cricket(t: number) {
    const ac = this.ac!, f = 4300 + Math.random() * 600;
    for (let i = 0; i < 6; i++) {
      const o = ac.createOscillator(), a = ac.createGain(), s = t + i * 0.045;
      o.frequency.value = f;
      a.gain.setValueAtTime(0, s);
      a.gain.linearRampToValueAtTime(0.05, s + 0.005);
      a.gain.linearRampToValueAtTime(0, s + 0.03);
      o.connect(a).connect(this.g!.crickets);
      o.start(s); o.stop(s + 0.04);
    }
  }

  /** A church bell's stroke: inharmonic partials, each fading at its own pace. */
  private bell(t: number, k = 1) {
    const ac = this.ac!, f = 196 * k;
    for (const [r, a0, d] of [[0.5, 0.25, 4.0], [1, 0.4, 3.0], [1.19, 0.18, 2.4], [1.5, 0.15, 2.0], [2, 0.12, 1.6], [2.74, 0.08, 1.2]]) {
      const o = ac.createOscillator(), a = ac.createGain();
      o.frequency.value = f * r;
      a.gain.setValueAtTime(0, t);
      a.gain.linearRampToValueAtTime(a0 * 0.35, t + 0.01);
      a.gain.exponentialRampToValueAtTime(0.0005, t + d);
      o.connect(a).connect(this.master!);
      o.start(t); o.stop(t + d + 0.1);
    }
  }

  /** Set the levels for a scene, now and then (once a second is plenty), and play what falls due. */
  update(s: Scene) {
    if (!this.on || !this.g) return;
    const ac = this.ac!, t = ac.currentTime, m = mix(s);
    this.level = m;
    for (const k of Object.keys(m) as (keyof Mix)[]) {
      const base = k === "birds" || k === "crickets" ? 1 : k === "rain" ? 0.5 : k === "city" ? 0.35 : 0.3;
      this.g[k].gain.setTargetAtTime(m[k] * base, t, 1.2);
    }
    this.windBand!.frequency.setTargetAtTime(300 + 250 * Math.random() + 30 * s.wind, t, 2.0);
    if (m.birds > 0.05 && t >= this.nextChirp) { this.chirp(t + 0.05); this.nextChirp = t + 0.6 + Math.random() * 5 / (0.3 + m.birds); }
    if (m.crickets > 0.05 && t >= this.nextCricket) { this.cricket(t + 0.05); this.nextCricket = t + 0.4 + Math.random() * 1.2; }
    const h = Math.floor(s.hour + 1e-6), n = strokes(s.hour), mins = (s.hour - h) * 60;
    if (n && mins < 0.5 && this.struck !== h) {
      this.struck = h;
      for (let i = 0; i < n; i++) this.bell(t + 0.2 + i * 2.2);
    }
  }
}
