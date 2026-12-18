import { Suspense } from "react";

import { AuditLogList } from "@/components/audit/audit-log-list";
import { RequirePermission } from "@/components/require-permission";

export default function AuditLogPage() {
  return (
    <RequirePermission permission="audit.view">
      <Suspense>
        <AuditLogList />
      </Suspense>
    </RequirePermission>
  );
}
