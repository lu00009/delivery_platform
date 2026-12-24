import type { Schemas } from "@adamago/api-client";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, expectTypeOf, it } from "vitest";

import { ITEM_ICON_KEYS, isItemIconKey, ItemIcon, type ItemIconKey, type ItemIconProps } from "./item-icon";

const render = (props: ItemIconProps) => renderToStaticMarkup(createElement(ItemIcon, props));

describe("ItemIcon", () => {
  it("has exactly the API's icon keys", () => {
    expectTypeOf<ItemIconKey>().toEqualTypeOf<Schemas["IconKey"]>();
  });

  it("draws every icon with theme variables only", () => {
    for (const iconKey of ITEM_ICON_KEYS) {
      const html = render({ iconKey });
      expect(html).toContain("var(--icon-line)");
      expect(html).toContain("var(--icon-accent)");
      expect(html).not.toMatch(/#[0-9a-f]{3,8}/i);
    }
  });

  it("shows the bag for a key this build does not know", () => {
    expect(isItemIconKey("toString")).toBe(false);
    expect(render({ iconKey: "sushi" })).toBe(render({ iconKey: "item-default" }));
  });

  it("is decorative unless it has a label", () => {
    expect(render({ iconKey: "burger" })).toMatch(/^<span[^>]* aria-hidden="true"/);
    expect(render({ iconKey: "burger", label: "Burger" })).toMatch(/^<span[^>]* role="img" aria-label="Burger"/);
  });

  it("shows selected as a ring and disabled at 40 %", () => {
    expect(render({ iconKey: "burger" })).not.toContain("icon-selected-ring");
    expect(render({ iconKey: "burger", selected: true })).toContain("icon-selected-ring");
    expect(render({ iconKey: "burger", disabled: true })).toContain("opacity:0.4");
  });
});
