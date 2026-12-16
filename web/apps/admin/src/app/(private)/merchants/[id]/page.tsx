import { MerchantDetail } from "@/components/merchants/merchant-detail";
import { RequirePermission } from "@/components/require-permission";
import { env } from "@/env";

export default async function MerchantPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="merchants.view">
      <MerchantDetail id={id} tileHost={env.MAP_TILE_HOSTS[0] ?? null} />
    </RequirePermission>
  );
}
