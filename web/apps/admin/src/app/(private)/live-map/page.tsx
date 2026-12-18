import { LiveMap } from "@/components/live-map/live-map";
import { RequirePermission } from "@/components/require-permission";
import { env } from "@/env";

export default function LiveMapPage() {
  return (
    <RequirePermission permission="orders.view">
      <LiveMap tileHost={env.MAP_TILE_HOSTS[0] ?? null} />
    </RequirePermission>
  );
}
