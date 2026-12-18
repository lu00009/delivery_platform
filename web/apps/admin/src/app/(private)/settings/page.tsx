import { RequirePermission } from "@/components/require-permission";
import { SettingsForm } from "@/components/settings/settings-form";

export default function SettingsPage() {
  return (
    <RequirePermission permission="settings.edit">
      <SettingsForm />
    </RequirePermission>
  );
}
