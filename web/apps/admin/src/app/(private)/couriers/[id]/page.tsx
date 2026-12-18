import { CourierDetail } from "@/components/couriers/courier-detail";
import { RequirePermission } from "@/components/require-permission";

export default async function CourierPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="couriers.view">
      <CourierDetail id={id} />
    </RequirePermission>
  );
}
