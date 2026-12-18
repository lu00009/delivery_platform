// Every locale has the same keys and the same ICU arguments as English, for
// the shared messages and for each app's own; and every error message key the
// API client can produce has a text.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { ERROR_MESSAGE_KEYS } from "@adamago/api-client";
import { describe, expect, it } from "vitest";

type Tree = { [key: string]: string | Tree };

function load(dir: string, locale: string): Tree {
  return JSON.parse(readFileSync(join(dir, `${locale}.json`), "utf8")) as Tree;
}

function flatten(tree: Tree, prefix = ""): Map<string, string> {
  const out = new Map<string, string>();
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out.set(path, value);
    else for (const [k, v] of flatten(value, path)) out.set(k, v);
  }
  return out;
}

/**
 * ICU argument names, sorted. `{count, plural, one {# item} other {# items}}`
 * gives ["count"]: the braces after an argument's name are branch bodies
 * (text again, which may hold arguments of their own), not arguments.
 */
function args(message: string): string[] {
  const names: string[] = [];
  let i = 0;
  function text(untilClose: boolean): void {
    while (i < message.length) {
      const c = message[i++];
      if (c === "{") argument();
      else if (c === "}" && untilClose) return;
    }
  }
  function argument(): void {
    const name = /^\s*(\w+)/.exec(message.slice(i));
    if (name?.[1]) {
      names.push(name[1]);
      i += name[0].length;
    }
    while (i < message.length) {
      const c = message[i++];
      if (c === "{") text(true);
      else if (c === "}") return;
    }
  }
  text(false);
  return names.sort();
}

const appsDir = join(import.meta.dirname, "../../../apps");
const catalogs = [
  { name: "shared (packages/ui)", dir: import.meta.dirname, locales: ["am", "om"] },
  ...readdirSync(appsDir).map((app) => {
    const dir = join(appsDir, app, "messages");
    const locales = readdirSync(dir)
      .filter((f) => f.endsWith(".json") && f !== "en.json")
      .map((f) => f.slice(0, -5));
    return { name: app, dir, locales };
  }),
].filter((catalog) => catalog.locales.length > 0); // admin is English only

describe.each(catalogs)("messages: $name", ({ dir, locales }) => {
  const en = flatten(load(dir, "en"));

  it.each(locales)("%s has the same keys and ICU arguments as en", (locale) => {
    const other = flatten(load(dir, locale));
    expect([...other.keys()].sort()).toEqual([...en.keys()].sort());
    for (const [key, text] of en) {
      expect(args(other.get(key) ?? ""), `${locale}: ${key}`).toEqual(args(text));
    }
  });
});

describe("error messages", () => {
  it("has a text for every key the API client can produce", () => {
    const errors = flatten(load(import.meta.dirname, "en"));
    for (const key of ERROR_MESSAGE_KEYS) expect(errors.has(`errors.${key}`), key).toBe(true);
  });
});
