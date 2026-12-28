import { EmptyState } from "@adamago/ui/components/states";
import { Table, TableCard, TableHead, Td, Th, Tr } from "@adamago/ui/components/table";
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
    <TableCard>
      <Table caption={caption}>
        <TableHead>
          <tr>
            {columns.map((column) => (
              <Th key={column.key} numeric={column.numeric}>
                {column.header}
              </Th>
            ))}
          </tr>
        </TableHead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length}>
                <EmptyState bare title={emptyText} />
              </td>
            </tr>
          ) : (
            rows.map((row, index) => (
              <Tr key={rowKey(row, index)}>
                {columns.map((column, position) => (
                  // The first column names the row: a date or a store, never broken over lines.
                  <Td key={column.key} numeric={column.numeric} className={position === 0 ? "whitespace-nowrap" : undefined}>
                    {column.cell(row)}
                  </Td>
                ))}
              </Tr>
            ))
          )}
        </tbody>
        {totals && rows.length > 0 ? (
          <tfoot className="border-t border-border-strong bg-bg font-medium">
            <tr>
              {columns.map((column, index) => (
                <Td key={column.key} numeric={column.numeric}>
                  {index === 0 ? totalLabel : column.numeric ? column.cell(totals) : null}
                </Td>
              ))}
            </tr>
          </tfoot>
        ) : null}
      </Table>
    </TableCard>
  );
}
