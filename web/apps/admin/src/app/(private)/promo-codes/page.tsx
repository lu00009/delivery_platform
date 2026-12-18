import { Suspense } from "react";

import { PromoCodes } from "@/components/promos/promo-codes";
import { RequirePermission } from "@/components/require-permission";

export default function PromoCodesPage() {
  return (
    <RequirePermission permission="settings.edit">
      <Suspense>
        <PromoCodes />
      </Suspense>
    </RequirePermission>
  );
}
