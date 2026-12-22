import { Suspense } from "react";

import { ParcelsBoard } from "@/components/parcels/parcels-board";
import { RequirePermission } from "@/components/require-permission";

export default function ParcelsPage() {
  return (
    <RequirePermission permission="orders.view">
      <Suspense>
        <ParcelsBoard />
      </Suspense>
    </RequirePermission>
  );
}
