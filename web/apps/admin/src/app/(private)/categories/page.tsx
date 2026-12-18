import { Suspense } from "react";

import { CategoriesTree } from "@/components/categories/categories-tree";
import { RequirePermission } from "@/components/require-permission";

export default function CategoriesPage() {
  return (
    <RequirePermission permission="settings.edit">
      <Suspense>
        <CategoriesTree />
      </Suspense>
    </RequirePermission>
  );
}
