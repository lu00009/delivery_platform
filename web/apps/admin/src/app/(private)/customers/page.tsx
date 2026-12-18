import { Suspense } from "react";

import { CustomersList } from "@/components/customers/customers-list";
import { RequirePermission } from "@/components/require-permission";

export default function CustomersPage() {
  return (
    <RequirePermission permission="customers.view">
      <Suspense>
        <CustomersList />
      </Suspense>
    </RequirePermission>
  );
}
