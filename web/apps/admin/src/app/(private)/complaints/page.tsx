import { Suspense } from "react";

import { ComplaintsInbox } from "@/components/complaints/complaints-inbox";
import { RequirePermission } from "@/components/require-permission";

export default function ComplaintsPage() {
  return (
    <RequirePermission permission="complaints.manage">
      <Suspense>
        <ComplaintsInbox />
      </Suspense>
    </RequirePermission>
  );
}
