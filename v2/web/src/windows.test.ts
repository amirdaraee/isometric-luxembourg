import { test } from "node:test";
import assert from "node:assert/strict";
import { visiblePages } from "./windows.ts";

test("windows across a page edge stay visible and overview draws no individual panes", () => {
  const grid = { side: 4096, pages: ["0_0", "1_0", "2_0", "0_1"] };
  assert.deepEqual(visiblePages(grid, 3990, 1000, 50, 50), ["0_0", "1_0"]);
  assert.deepEqual(visiblePages(grid, 2000, 2000, 30000, 20000), []);
});
