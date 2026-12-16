import { OverviewPage } from "@/components/overview/overview-page";
import { RequirePermission } from "@/components/require-permission";

export default function HomePage() {
  return (
    <RequirePermission permission="overview.view">
      <OverviewPage />
    </RequirePermission>
  );
}
