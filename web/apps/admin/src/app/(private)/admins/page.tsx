import { Suspense } from "react";

import { AdminsList } from "@/components/admins/admins-list";
import { RequirePermission } from "@/components/require-permission";

export default function AdminsPage() {
  return (
    <RequirePermission permission="admins.manage">
      <Suspense>
        <AdminsList />
      </Suspense>
    </RequirePermission>
  );
}
