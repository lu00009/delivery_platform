import { Suspense } from "react";

import { CustomerDetail } from "@/components/customers/customer-detail";
import { RequirePermission } from "@/components/require-permission";

export default async function CustomerPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="customers.view">
      <Suspense>
        <CustomerDetail id={id} />
      </Suspense>
    </RequirePermission>
  );
}
