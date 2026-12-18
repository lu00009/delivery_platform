import { Suspense } from "react";

import { ReportsPage } from "@/components/reports/reports-page";
import { RequirePermission } from "@/components/require-permission";

export default function ReportsRoute() {
  return (
    <RequirePermission permission="reports.view">
      <Suspense>
        <ReportsPage />
      </Suspense>
    </RequirePermission>
  );
}
