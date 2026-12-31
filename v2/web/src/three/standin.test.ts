import assert from "node:assert/strict";
import { test } from "node:test";
import { squareOf, waiting, waits } from "./standin.ts";

test("a near block's square in its far block", () => {
  assert.deepEqual(squareOf([74496, 71616]), { far: "145_139", cell: 7 * 8 + 4 });
  assert.deepEqual(squareOf([-64, 0]), { far: "-1_0", cell: 7 });
});

test("a square waits while any of its blocks does, and no other", () => {
  const w = waiting([{ o: [0, 0], there: true }, { o: [0, 0], there: false }, { o: [64, 0], there: true }, { o: [448, 448], there: false }, { o: [448, 192], there: false }]);
  assert.deepEqual([...w.keys()], ["0_0"]);
  const m = w.get("0_0");
  assert.deepEqual([...Array(64).keys()].filter((c) => waits(m, c)), [0, 31, 63]);
  assert.equal(waits(w.get("1_0"), 0), false);
});
