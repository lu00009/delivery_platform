import { OrderDetail } from "@/components/orders/order-detail";
import { RequirePermission } from "@/components/require-permission";
import { env } from "@/env";

export default async function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="orders.view">
      <OrderDetail id={id} tileHost={env.MAP_TILE_HOSTS[0] ?? null} />
    </RequirePermission>
  );
}
