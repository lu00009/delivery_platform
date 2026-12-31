import { TableHead as BaseTableHead, Tr as BaseTr } from "@adamago/ui/components/table";
import { cn } from "@adamago/ui/lib/cn";
import type * as React from "react";

export { Table, TableCard, Td, Th } from "@adamago/ui/components/table";

/** The admin's tables have a green header row, so the column names stand out from the data. */
export function TableHead({ className, ...props }: React.ComponentProps<"thead">) {
  return <BaseTableHead className={cn("border-primary/30 bg-primary/15 text-on-primary-soft", className)} {...props} />;
}

export function Tr({ className, ...props }: React.ComponentProps<"tr">) {
  return <BaseTr className={cn("hover:bg-primary/5", className)} {...props} />;
}
