import { describe, expect, it } from "vitest";

import { parseEtb, santimToInput } from "./money";

describe("parseEtb", () => {
  it.each([
    ["250", 25000],
    ["250.5", 25050],
    ["250.50", 25050],
    ["250,05", 25005],
    [" 0.99 ", 99],
    ["9999999.99", 999999999],
  ])("%s -> %i santim", (input, santim) => {
    expect(parseEtb(input)).toBe(santim);
  });

  it.each(["", "abc", "1.234", "-5", "1e3", "12345678", "1.", ".5", "1 000"])("rejects %j", (input) => {
    expect(parseEtb(input)).toBeNull();
  });

  it("never loses a santim to floating point", () => {
    expect(parseEtb("0.29")).toBe(29);
    expect(parseEtb("1.13")).toBe(113);
  });
});

describe("santimToInput", () => {
  it.each([
    [25050, "250.50"],
    [5, "0.05"],
    [0, "0.00"],
  ])("%i -> %s", (santim, text) => {
    expect(santimToInput(santim)).toBe(text);
  });
});
