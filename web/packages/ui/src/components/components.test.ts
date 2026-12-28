import { createRequire } from "node:module";

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import type { Config } from "tailwindcss";
import resolveConfig from "tailwindcss/resolveConfig";
import { describe, expect, it } from "vitest";

import { Badge } from "./badge";
import { Button } from "./button";
import { Field, type FieldControlProps } from "./field";
import { IconButton } from "./icon-button";
import { Td, Th } from "./table";

const require = createRequire(import.meta.url);
const { preset } = require("../../tailwind.cjs") as { preset: Partial<Config> };

describe("control sizes", () => {
  // `size-control` silently does nothing when only height and width know the name.
  it.each(["minHeight", "height", "width", "size"] as const)("the preset knows them for %s", (property) => {
    const theme = resolveConfig({ content: [], presets: [preset] }).theme as unknown as Record<string, unknown>;
    expect(theme[property]).toMatchObject({ "control-sm": expect.any(String) as string, control: expect.any(String) as string });
  });
});

describe("Field", () => {
  const render = (error: string | null) => {
    const children = (props: FieldControlProps) => createElement("input", props);
    const props = { id: "price", label: "Price", hint: "In ETB", error, required: true, children };
    return renderToStaticMarkup(createElement(Field, props));
  };

  it("ties the label, the hint and the error to the control", () => {
    const html = render("Enter a price.");
    expect(html).toContain('for="price"');
    expect(html).toContain('aria-describedby="price-hint price-error"');
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain('aria-required="true"');
    expect(html).toMatch(/id="price-error"[^>]*role="alert"|role="alert"[^>]*id="price-error"/);
  });

  it("is not invalid without an error", () => {
    const html = render(null);
    expect(html).toContain('aria-describedby="price-hint"');
    expect(html).not.toContain("aria-invalid");
    expect(html).not.toContain('role="alert"');
  });
});

describe("IconButton", () => {
  it("is named by its label and does not submit a form", () => {
    const props = { label: "Close", children: createElement("svg") };
    const html = renderToStaticMarkup(createElement(IconButton, props));
    expect(html).toContain('aria-label="Close"');
    expect(html).toContain('type="button"');
  });
});

describe("Button", () => {
  it("keeps the caller's classes over the variant's", () => {
    const html = renderToStaticMarkup(createElement(Button, { size: "lg", className: "min-h-control-sm" }, "Save"));
    expect(html).toContain("min-h-control-sm");
    expect(html).not.toContain("min-h-control-lg");
  });
});

describe("Badge", () => {
  it("says the status in text and hides the dot from screen readers", () => {
    const props = { tone: "success", children: "Delivered" } as const;
    const html = renderToStaticMarkup(createElement(Badge, props));
    expect(html).toContain("Delivered");
    expect(html).toMatch(/aria-hidden="true"[^>]*bg-success/);
  });
});

describe("table cells", () => {
  it("align amounts and their header alike", () => {
    expect(renderToStaticMarkup(createElement(Th, { numeric: true }, "Total"))).toContain("text-right");
    expect(renderToStaticMarkup(createElement(Td, { numeric: true }, "ETB 1.00"))).toContain("text-right");
  });
});
