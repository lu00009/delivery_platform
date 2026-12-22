import { ParcelDetail } from "@/components/parcels/parcel-detail";
import { RequirePermission } from "@/components/require-permission";
import { env } from "@/env";

export default async function ParcelPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="orders.view">
      <ParcelDetail id={id} tileHost={env.MAP_TILE_HOSTS[0] ?? null} />
    </RequirePermission>
  );
}
