import { describe, expect, it } from "vitest";

import { apiRowErrors, importTemplate, parseCsv, parseProductCsv } from "./csv";

describe("parseCsv", () => {
  it("handles quotes, escaped quotes, CRLF and newlines inside quotes", () => {
    const { records } = parseCsv('a,b\r\n"x, y","say ""hi"""\r\n"two\nlines",z\n');
    expect(records).toEqual([
      { line: 1, fields: ["a", "b"] },
      { line: 2, fields: ["x, y", 'say "hi"'] },
      { line: 3, fields: ["two\nlines", "z"] },
    ]);
  });

  it("skips blank lines, keeps line numbers and strips a BOM", () => {
    const { records } = parseCsv("﻿a\n\n,\nb");
    expect(records).toEqual([
      { line: 1, fields: ["a"] },
      { line: 4, fields: ["b"] },
    ]);
  });

  it("reports an unclosed quote", () => {
    expect(parseCsv('a\n"oops').unclosedQuote).toBe(true);
  });
});

describe("parseProductCsv", () => {
  it("mentions prescriptions only to pharmacies", () => {
    expect(importTemplate("food")).not.toContain("prescription");
    expect(importTemplate("grocery_shop")).not.toContain("prescription");
    expect(importTemplate("pharmacy")).toContain("prescription");
  });

  it.each(["food", "pharmacy"] as const)("parses the %s template", (category) => {
    const result = parseProductCsv(importTemplate(category));
    expect(result.errors).toEqual([]);
    expect(result.fileErrors).toEqual([]);
    expect(result.rows).toEqual([
      {
        section: "Burgers",
        name: "Cheese Burger",
        description: "Beef, cheddar and onions",
        price_santim: 25000,
        stock_qty: null,
        is_available: true,
        requires_prescription: false,
        platform_category: null,
        sort_order: 0,
      },
    ]);
    expect(result.lines).toEqual([2]);
  });

  it("checks every row and reports each error with its line", () => {
    const csv = [
      "Section,Name,Price,Stock,Available,Category",
      "Burgers,Ok,10,5,yes,burgers",
      ",No section,10,,,",
      "Burgers,Bad price,10.555,,,",
      "Burgers,Bad stock,10,-1,maybe,Not A Slug",
      "Burgers,,0,,,",
    ].join("\n");
    const result = parseProductCsv(csv);
    expect(result.rows.map((r) => r.name)).toEqual(["Ok"]);
    expect(result.errors).toEqual([
      { line: 3, column: "section", code: "required" },
      { line: 4, column: "price", code: "invalid_price" },
      { line: 5, column: "stock", code: "invalid_number" },
      { line: 5, column: "available", code: "invalid_boolean" },
      { line: 5, column: "category", code: "invalid_category" },
      { line: 6, column: "name", code: "required" },
      { line: 6, column: "price", code: "invalid_price" },
    ]);
  });

  it("refuses a file without the required columns or with unknown ones", () => {
    const result = parseProductCsv("name,colour\nA,red\n");
    expect(result.fileErrors).toEqual([
      { code: "unknown_column", column: "colour" },
      { code: "missing_column", column: "section" },
      { code: "missing_column", column: "price" },
    ]);
    expect(result.rows).toEqual([]);
  });

  it("refuses an empty file and more than 500 rows", () => {
    expect(parseProductCsv("").fileErrors).toEqual([{ code: "empty" }]);
    const big = `section,name,price\n${"S,N,1\n".repeat(501)}`;
    expect(parseProductCsv(big).fileErrors).toEqual([{ code: "too_many_rows" }]);
  });
});

describe("apiRowErrors", () => {
  it("maps API row indexes back to file lines", () => {
    const lines = [2, 5, 9];
    expect(
      apiRowErrors(
        {
          rows: [
            { row: 1, field: "name", code: "product_exists" },
            { row: 2, field: "platform_category", code: "invalid_platform_category" },
          ],
        },
        lines,
      ),
    ).toEqual([
      { line: 5, column: "name", code: "product_exists" },
      { line: 9, column: "category", code: "invalid_platform_category" },
    ]);
  });

  it("maps request validation errors", () => {
    expect(apiRowErrors({ errors: [{ loc: ["body", "rows", 0, "price_santim"] }] }, [7])).toEqual([
      { line: 7, column: "price", code: "invalid" },
    ]);
  });
});
