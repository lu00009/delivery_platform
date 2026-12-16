"use client";

import type { Schemas } from "@adamago/api-client";
import { createContext, type ReactNode, useContext } from "react";

export type Permission = Schemas["Permission"];
export type AdminMe = Schemas["AdminMeOut"];

interface Access {
  adminId: string | null;
  granted: ReadonlySet<Permission>;
}

const PermissionsContext = createContext<Access>({ adminId: null, granted: new Set() });

/** Provided once by the private layout from GET /admin/me (read on the server). */
export function PermissionsProvider({
  adminId,
  permissions,
  children,
}: {
  adminId: string;
  permissions: readonly Permission[];
  children: ReactNode;
}) {
  return <PermissionsContext value={{ adminId, granted: new Set(permissions) }}>{children}</PermissionsContext>;
}

/**
 * `can("merchants.approve")`: whether the signed-in admin's role holds the
 * permission; `adminId`: the signed-in admin.
 */
export function usePermissions(): { can: (permission: Permission) => boolean; adminId: string | null } {
  const { adminId, granted } = useContext(PermissionsContext);
  return { can: (permission) => granted.has(permission), adminId };
}

/**
 * Render `children` only for admins holding `permission`. The API refuses
 * the action anyway (403 PERMISSION_DENIED); this only hides what they cannot do.
 */
export function Can({ permission, children }: { permission: Permission; children: ReactNode }) {
  const { can } = usePermissions();
  return can(permission) ? children : null;
}
