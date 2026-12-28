"use client";

import { Notice } from "@adamago/ui/components/notice";
import { FieldError } from "@adamago/ui/components/field";
import { Table, TableCard, TableHead, Td, Th, Tr } from "@adamago/ui/components/table";
import { ApiError, type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, FileUp } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { PageHeader } from "@adamago/ui/components/page-header";
import { Section } from "@/components/section";
import { api, idempotencyKey } from "@/lib/api";
import {
  apiRowErrors,
  IMPORT_LIMITS,
  importColumns,
  importTemplate,
  type ParsedImport,
  parseProductCsv,
  type RowError,
} from "@/lib/csv";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";

import { menuKeys } from "./queries";

const MAX_FILE_BYTES = 1024 * 1024;
const PREVIEW_ROWS = 20;

interface Loaded {
  fileName: string;
  parsed: ParsedImport;
  /** One key per file: a retry of the same import is answered, not repeated. */
  key: string;
}

/**
 * Import products from a CSV file. Every row is checked here first, then by
 * the API; one bad row and nothing is imported. Errors list every bad row with
 * its line in the file.
 */
export function ImportPage() {
  const t = useTranslations("import");
  const format = useFormat();
  const { merchant, merchantId } = useMerchant();
  const client = useQueryClient();
  const showError = useErrorToast();
  const input = useRef<HTMLInputElement>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [serverErrors, setServerErrors] = useState<RowError[]>([]);
  const [result, setResult] = useState<Schemas["ProductImportOut"] | null>(null);

  const submit = useMutation({
    mutationFn: ({ rows, key }: { rows: ParsedImport["rows"]; key: string }) =>
      unwrap(
        api.POST("/api/v1/merchants/{merchant_id}/products/import", {
          params: { path: { merchant_id: merchantId }, header: { "Idempotency-Key": key } },
          body: { rows },
        }),
      ),
    meta: { silent: true },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 422 && loaded) {
        const rows = apiRowErrors(error.details, loaded.parsed.lines);
        if (rows.length > 0) {
          setServerErrors(rows);
          return;
        }
      }
      showError(error);
    },
    onSuccess: async (out) => {
      setResult(out);
      setLoaded(null);
      toast.success(t("done", { count: out.created_count }));
      await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
    },
  });

  async function choose(file: File) {
    setFileError(null);
    setServerErrors([]);
    setResult(null);
    setLoaded(null);
    if (file.size > MAX_FILE_BYTES) {
      setFileError(t("fileTooLarge"));
      return;
    }
    const text = await file.text();
    setLoaded({ fileName: file.name, parsed: parseProductCsv(text), key: idempotencyKey() });
  }

  function downloadTemplate() {
    const url = URL.createObjectURL(new Blob([importTemplate(merchant.category)], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "products-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  const parsed = loaded?.parsed;
  const errors = [...(parsed?.errors ?? []), ...serverErrors].sort((a, b) => a.line - b.line);
  const canImport = parsed && parsed.fileErrors.length === 0 && errors.length === 0 && parsed.rows.length > 0;

  return (
    <div className="flex max-w-4xl flex-col gap-5">
      <PageHeader breadcrumbs={[{ label: t("back"), href: "/menu" }]} title={t("title")} description={t("subtitle", { max: IMPORT_LIMITS.rows })} />

      <Section title={t("formatTitle")} description={t("formatHint")}>
        <TableCard bare>
          <Table>
            <TableHead>
              <tr>
                <Th>{t("column")}</Th>
                <Th>{t("meaning")}</Th>
              </tr>
            </TableHead>
            <tbody>
              {importColumns(merchant.category).map((column) => (
                <Tr key={column}>
                  <Td className="font-mono">{column}</Td>
                  <Td>{t(`columns.${column}`)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </TableCard>
        <Button variant="secondary" className="self-start" onClick={downloadTemplate}>
          <Download aria-hidden />
          {t("template")}
        </Button>
      </Section>

      <Section title={t("fileTitle")}>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          aria-label={t("chooseFile")}
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void choose(file);
            event.target.value = "";
          }}
        />
        <Button variant="secondary" className="self-start" onClick={() => input.current?.click()}>
          <FileUp aria-hidden />
          {loaded ? t("chooseAnother") : t("chooseFile")}
        </Button>
        {fileError ? <FieldError>{fileError}</FieldError> : null}
        {loaded ? <p className="text-body-sm">{t("loaded", { name: loaded.fileName, count: parsed?.rows.length ?? 0 })}</p> : null}

        {parsed && parsed.fileErrors.length > 0 ? (
          <Notice tone="error" role="alert">
            <ul className="flex flex-col gap-1">
            {parsed.fileErrors.map((error) => (
              <li key={`${error.code}-${error.column ?? ""}`}>
                {t(`fileErrors.${error.code}`, { column: error.column ?? "", max: IMPORT_LIMITS.rows })}
              </li>
            ))}
          </ul>
          </Notice>
        ) : null}

        {errors.length > 0 ? (
          <div role="alert" className="flex flex-col gap-2">
            <p className="text-body-sm font-medium text-error">{t("rowErrors", { count: errors.length })}</p>
            <TableCard bare className="max-h-96 overflow-y-auto">
              <Table>
                <TableHead>
                  <tr>
                    <Th>{t("line")}</Th>
                    <Th>{t("column")}</Th>
                    <Th>{t("problem")}</Th>
                  </tr>
                </TableHead>
                <tbody>
                  {errors.map((error) => (
                    <tr key={`${error.line}-${error.column}-${error.code}`} className="border-t border-border">
                      <Td>{error.line}</Td>
                      <Td className="font-mono">{error.column}</Td>
                      <Td>{t(`rowErrorCodes.${error.code}`)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </TableCard>
            <p className="text-body-sm text-text-secondary">{t("nothingImported")}</p>
          </div>
        ) : null}

        {canImport ? (
          <div className="flex flex-col gap-3">
            <TableCard bare>
              <Table>
                <TableHead>
                  <tr>
                    <Th>{t("line")}</Th>
                    <Th>{t("columns.section")}</Th>
                    <Th>{t("columns.name")}</Th>
                    <Th numeric>{t("columns.price")}</Th>
                    <Th numeric>{t("columns.stock")}</Th>
                  </tr>
                </TableHead>
                <tbody>
                  {parsed.rows.slice(0, PREVIEW_ROWS).map((row, index) => (
                    <Tr key={parsed.lines[index]}>
                      <Td>{parsed.lines[index]}</Td>
                      <Td>{row.section}</Td>
                      <Td>{row.name}</Td>
                      <Td numeric>{format.money(row.price_santim)}</Td>
                      <Td numeric>{row.stock_qty ?? "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </TableCard>
            {parsed.rows.length > PREVIEW_ROWS ? (
              <p className="text-caption text-text-secondary">{t("more", { count: parsed.rows.length - PREVIEW_ROWS })}</p>
            ) : null}
            <Button
              className="self-end"
              disabled={submit.isPending}
              onClick={() => {
                submit.mutate({ rows: parsed.rows, key: loaded.key });
              }}
            >
              {t("importN", { count: parsed.rows.length })}
            </Button>
          </div>
        ) : null}

        {result ? (
          <div role="status" className="flex flex-col gap-2 rounded-input border border-success bg-success/5 p-4">
            <p className="text-body-sm font-medium">{t("done", { count: result.created_count })}</p>
            {result.sections_created.length > 0 ? (
              <p className="text-body-sm">{t("sectionsCreated", { names: result.sections_created.map((s) => s.name).join(", ") })}</p>
            ) : null}
            <Button asChild variant="secondary" className="self-start">
              <Link href="/menu">{t("toMenu")}</Link>
            </Button>
          </div>
        ) : null}
      </Section>
    </div>
  );
}
