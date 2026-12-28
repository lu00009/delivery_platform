"use client";

import { Button } from "@adamago/ui/components/button";
import { Pager } from "@adamago/ui/components/pager";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { EmptyState, LoadFailed } from "@adamago/ui/components/states";
import { Table, TableCard, TableHead, Td, Th, Tr } from "@adamago/ui/components/table";
import { cn } from "@adamago/ui/lib/cn";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useUrlState } from "@/lib/url-state";

export interface Column<Row> {
  key: string;
  header: string;
  cell: (row: Row) => ReactNode;
  /** The API's sort value for ascending order (descending is "-" + it). */
  sort?: string;
  /** Amounts and quantities: header and cells right-aligned, equal-width figures. */
  numeric?: boolean;
  /** The row's buttons: right-aligned, on one line. */
  actions?: boolean;
  /** Left out on narrow screens: useful, but not needed to pick a row. */
  secondary?: boolean;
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

const SKELETON_ROWS = 6;
/** URL params that are not filters. */
const VIEW_PARAMS = ["page", "sort", "tab"];

function columnClass<Row>(column: Column<Row>): string {
  return cn(
    column.actions && "w-px whitespace-nowrap text-right",
    column.secondary && "hidden md:table-cell",
    column.className,
  );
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
  const { set, page, searchParams } = useUrlState();
  const filters = [...new Set(searchParams.keys())].filter((name) => !VIEW_PARAMS.includes(name));

  function toggleSort(column: Column<Row>) {
    if (!column.sort) return;
    const next = sort === column.sort ? `-${column.sort}` : column.sort;
    set({ sort: next });
  }

  function sortIcon(column: Column<Row>) {
    if (sort === column.sort) return <ArrowUp aria-hidden className="size-3.5" />;
    if (sort === `-${column.sort ?? ""}`) return <ArrowDown aria-hidden className="size-3.5" />;
    return <ArrowUpDown aria-hidden className="size-3.5 opacity-40" />;
  }

  function ariaSort(column: Column<Row>): "ascending" | "descending" | undefined {
    if (sort === column.sort) return "ascending";
    if (sort === `-${column.sort ?? ""}`) return "descending";
    return undefined;
  }

  // One page is all there is: nothing to page through.
  const paged = page > 1 || (data?.has_next ?? false);

  let body: ReactNode;
  if (isPending) {
    body = Array.from({ length: SKELETON_ROWS }, (_, i) => (
      <Tr key={i} className="hover:bg-transparent">
        {columns.map((column) => (
          <Td key={column.key} className={columnClass(column)}>
            <Skeleton className={cn("h-4 w-3/4", (column.numeric || column.actions) && "ml-auto w-16")} />
          </Td>
        ))}
      </Tr>
    ));
  } else if (error) {
    const { message, reference } = errorText(error);
    body = (
      <tr>
        <td colSpan={columns.length}>
          <LoadFailed bare title={message} reference={reference} retryLabel={t("retry")} onRetry={onRetry} />
        </td>
      </tr>
    );
  } else if (!data || data.items.length === 0) {
    body = (
      <tr>
        <td colSpan={columns.length}>
          <EmptyState
            bare
            title={page > 1 ? t("emptyPage") : emptyText}
            action={
              page === 1 && filters.length > 0 ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    set(Object.fromEntries(filters.map((name) => [name, null])));
                  }}
                >
                  {t("clearFilters")}
                </Button>
              ) : undefined
            }
          />
        </td>
      </tr>
    );
  } else {
    body = data.items.map((row) => (
      <Tr
        key={rowKey(row)}
        className={cn(onRowClick && "cursor-pointer")}
        onClick={
          onRowClick
            ? () => {
                onRowClick(row);
              }
            : undefined
        }
      >
        {columns.map((column) => (
          <Td key={column.key} numeric={column.numeric} className={columnClass(column)}>
            {column.actions ? (
              <span className="flex items-center justify-end gap-1">{column.cell(row)}</span>
            ) : (
              column.cell(row)
            )}
          </Td>
        ))}
      </Tr>
    ));
  }

  return (
    <TableCard footer={paged ? <Pagination page={page} hasNext={data?.has_next ?? false} disabled={isPending} /> : null}>
      <Table caption={caption} aria-busy={isPending}>
        <TableHead>
          <tr>
            {columns.map((column) => (
              <Th key={column.key} numeric={column.numeric} aria-sort={ariaSort(column)} className={columnClass(column)}>
                {column.sort ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 rounded-input hover:text-text"
                    onClick={() => {
                      toggleSort(column);
                    }}
                  >
                    {column.header}
                    {sortIcon(column)}
                  </button>
                ) : (
                  column.header
                )}
              </Th>
            ))}
          </tr>
        </TableHead>
        <tbody>{body}</tbody>
      </Table>
    </TableCard>
  );
}

/** Previous / next, kept in the URL param `page`. */
export function Pagination({ page, hasNext, disabled }: { page: number; hasNext: boolean; disabled: boolean }) {
  const t = useTranslations("table");
  const { set } = useUrlState();
  return (
    <Pager
      page={page}
      hasNext={hasNext}
      disabled={disabled}
      labels={{ nav: t("pagination"), page: t("page", { page }), previous: t("previous"), next: t("next") }}
      onPage={(next) => {
        set({ page: next > 1 ? next : null });
      }}
    />
  );
}
