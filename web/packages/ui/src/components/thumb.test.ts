import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Thumb, type ThumbProps } from "./thumb";

const render = (props: Partial<ThumbProps>) =>
  renderToStaticMarkup(createElement(Thumb, { src: null, alt: "", className: "size-16", iconKey: "burger", ...props }));

describe("Thumb", () => {
  it("shows the photo over a skeleton while it loads", () => {
    const html = render({ src: "https://img.test/a.webp", alt: "Burger" });
    expect(html).toContain('src="https://img.test/a.webp"');
    expect(html).toContain('alt="Burger"');
    expect(html).toContain("object-cover");
    expect(html).toContain("animate-pulse");
    expect(html).toContain('loading="lazy"');
  });

  it("loads the main image of a page at once", () => {
    expect(render({ src: "https://img.test/a.webp", priority: true })).toContain('loading="eager"');
  });

  it.each([null, undefined, ""])("shows the item's picture without a photo (%s)", (src) => {
    const html = render({ src });
    expect(html).toContain("/burger.webp");
    expect(html).not.toContain("animate-pulse");
  });

  it("shows the shopping bags when the item has no picture of its own", () => {
    expect(render({ iconKey: undefined })).toContain("/item-default.webp");
  });

  it("keeps the same box with and without a photo", () => {
    expect(render({ src: null })).toMatch(/^<span class="[^"]*size-16/);
    expect(render({ src: "https://img.test/a.webp" })).toMatch(/^<span class="[^"]*size-16/);
  });
});
