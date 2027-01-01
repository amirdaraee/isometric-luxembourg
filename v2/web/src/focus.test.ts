import { strict as assert } from "node:assert";
import { test } from "node:test";
import { FOCUS, focusAt } from "./gl/style.ts";

test("the soft focus is none from afar, grows as one comes near, and stays mild", () => {
  assert.equal(focusAt(0.1), 0); assert.equal(focusAt(FOCUS.from), 0); assert.equal(focusAt(2), 1);
  assert.ok(focusAt(0.6) > 0 && focusAt(0.6) < focusAt(0.9)); assert.ok(FOCUS.radius <= 5);
});
