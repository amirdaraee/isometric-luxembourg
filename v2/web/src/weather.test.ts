import test from "node:test";
import assert from "node:assert/strict";
import { fromOpenMeteo, kindOfCode, live, parseWeather, picked } from "./weather.ts";

test("the WMO codes as the map's weathers", () => {
  assert.deepEqual([0, 1, 2, 3, 45, 48, 51, 55, 61, 65, 71, 75, 80, 85, 95, 99].map(kindOfCode),
    ["clear", "clear", "cloudy", "cloudy", "fog", "fog", "drizzle", "drizzle", "rain", "rain", "snow", "snow", "rain", "snow", "storm", "storm"]);
});

test("Open-Meteo's reading as the map's weather", () => {
  // Luxembourg on 3 Dec 2026 at 22:00, as the service gave it
  const w = fromOpenMeteo({ temperature_2m: 5.7, precipitation: 0.05, rain: 0.05, showers: 0, snowfall: 0, weather_code: 51, cloud_cover: 100,
    wind_speed_10m: 2.5, wind_direction_10m: 33, snow_depth: 0, visibility: 4620 });
  assert.equal(w.kind, "drizzle");
  assert.equal(w.cloud, 1);
  assert.ok(w.rain >= 0.25 && w.rain < 0.5 && w.snowfall === 0 && !w.snowLies);
  assert.ok(w.fog > 0 && w.fog < 0.1);                       // 4.6 km: a little haze
  assert.ok(w.wind[0] < 0 && w.wind[1] < 0);                  // from the north-east: to the south-west
  assert.equal(w.label, "drizzle, 6 °C");
  // snow lying from yesterday, a clear sky today: it still lies, nothing falls
  const s = fromOpenMeteo({ weather_code: 0, cloud_cover: 5, snow_depth: 0.04, snowfall: 0 });
  assert.ok(s.kind === "clear" && s.snowLies && s.snowfall === 0 && s.cloud === 0.05);
  const f = fromOpenMeteo({ weather_code: 73, snowfall: 0.6 });
  assert.ok(f.kind === "snow" && f.snowLies && f.snowfall >= 0.35);
});

test("a weather picked by hand, and the address's", () => {
  assert.equal(picked("clear").cloud, 0);
  assert.ok(picked("snow").snowLies && picked("rain").rain > 0 && !picked("rain").snowLies);
  assert.equal(parseWeather(null), null);
  assert.equal(parseWeather(""), "live");
  assert.equal(parseWeather("storm"), "storm");
  assert.equal(parseWeather("hail"), null);
});

test("the live weather is asked for once in a while, and nothing is shown when it cannot be had", async () => {
  const store = new Map<string, string>();
  (globalThis as any).localStorage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); } };
  let asked = 0;
  const ok = (async () => { asked++; return { ok: true, json: async () => ({ current: { weather_code: 63, rain: 2, cloud_cover: 100 } }) }; }) as any;
  assert.equal((await live(ok, 1000))!.kind, "rain");
  assert.equal((await live(ok, 1000 + 60_000))!.kind, "rain");
  assert.equal(asked, 1);                                     // kept for fifteen minutes
  await live(ok, 1000 + 16 * 60_000);
  assert.equal(asked, 2);
  store.clear();
  assert.equal(await live((async () => { throw new Error("offline"); }) as any, 0), null);
  assert.equal(await live((async () => ({ ok: false })) as any, 0), null);
  delete (globalThis as any).localStorage;
});
