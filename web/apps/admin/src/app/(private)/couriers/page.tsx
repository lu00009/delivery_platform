import { Suspense } from "react";

import { CouriersList } from "@/components/couriers/couriers-list";
import { RequirePermission } from "@/components/require-permission";

export default function CouriersPage() {
  return (
    <RequirePermission permission="couriers.view">
      <Suspense>
        <CouriersList />
      </Suspense>
    </RequirePermission>
  );
}
