import type * as React from "react";

import { cn } from "../lib/cn";

/**
 * Table parts shared by every list and report: a bordered card that scrolls
 * sideways when it must, a quiet header row, thin horizontal lines only.
 *
 *   <TableCard footer={<Pager …/>}>
 *     <Table caption="Orders">
 *       <TableHead><tr><Th>Code</Th><Th numeric>Total</Th></tr></TableHead>
 *       <tbody><Tr><Td>…</Td><Td numeric>…</Td></Tr></tbody>
 *     </Table>
 *   </TableCard>
 */
export function TableCard({
  className,
  footer,
  bare = false,
  children,
}: {
  className?: string;
  /** Inside a card: no frame of its own, only a line above and below. */
  bare?: boolean;
  /** Under the rows, outside the scrolling part: the pagination. */
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("overflow-hidden border-border bg-surface", bare ? "border-y" : "rounded-card border")}>
      <div className={cn("overflow-x-auto", className)}>{children}</div>
      {footer ? <div className="border-t border-border px-3 py-2">{footer}</div> : null}
    </div>
  );
}

export function Table({ caption, className, children, ...props }: React.ComponentProps<"table"> & { caption?: string }) {
  return (
    <table className={cn("w-full border-collapse text-left text-body-sm", className)} {...props}>
      {caption ? <caption className="sr-only">{caption}</caption> : null}
      {children}
    </table>
  );
}

export function TableHead({ className, ...props }: React.ComponentProps<"thead">) {
  return <thead className={cn("border-b border-border bg-bg text-text-secondary", className)} {...props} />;
}

interface CellProps {
  /** Amounts and quantities: right-aligned, figures of equal width. */
  numeric?: boolean;
}

const numericClass = "text-right tabular-nums";

export function Th({ className, numeric = false, scope = "col", ...props }: React.ComponentProps<"th"> & CellProps) {
  return (
    <th
      scope={scope}
      className={cn("h-9 whitespace-nowrap px-3 text-caption", numeric && numericClass, className)}
      {...props}
    />
  );
}

export function Td({ className, numeric = false, ...props }: React.ComponentProps<"td"> & CellProps) {
  return (
    <td className={cn("h-11 px-3 py-2", numeric && cn(numericClass, "whitespace-nowrap"), className)} {...props} />
  );
}

export function Tr({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr
      className={cn("border-b border-border transition-colors last:border-b-0 hover:bg-bg", className)}
      {...props}
    />
  );
}
