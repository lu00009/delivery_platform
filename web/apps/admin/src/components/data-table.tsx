"use client";

import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { cn } from "@adamago/ui/lib/cn";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useUrlState } from "@/lib/url-state";

export interface Column<Row> {
  key: string;
  header: string;
  cell: (row: Row) => ReactNode;
  /** The API's sort value for ascending order (descending is "-" + it). */
  sort?: string;
  className?: string;
}

interface PageData<Row> {
  items: Row[];
  page: number;
  has_next: boolean;
}

interface DataTableProps<Row> {
  columns: Column<Row>[];
  data: PageData<Row> | undefined;
  isPending: boolean;
  error: unknown;
  onRetry: () => void;
  rowKey: (row: Row) => string;
  /** The current `sort` value (from the URL, or the endpoint's default). */
  sort: string;
  emptyText: string;
  /** Makes each row a link-like button. */
  onRowClick?: (row: Row) => void;
  caption: string;
}

/**
 * A server-side table: the API sorts, filters and pages; the state is in the
 * URL (`page`, `sort`), set through useUrlState. Handles the loading, empty
 * and error states.
 */
export function DataTable<Row>({
  columns,
  data,
  isPending,
  error,
  onRetry,
  rowKey,
  sort,
  emptyText,
  onRowClick,
  caption,
}: DataTableProps<Row>) {
  const t = useTranslations("table");
  const errorText = useApiErrorText({ serverMessageFallback: true });
  const { set, page } = useUrlState();

  function toggleSort(column: Column<Row>) {
    if (!column.sort) return;
    const next = sort === column.sort ? `-${column.sort}` : column.sort;
    set({ sort: next });
  }

  function sortIcon(column: Column<Row>) {
    if (sort === column.sort) return <ArrowUp aria-hidden className="size-4" />;
    if (sort === `-${column.sort ?? ""}`) return <ArrowDown aria-hidden className="size-4" />;
    return <ArrowUpDown aria-hidden className="size-4 opacity-40" />;
  }

  function ariaSort(column: Column<Row>): "ascending" | "descending" | undefined {
    if (sort === column.sort) return "ascending";
    if (sort === `-${column.sort ?? ""}`) return "descending";
    return undefined;
  }

  let body: ReactNode;
  if (isPending) {
    body = Array.from({ length: 5 }, (_, i) => (
      <tr key={i} className="border-t border-border">
        {columns.map((column) => (
          <td key={column.key} className="px-3 py-3">
            <Skeleton className="h-4 w-3/4" />
          </td>
        ))}
      </tr>
    ));
  } else if (error) {
    const { message, reference } = errorText(error);
    body = (
      <tr className="border-t border-border">
        <td colSpan={columns.length} className="px-3 py-8 text-center">
          <div role="alert" className="flex flex-col items-center gap-2">
            <p className="text-body text-text">{message}</p>
            {reference ? <p className="text-caption text-text-secondary">{reference}</p> : null}
            <Button size="sm" variant="secondary" onClick={onRetry}>
              {t("retry")}
            </Button>
          </div>
        </td>
      </tr>
    );
  } else if (!data || data.items.length === 0) {
    body = (
      <tr className="border-t border-border">
        <td colSpan={columns.length} className="px-3 py-8 text-center text-body text-text-secondary">
          {page > 1 ? t("emptyPage") : emptyText}
        </td>
      </tr>
    );
  } else {
    body = data.items.map((row) => (
      <tr
        key={rowKey(row)}
        className={cn("border-t border-border", onRowClick && "cursor-pointer hover:bg-surface-2")}
        onClick={onRowClick ? () => { onRowClick(row); } : undefined}
      >
        {columns.map((column) => (
          <td key={column.key} className={cn("px-3 py-3 align-top text-body-sm", column.className)}>
            {column.cell(row)}
          </td>
        ))}
      </tr>
    ));
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto rounded-card border border-border bg-surface shadow-card">
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">{caption}</caption>
          <thead className="bg-surface-2">
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  aria-sort={ariaSort(column)}
                  className="px-3 py-2 text-caption font-semibold text-text"
                >
                  {column.sort ? (
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 hover:text-text"
                      onClick={() => { toggleSort(column); }}
                    >
                      {column.header}
                      {sortIcon(column)}
                    </button>
                  ) : (
                    column.header
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>{body}</tbody>
        </table>
      </div>
      <Pagination page={page} hasNext={data?.has_next ?? false} disabled={isPending} />
    </div>
  );
}

export function Pagination({ page, hasNext, disabled }: { page: number; hasNext: boolean; disabled: boolean }) {
  const t = useTranslations("table");
  const { set } = useUrlState();
  return (
    <nav aria-label={t("pagination")} className="flex items-center justify-end gap-2">
      <Button
        size="sm"
        variant="ghost"
        disabled={disabled || page <= 1}
        onClick={() => { set({ page: page - 1 > 1 ? page - 1 : null }); }}
      >
        <ChevronLeft aria-hidden />
        {t("previous")}
      </Button>
      <span className="text-body-sm text-text-secondary">{t("page", { page })}</span>
      <Button size="sm" variant="ghost" disabled={disabled || !hasNext} onClick={() => { set({ page: page + 1 }); }}>
        {t("next")}
        <ChevronRight aria-hidden />
      </Button>
    </nav>
  );
}
