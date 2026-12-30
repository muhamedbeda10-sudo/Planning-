import assert from "node:assert/strict";
import test from "node:test";
import { lookFaults, lookLeft } from "hadi-ui";
import { look } from "./look.ts";

test("ATC's look: no colour is left to the library, light or dark", () => assert.deepEqual(lookLeft(look), []));
test("ATC's look: every colour can be read on its ground, light and dark", () => assert.deepEqual(lookFaults(look), []));
