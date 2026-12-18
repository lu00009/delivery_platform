import { Suspense } from "react";

import { MerchantsList } from "@/components/merchants/merchants-list";
import { RequirePermission } from "@/components/require-permission";

export default function MerchantsPage() {
  return (
    <RequirePermission permission="merchants.view">
      <Suspense>
        <MerchantsList />
      </Suspense>
    </RequirePermission>
  );
}
