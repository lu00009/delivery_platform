import { unwrap } from "@adamago/api-client";
import { AppHeader } from "@adamago/ui/app/app-header";
import { SignOutButton } from "@adamago/ui/app/sign-out-button";
import { ThemeToggle } from "@adamago/ui/app/theme-toggle";
import { parseTheme, THEME_COOKIE } from "@adamago/ui/lib/theme";
import { cookies } from "next/headers";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import { SidebarNav } from "@/components/sidebar-nav";
import { env } from "@/env";
import { authConfig } from "@/lib/auth";
import { PermissionsProvider } from "@/lib/permissions";
import { RealtimeProvider } from "@/lib/realtime";
import { getApi, requireSession } from "@/lib/server-auth";

/**
 * Every page in this group needs a signed-in admin (proxy.ts checks it first).
 * The admin's role decides the sections listed and the actions shown.
 */
export default async function PrivateLayout({ children }: { children: ReactNode }) {
  await requireSession();
  const api = await getApi();
  const me = await unwrap(api.GET("/api/v1/admin/me"));
  const t = await getTranslations("admin");
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  // The browser's WebSocket goes straight to the API (the CSP allows its ws(s) origin).
  const wsOrigin = (env.API_PUBLIC_URL ?? env.API_BASE_URL).replace(/^http/, "ws");
  return (
    <PermissionsProvider adminId={me.id} permissions={me.permissions}>
      <RealtimeProvider wsOrigin={wsOrigin} enabled={me.permissions.includes("orders.view")}>
        <AppHeader title={t("title")}>
          <span className="hidden text-body-sm text-text-secondary sm:inline">
            {me.full_name ?? me.email}
            {me.role ? ` · ${t("roleName", { name: me.role.name })}` : ` · ${t("noRole")}`}
          </span>
          <ThemeToggle initial={theme} />
          <SignOutButton loginPath={authConfig.loginPath} />
        </AppHeader>
        <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 md:flex-row md:px-8">
          <SidebarNav />
          <main className="flex min-w-0 flex-1 flex-col gap-6">{children}</main>
        </div>
      </RealtimeProvider>
    </PermissionsProvider>
  );
}
