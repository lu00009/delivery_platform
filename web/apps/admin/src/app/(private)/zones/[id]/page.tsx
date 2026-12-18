import { RequirePermission } from "@/components/require-permission";
import { ZoneEditor } from "@/components/zones/zone-editor";
import { env } from "@/env";

/** `/zones/new` creates a zone; `/zones/<id>` edits one. */
export default async function ZonePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="settings.edit">
      <ZoneEditor id={id} tileHost={env.MAP_TILE_HOSTS[0] ?? null} />
    </RequirePermission>
  );
}
