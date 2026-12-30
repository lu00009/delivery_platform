import { Suspense } from "react";

import { LandmarksList } from "@/components/landmarks/landmarks-list";
import { RequirePermission } from "@/components/require-permission";

export default function LandmarksPage() {
  return (
    <RequirePermission permission="settings.edit">
      <Suspense>
        <LandmarksList />
      </Suspense>
    </RequirePermission>
  );
}
