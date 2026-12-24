"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { type Permission, usePermissions } from "@/lib/permissions";

/** A page body for admins holding `permission`; others see why it is not shown. */
export function RequirePermission({ permission, children }: { permission: Permission; children: ReactNode }) {
  const t = useTranslations("access");
  const { can } = usePermissions();
  if (can(permission)) return children;
  return (
    <div role="alert" className="flex flex-col gap-2 rounded-card border border-border bg-surface shadow-card p-6">
      <h1 className="font-display text-h2">{t("deniedTitle")}</h1>
      <p className="text-body text-text-secondary">{t("deniedBody", { permission })}</p>
    </div>
  );
}
