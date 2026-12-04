// The weather (layer 11): the city's own weather now, or one picked (the owner, 3 Dec 2026, asked whether snow should
// lie from December to February by default: "no I want live weather with the ability to switch").
//
// Live: the weather at the city's middle now, from Open-Meteo (open-meteo.com, free for non-commercial use, data
// CC BY 4.0: credited in the panel), asked once on load and every LIVE_MS after, and kept in the browser for
// LIVE_MS so a reload does not ask again. Live weather is for the map of today only: a date or an hour picked shows
// the day as it is drawn (clear), unless a weather is picked too. A test's browser (navigator.webdriver) and
// ?nosim never ask: the checks see the same map every time.
//
// What a weather does (the light pass, gl/shaders.ts, and the precipitation pass): clouds take the sun's direct
// light and its shadows away and grey the colours; rain wets the ground (darker, a little blue) and falls in
// streaks; snow falls in flakes and lies where it has fallen; fog fills the valleys first.

export type WeatherKind = "clear" | "cloudy" | "fog" | "drizzle" | "rain" | "snow" | "storm";
export const KINDS: WeatherKind[] = ["clear", "cloudy", "fog", "drizzle", "rain", "snow", "storm"];

export interface Weather {
  kind: WeatherKind;
  cloud: number;        // 0 clear sky to 1 overcast
  rain: number;         // 0 to 1: how hard it rains (streaks, wet ground)
  snowfall: number;     // 0 to 1: how hard it snows (flakes)
  snowLies: boolean;    // snow on the ground
  fog: number;          // 0 to 1
  wind: [number, number];   // where the wind blows to (E, N), metres a second
  temp?: number;        // °C (live only)
  label: string;        // what the panel says
}

export const LIVE_MS = 15 * 60 * 1000;
export const CITY = { lat: 49.6106, lon: 6.1319 };   // Luxembourg's Ville Haute

/** A weather picked by hand: each kind at a typical strength. */
export function picked(kind: WeatherKind): Weather {
  const W: Record<WeatherKind, Omit<Weather, "kind" | "label">> = {
    clear: { cloud: 0, rain: 0, snowfall: 0, snowLies: false, fog: 0, wind: [0, 0] },
    cloudy: { cloud: 0.85, rain: 0, snowfall: 0, snowLies: false, fog: 0, wind: [1.5, 0.5] },
    fog: { cloud: 0.9, rain: 0, snowfall: 0, snowLies: false, fog: 0.8, wind: [0, 0] },
    drizzle: { cloud: 0.95, rain: 0.3, snowfall: 0, snowLies: false, fog: 0.15, wind: [1, 0.5] },
    rain: { cloud: 1, rain: 0.75, snowfall: 0, snowLies: false, fog: 0.1, wind: [2.5, 1] },
    snow: { cloud: 0.9, rain: 0, snowfall: 0.7, snowLies: true, fog: 0.1, wind: [1, 0.3] },
    storm: { cloud: 1, rain: 1, snowfall: 0, snowLies: false, fog: 0.15, wind: [7, 2] },
  };
  return { kind, label: kind, ...W[kind] };
}

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));

/** WMO weather codes (Open-Meteo's weather_code) as a kind. */
export function kindOfCode(code: number): WeatherKind {
  if (code >= 95) return "storm";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return "rain";
  if (code >= 51 && code <= 57) return "drizzle";
  if (code === 45 || code === 48) return "fog";
  if (code >= 2) return "cloudy";
  return "clear";
}

/** Open-Meteo's "current" block as the map's weather. */
export function fromOpenMeteo(c: { weather_code: number; cloud_cover?: number; precipitation?: number; rain?: number; showers?: number;
  snowfall?: number; snow_depth?: number; visibility?: number; wind_speed_10m?: number; wind_direction_10m?: number; temperature_2m?: number }): Weather {
  const kind = kindOfCode(c.weather_code);
  const wet = (c.rain ?? 0) + (c.showers ?? 0);
  const rain = kind === "rain" || kind === "storm" || kind === "drizzle"
    ? clamp01(Math.max(kind === "drizzle" ? 0.25 : 0.5, wet / 4)) * (kind === "storm" ? 1.3 : 1) : 0;
  const snowfall = kind === "snow" ? clamp01(Math.max(0.35, (c.snowfall ?? 0) / 1.5)) : 0;
  // fog from the code, and from the distance one sees (under 1 km: fog; under 5 km: haze)
  const vis = c.visibility ?? 50000;
  const fog = Math.max(kind === "fog" ? 0.8 : 0, clamp01((5000 - vis) / 4500) * 0.7);
  // the wind blows from wind_direction_10m (degrees from north, clockwise)
  const v = (c.wind_speed_10m ?? 0) / 3.6, a = ((c.wind_direction_10m ?? 0) * Math.PI) / 180;
  const cloud = clamp01(Math.max((c.cloud_cover ?? 0) / 100, kind === "clear" ? 0 : 0.5));
  const t = c.temperature_2m;
  return {
    kind, cloud, rain: clamp01(rain), snowfall, fog,
    snowLies: (c.snow_depth ?? 0) >= 0.01 || snowfall > 0,
    wind: [-Math.sin(a) * v, -Math.cos(a) * v],
    temp: t,
    label: `${kind}${t !== undefined ? `, ${Math.round(t)} °C` : ""}`,
  };
}

/** The live weather: from the browser's store while fresh, else asked for. Null when it cannot be had. */
export async function live(fetchFn: typeof fetch = fetch, nowMs = Date.now()): Promise<Weather | null> {
  const KEY = "isolux.weather.v1";
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? "null");
    if (s && nowMs - s.at < LIVE_MS && s.w) return s.w as Weather;
  } catch { /* no store: ask */ }
  const vars = "temperature_2m,precipitation,rain,showers,snowfall,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m,snow_depth,visibility";
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${CITY.lat}&longitude=${CITY.lon}&current=${vars}&timezone=Europe%2FLuxembourg`;
  try {
    const r = await fetchFn(url);
    if (!r.ok) return null;
    const j = await r.json();
    if (!j?.current || typeof j.current.weather_code !== "number") return null;
    const w = fromOpenMeteo(j.current);
    try { localStorage.setItem(KEY, JSON.stringify({ at: nowMs, w })); } catch { /* no store */ }
    return w;
  } catch {
    return null;
  }
}

/** ?weather: "live" (the default where live weather may be asked for), or a kind. */
export function parseWeather(v: string | null): WeatherKind | "live" | null {
  if (v === null) return null;
  if (v === "" || v === "live") return "live";
  return (KINDS as string[]).includes(v) ? v as WeatherKind : null;
}
