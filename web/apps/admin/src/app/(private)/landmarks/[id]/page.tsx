import { LandmarkEditor } from "@/components/landmarks/landmark-editor";
import { RequirePermission } from "@/components/require-permission";
import { env } from "@/env";

/** `/landmarks/new` adds a landmark; `/landmarks/<id>` edits one. */
export default async function LandmarkPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="settings.edit">
      <LandmarkEditor id={id} tileHost={env.MAP_TILE_HOSTS[0] ?? null} />
    </RequirePermission>
  );
}
