import { Suspense } from "react";

import { RequirePermission } from "@/components/require-permission";
import { ZonesList } from "@/components/zones/zones-list";

export default function ZonesPage() {
  return (
    <RequirePermission permission="settings.edit">
      <Suspense>
        <ZonesList />
      </Suspense>
    </RequirePermission>
  );
}
