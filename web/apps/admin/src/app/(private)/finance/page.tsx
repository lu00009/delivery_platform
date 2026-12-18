import { Suspense } from "react";

import { FinancePage } from "@/components/finance/finance-page";
import { RequirePermission } from "@/components/require-permission";

export default function FinanceRoute() {
  return (
    <RequirePermission permission="finance.view">
      <Suspense>
        <FinancePage />
      </Suspense>
    </RequirePermission>
  );
}
