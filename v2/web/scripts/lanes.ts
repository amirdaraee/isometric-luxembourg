// How far the traffic's lanes are moved apart (sim/traffic.ts spread), worked out once and kept in a world's packed
// streets: node --experimental-strip-types scripts/lanes.ts <world>   (v2/three/light_files.py lanes)
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { deflateSync, inflateSync } from "node:zlib";
import { Vehicles, unpackStreets } from "../src/vehicles.ts";

const W = process.argv[2], J = (f: string) => JSON.parse(readFileSync(join(W, f), "utf8"));
const file = join(W, "vehicles.json.z"), kept = JSON.parse(inflateSync(readFileSync(file)).toString()), idx = J("index.json");
delete kept.spread;
const [e0, n0] = kept.origin_en, v = new Vehicles(unpackStreets(kept), J("transit.json"), 1, idx.polygon_en.map(([e, n]: number[]) => [e - e0, n - n0]));
kept.spread = v.traffic.spreadFound;
writeFileSync(file, deflateSync(JSON.stringify(kept), { level: 9 }));
console.log("streets moved over", kept.spread.over.length, "of", kept.spread.lanes, "lanes");
