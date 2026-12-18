import { Suspense } from "react";

import { OrdersBoard } from "@/components/orders/orders-board";
import { RequirePermission } from "@/components/require-permission";

export default function OrdersPage() {
  return (
    <RequirePermission permission="orders.view">
      <Suspense>
        <OrdersBoard />
      </Suspense>
    </RequirePermission>
  );
}
