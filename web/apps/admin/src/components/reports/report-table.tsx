import type { ReactNode } from "react";

export interface ReportColumn<Row> {
  key: string;
  header: string;
  cell: (row: Row) => ReactNode;
  numeric?: boolean;
}

/** A report's rows, with an optional totals row; the caller handles loading and errors. */
export function ReportTable<Row>({
  caption,
  columns,
  rows,
  totals,
  rowKey,
  emptyText,
  totalLabel,
}: {
  caption: string;
  columns: ReportColumn<Row>[];
  rows: Row[];
  totals?: Row;
  rowKey: (row: Row, index: number) => string;
  emptyText: string;
  totalLabel?: string;
}) {
  return (
    <div className="overflow-x-auto rounded-card border border-border bg-surface shadow-card">
      <table className="w-full border-collapse text-left text-body-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-surface-2">
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={`px-3 py-2 text-caption font-semibold text-text ${column.numeric ? "text-right" : ""}`}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr className="border-t border-border">
              <td colSpan={columns.length} className="px-3 py-8 text-center text-text-secondary">
                {emptyText}
              </td>
            </tr>
          ) : (
            rows.map((row, index) => (
              <tr key={rowKey(row, index)} className="border-t border-border">
                {columns.map((column) => (
                  <td key={column.key} className={`px-3 py-2 ${column.numeric ? "text-right tabular-nums" : ""}`}>
                    {column.cell(row)}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
        {totals && rows.length > 0 ? (
          <tfoot>
            <tr className="border-t-2 border-border font-semibold">
              {columns.map((column, index) => (
                <td key={column.key} className={`px-3 py-2 ${column.numeric ? "text-right tabular-nums" : ""}`}>
                  {index === 0 ? totalLabel : column.numeric ? column.cell(totals) : null}
                </td>
              ))}
            </tr>
          </tfoot>
        ) : null}
      </table>
    </div>
  );
}
