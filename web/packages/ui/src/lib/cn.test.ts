import { describe, expect, it } from "vitest";

import { cn } from "./cn";

describe("cn", () => {
  it("keeps a token font size and a token color together", () => {
    expect(cn("text-h1", "text-text")).toBe("text-h1 text-text");
  });

  it("lets a later token class of the same group win", () => {
    expect(cn("text-body", "text-caption")).toBe("text-caption");
    expect(cn("rounded-input", "rounded-card")).toBe("rounded-card");
    expect(cn("bg-action", "bg-error")).toBe("bg-error");
  });
});
