import { describe, it, expect } from "vitest";
import { estimate } from "./types";
import trial from "./trial.json";
const status = { codex: true, deepseek: true, kimi: true, origin: "stub" };
describe("model routing preview", () => {
  it("runs simple or economic jobs once", () => {
    expect(
      estimate("auto", "balanced", "简述关键观点", 0, status, false),
    ).toEqual([]);
    expect(estimate("auto", "economy", "反例", 3, status, false)).toEqual([]);
  });
  it("supports independent and manual review", () => {
    expect(estimate("auto", "balanced", "反例", 2, status, false)).toEqual([
      "kimi",
      "deepseek",
    ]);
    expect(estimate("both", "economy", "", 0, status, false)).toEqual([
      "deepseek",
      "kimi",
    ]);
  });
  it("excludes missing providers but keeps demos available", () => {
    const missing = { ...status, kimi: false };
    expect(estimate("auto", "deep", "", 2, missing, false)).toEqual([
      "deepseek",
    ]);
    expect(estimate("auto", "deep", "", 2, missing, true)).toHaveLength(2);
  });
  it("keeps the replay billing count in sync", () => {
    expect(
      trial.steps.reduce((sum, s) => sum + s.tokens.input + s.tokens.output, 0),
    ).toEqual(610);
  });
});
