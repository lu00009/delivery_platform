"use client";

import { AppShell } from "@adamago/ui/app/app-shell";
import { PageHeader } from "@adamago/ui/components/page-header";
import { EmptyState } from "@adamago/ui/components/states";
import { Button } from "@adamago/ui/components/button";
import { PageSkeleton } from "@adamago/ui/app/page-skeleton";
import { cn } from "@adamago/ui/lib/cn";
import { useQueries } from "@tanstack/react-query";
import { unwrap } from "@adamago/api-client";
import { Store, WifiOff } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { createContext, type ReactNode, useContext, useEffect, useSyncExternalStore } from "react";

import { api } from "@/lib/api";
import { MerchantProvider, useMerchantState } from "@/lib/merchant";
import { homeHref, isLive, type NavItem, navItems, pathAllowed } from "@/lib/nav";
import { RealtimeProvider, useRealtime } from "@/lib/realtime";

import { OrderAlerts } from "./order-alerts";
import { QueryError } from "./query-state";
import { StoreSwitch } from "./store-switch";

interface PortalConfig {
  apiOrigin: string;
  tileHost: string;
}

const ConfigContext = createContext<PortalConfig | null>(null);

/** Settings the server passes to client pages (from env; nothing secret). */
export function usePortalConfig(): PortalConfig {
  const value = useContext(ConfigContext);
  if (!value) throw new Error("usePortalConfig outside PortalShell");
  return value;
}

/** Everything inside the signed-in area: which store, navigation, live updates. */
export function PortalShell({
  config,
  brand,
  controls,
  children,
}: {
  config: PortalConfig;
  brand: string;
  /** Language, theme and sign out: the right side of the top bar. */
  controls: ReactNode;
  children: ReactNode;
}) {
  return (
    <ConfigContext.Provider value={config}>
      <MerchantProvider>
        <OfflineBanner />
        <Gate brand={brand} controls={controls}>
          {children}
        </Gate>
      </MerchantProvider>
    </ConfigContext.Provider>
  );
}

interface FrameProps {
  brand: string;
  controls: ReactNode;
  children: ReactNode;
}

function Gate({ children, ...frame }: FrameProps) {
  const { state } = useMerchantState();
  const config = usePortalConfig();
  const pathname = usePathname();
  const router = useRouter();
  const merchant = state.kind === "ready" ? state.merchant : null;
  const settled = state.kind === "ready" || state.kind === "none";
  const allowed = settled && pathAllowed(pathname, merchant);

  useEffect(() => {
    if (!settled) return;
    if (pathname === "/" || !allowed) router.replace(homeHref(merchant));
  }, [settled, allowed, pathname, merchant, router]);

  if (state.kind === "loading") {
    return (
      <Frame {...frame}>
        <PageSkeleton />
      </Frame>
    );
  }
  if (state.kind === "error") {
    return (
      <Frame {...frame}>
        <QueryError error={state.error} onRetry={state.retry} />
      </Frame>
    );
  }
  if (state.kind === "choose") {
    return (
      <Frame {...frame}>
        <ChooseStore merchantIds={state.merchantIds} />
      </Frame>
    );
  }
  if (state.kind === "none") {
    return (
      <Frame {...frame} items={navItems(null)}>
        {allowed ? children : <PageSkeleton />}
      </Frame>
    );
  }
  const live = isLive(state.merchant);
  const body = (
    <Frame
      {...frame}
      items={navItems(state.merchant)}
      storeName={state.merchant.name}
      toolbar={live ? <Toolbar /> : null}
    >
      {live ? <OrderAlerts /> : null}
      {allowed && pathname !== "/" ? children : <PageSkeleton />}
    </Frame>
  );
  return live ? <RealtimeProvider apiOrigin={config.apiOrigin}>{body}</RealtimeProvider> : body;
}

function Frame({
  items = [],
  storeName,
  toolbar,
  children,
  ...frame
}: FrameProps & { items?: NavItem[]; storeName?: string; toolbar?: ReactNode }) {
  const t = useTranslations("nav");
  const pathname = usePathname();
  const nav = items.map((item) => ({
    href: item.href,
    label: t(item.key),
    icon: item.icon,
    active: pathname === item.href || pathname.startsWith(`${item.href}/`),
  }));
  return (
    <AppShell
      {...frame}
      navLabel={t("label")}
      nav={[{ items: nav }]}
      navHeader={storeName ? <span className="truncate text-caption text-text-secondary">{storeName}</span> : null}
      toolbar={toolbar}
    >
      {children}
    </AppShell>
  );
}

function Toolbar() {
  const t = useTranslations("realtime");
  const { status } = useRealtime();
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
      <StoreSwitch compact />
      <span className="flex items-center gap-2 text-caption text-text-secondary" aria-live="polite">
        <span
          aria-hidden
          className={cn(
            "size-1.5 shrink-0 rounded-chip",
            status === "live" ? "bg-success" : status === "connecting" ? "bg-warning" : "bg-error",
          )}
        />
        {t(status)}
      </span>
    </div>
  );
}

function ChooseStore({ merchantIds }: { merchantIds: string[] }) {
  const t = useTranslations("chooseStore");
  const { choose } = useMerchantState();
  const results = useQueries({
    queries: merchantIds.map((id) => ({
      queryKey: ["merchant", "me", id],
      queryFn: () => unwrap(api.GET("/api/v1/merchants/me", { params: { query: { merchant_id: id } } })),
    })),
  });
  return (
    <>
      <PageHeader title={t("title")} description={t("body")} />
      {merchantIds.length === 0 ? <EmptyState title={t("none")} icon={Store} /> : null}
      <ul className="flex max-w-md flex-col gap-2">
        {merchantIds.map((id, index) => {
          const merchant = results[index]?.data;
          return (
            <li key={id}>
              <Button
                variant="secondary"
                className="w-full justify-start"
                onClick={() => {
                  choose(id);
                }}
              >
                <Store aria-hidden />
                {merchant?.name ?? t("loading")}
              </Button>
            </li>
          );
        })}
      </ul>
    </>
  );
}

function subscribeOnline(onChange: () => void): () => void {
  window.addEventListener("online", onChange);
  window.addEventListener("offline", onChange);
  return () => {
    window.removeEventListener("online", onChange);
    window.removeEventListener("offline", onChange);
  };
}

function OfflineBanner() {
  const t = useTranslations("states");
  const online = useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);
  if (online) return null;
  return (
    <div role="status" className="flex items-center justify-center gap-2 border-b border-border bg-surface px-4 py-2 text-body-sm">
      <WifiOff aria-hidden className="size-4 shrink-0 text-warning" />
      <span className="font-medium">{t("offlineTitle")}</span>
      <span className="text-text-secondary">{t("offlineBody")}</span>
    </div>
  );
}
