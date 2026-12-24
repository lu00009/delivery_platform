// Product CSV import: parse the file, check every row, and build the body of
// POST /merchants/{id}/products/import. The API checks the rows again (and
// what only it knows: categories, existing products) and imports all or none.
import type { Schemas } from "@adamago/api-client";

import { parseEtb } from "./money";

export type ImportRow = Schemas["ProductImportRowIn"];

/** Limits of the API (app/modules/catalog/schemas.py). */
export const IMPORT_LIMITS = {
  rows: 500,
  section: 100,
  name: 150,
  description: 1000,
  priceSantim: 100_000_000,
  stock: 1_000_000,
  sortOrder: 100_000,
} as const;

export const IMPORT_COLUMNS = [
  "section",
  "name",
  "description",
  "price",
  "stock",
  "available",
  "prescription",
  "category",
  "sort_order",
] as const;
export type ImportColumn = (typeof IMPORT_COLUMNS)[number];
const REQUIRED_COLUMNS: readonly ImportColumn[] = ["section", "name", "price"];

/** The columns to tell a store about: `prescription` only concerns pharmacies. */
export function importColumns(category: Schemas["MerchantCategory"]): ImportColumn[] {
  return IMPORT_COLUMNS.filter((column) => column !== "prescription" || category === "pharmacy");
}

const TEMPLATE_ROW: Record<ImportColumn, string> = {
  section: "Burgers",
  name: "Cheese Burger",
  description: '"Beef, cheddar and onions"',
  price: "250.00",
  stock: "",
  available: "yes",
  prescription: "no",
  category: "",
  sort_order: "0",
};

export function importTemplate(category: Schemas["MerchantCategory"]): string {
  const columns = importColumns(category);
  return `${columns.join(",")}\n${columns.map((column) => TEMPLATE_ROW[column]).join(",")}\n`;
}

export type RowErrorCode =
  | "required"
  | "too_long"
  | "invalid_price"
  | "invalid_number"
  | "invalid_boolean"
  | "invalid_category"
  | "invalid"
  // From the API (PRODUCT_IMPORT_INVALID):
  | "invalid_platform_category"
  | "duplicate_in_file"
  | "product_exists";

export interface RowError {
  /** Line of the file the row starts on (the header is line 1). */
  line: number;
  column: ImportColumn;
  code: RowErrorCode;
}

export type FileErrorCode = "empty" | "missing_column" | "unknown_column" | "duplicate_column" | "too_many_rows" | "unclosed_quote";

export interface FileError {
  code: FileErrorCode;
  column?: string;
}

export interface ParsedImport {
  rows: ImportRow[];
  /** File line of each row in `rows`. */
  lines: number[];
  errors: RowError[];
  fileErrors: FileError[];
}

interface CsvRecord {
  line: number;
  fields: string[];
}

/** RFC 4180 CSV: commas, double quotes ("" inside quotes), CRLF or LF, newlines inside quotes. */
export function parseCsv(text: string): { records: CsvRecord[]; unclosedQuote: boolean } {
  const source = text.startsWith("﻿") ? text.slice(1) : text;
  const records: CsvRecord[] = [];
  let fields: string[] = [];
  let field = "";
  let inQuotes = false;
  let line = 1;
  let recordLine = 1;

  const endRecord = () => {
    fields.push(field);
    if (fields.some((f) => f.trim() !== "")) records.push({ line: recordLine, fields });
    fields = [];
    field = "";
  };

  for (let i = 0; i < source.length; i += 1) {
    const char = source.charAt(i);
    if (inQuotes) {
      if (char === '"') {
        if (source[i + 1] === '"') {
          field += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        if (char === "\n") line += 1;
        field += char;
      }
      continue;
    }
    if (char === '"' && field === "") {
      inQuotes = true;
    } else if (char === ",") {
      fields.push(field);
      field = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && source[i + 1] === "\n") i += 1;
      endRecord();
      line += 1;
      recordLine = line;
    } else {
      field += char;
    }
  }
  if (field !== "" || fields.length > 0) endRecord();
  return { records, unclosedQuote: inQuotes };
}

const TRUE_WORDS = new Set(["true", "yes", "y", "1"]);
const FALSE_WORDS = new Set(["false", "no", "n", "0"]);
const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const INTEGER = /^\d+$/;

function parseBoolean(value: string): boolean | null {
  const word = value.trim().toLowerCase();
  if (TRUE_WORDS.has(word)) return true;
  if (FALSE_WORDS.has(word)) return false;
  return null;
}

function parseInteger(value: string, max: number): number | null {
  const text = value.trim();
  if (!INTEGER.test(text)) return null;
  const number = Number.parseInt(text, 10);
  return number <= max ? number : null;
}

/** Parse and check a product CSV. Rows with errors are left out of `rows`. */
export function parseProductCsv(text: string): ParsedImport {
  const result: ParsedImport = { rows: [], lines: [], errors: [], fileErrors: [] };
  const { records, unclosedQuote } = parseCsv(text);
  if (unclosedQuote) result.fileErrors.push({ code: "unclosed_quote" });
  const [header, ...body] = records;
  if (!header) {
    result.fileErrors.push({ code: "empty" });
    return result;
  }

  const index = new Map<ImportColumn, number>();
  header.fields.forEach((raw, position) => {
    const name = raw.trim().toLowerCase();
    const column = IMPORT_COLUMNS.find((c) => c === name);
    if (!column) {
      if (name !== "") result.fileErrors.push({ code: "unknown_column", column: raw.trim() });
    } else if (index.has(column)) {
      result.fileErrors.push({ code: "duplicate_column", column });
    } else {
      index.set(column, position);
    }
  });
  for (const column of REQUIRED_COLUMNS) {
    if (!index.has(column)) result.fileErrors.push({ code: "missing_column", column });
  }
  if (body.length === 0) result.fileErrors.push({ code: "empty" });
  if (body.length > IMPORT_LIMITS.rows) result.fileErrors.push({ code: "too_many_rows" });
  if (result.fileErrors.length > 0) return result;

  for (const record of body) {
    const errors: RowError[] = [];
    const cell = (column: ImportColumn): string => {
      const position = index.get(column);
      return position === undefined ? "" : (record.fields[position] ?? "").trim();
    };
    const fail = (column: ImportColumn, code: RowErrorCode) => {
      errors.push({ line: record.line, column, code });
    };
    const text = (column: ImportColumn, max: number, required: boolean): string | null => {
      const value = cell(column);
      if (value === "") {
        if (required) fail(column, "required");
        return null;
      }
      if (value.length > max) {
        fail(column, "too_long");
        return null;
      }
      return value;
    };

    const section = text("section", IMPORT_LIMITS.section, true);
    const name = text("name", IMPORT_LIMITS.name, true);
    const description = text("description", IMPORT_LIMITS.description, false);

    let price: number | null = null;
    if (cell("price") === "") fail("price", "required");
    else {
      price = parseEtb(cell("price"));
      if (price === null || price <= 0 || price > IMPORT_LIMITS.priceSantim) {
        fail("price", "invalid_price");
        price = null;
      }
    }

    let stock: number | null = null;
    if (cell("stock") !== "") {
      stock = parseInteger(cell("stock"), IMPORT_LIMITS.stock);
      if (stock === null) fail("stock", "invalid_number");
    }
    let sortOrder = 0;
    if (cell("sort_order") !== "") {
      const parsed = parseInteger(cell("sort_order"), IMPORT_LIMITS.sortOrder);
      if (parsed === null) fail("sort_order", "invalid_number");
      else sortOrder = parsed;
    }
    const flag = (column: ImportColumn, fallback: boolean): boolean => {
      if (cell(column) === "") return fallback;
      const parsed = parseBoolean(cell(column));
      if (parsed === null) {
        fail(column, "invalid_boolean");
        return fallback;
      }
      return parsed;
    };
    const available = flag("available", true);
    const prescription = flag("prescription", false);
    const category = cell("category").toLowerCase();
    if (category !== "" && !SLUG.test(category)) fail("category", "invalid_category");

    if (errors.length > 0 || section === null || name === null || price === null) {
      result.errors.push(...errors);
      continue;
    }
    result.rows.push({
      section,
      name,
      description,
      price_santim: price,
      stock_qty: stock,
      is_available: available,
      requires_prescription: prescription,
      platform_category: category === "" ? null : category,
      sort_order: sortOrder,
    });
    result.lines.push(record.line);
  }
  return result;
}

const API_FIELDS: Record<string, ImportColumn> = {
  section: "section",
  name: "name",
  description: "description",
  price_santim: "price",
  stock_qty: "stock",
  is_available: "available",
  requires_prescription: "prescription",
  platform_category: "category",
  sort_order: "sort_order",
};

/**
 * Row errors from a failed import call, mapped back to file lines:
 * PRODUCT_IMPORT_INVALID (`details.rows`) or a request validation error
 * (`details.errors[].loc` = ["body", "rows", index, field]).
 */
export function apiRowErrors(details: Record<string, unknown>, lines: number[]): RowError[] {
  const out: RowError[] = [];
  const lineOf = (row: unknown): number | null =>
    typeof row === "number" && lines[row] !== undefined ? lines[row] : null;

  if (Array.isArray(details.rows)) {
    for (const item of details.rows as { row?: unknown; field?: unknown; code?: unknown }[]) {
      const line = lineOf(item.row);
      const column = API_FIELDS[String(item.field)];
      const code = String(item.code);
      if (line !== null && column && isApiCode(code)) out.push({ line, column, code });
    }
  }
  if (Array.isArray(details.errors)) {
    for (const item of details.errors as { loc?: unknown }[]) {
      const loc = Array.isArray(item.loc) ? item.loc : [];
      const line = lineOf(loc[2]);
      const column = API_FIELDS[String(loc[3])] ?? "name";
      if (loc[1] === "rows" && line !== null) out.push({ line, column, code: "invalid" });
    }
  }
  return out;
}

function isApiCode(code: string): code is RowErrorCode {
  return code === "invalid_platform_category" || code === "duplicate_in_file" || code === "product_exists";
}
