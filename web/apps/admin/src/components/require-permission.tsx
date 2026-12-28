"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { Lock } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { type Permission, usePermissions } from "@/lib/permissions";

/** A page body for admins holding `permission`; others see why it is not shown. */
export function RequirePermission({ permission, children }: { permission: Permission; children: ReactNode }) {
  const t = useTranslations("access");
  const { can } = usePermissions();
  if (can(permission)) return children;
  return (
    <div role="alert">
      <EmptyState icon={Lock} title={t("deniedTitle")} body={t("deniedBody", { permission })} />
    </div>
  );
}
