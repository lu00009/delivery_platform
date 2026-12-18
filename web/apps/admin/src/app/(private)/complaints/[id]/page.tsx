import { ComplaintDetail } from "@/components/complaints/complaint-detail";
import { RequirePermission } from "@/components/require-permission";

export default async function ComplaintPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <RequirePermission permission="complaints.manage">
      <ComplaintDetail id={id} />
    </RequirePermission>
  );
}
