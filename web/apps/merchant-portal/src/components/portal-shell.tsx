"use client";

import { Button } from "@adamago/ui/components/button";
import { PageSkeleton } from "@adamago/ui/app/page-skeleton";
import { cn } from "@adamago/ui/lib/cn";
import { useQueries } from "@tanstack/react-query";
import { unwrap } from "@adamago/api-client";
import { WifiOff } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { createContext, type ReactNode, useContext, useEffect, useSyncExternalStore } from "react";

import { api } from "@/lib/api";
import { type MyMerchant, MerchantProvider, useMerchantState } from "@/lib/merchant";
import { homeHref, isLive, navItems, pathAllowed } from "@/lib/nav";
import { RealtimeProvider, useRealtime } from "@/lib/realtime";

import { OrderAlerts } from "./order-alerts";
import { EmptyState, QueryError } from "./query-state";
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
export function PortalShell({ config, children }: { config: PortalConfig; children: ReactNode }) {
  return (
    <ConfigContext.Provider value={config}>
      <MerchantProvider>
        <OfflineBanner />
        <Gate>{children}</Gate>
      </MerchantProvider>
    </ConfigContext.Provider>
  );
}

function Gate({ children }: { children: ReactNode }) {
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

  if (state.kind === "loading") return <PageSkeleton />;
  if (state.kind === "error") {
    return (
      <Main>
        <QueryError error={state.error} onRetry={state.retry} />
      </Main>
    );
  }
  if (state.kind === "choose") return <ChooseStore merchantIds={state.merchantIds} />;
  if (state.kind === "none") {
    return <Main nav={<Nav merchant={null} />}>{allowed ? children : <PageSkeleton />}</Main>;
  }
  const live = isLive(state.merchant);
  const body = (
    <Main
      nav={<Nav merchant={state.merchant} />}
      toolbar={live ? <Toolbar /> : null}
    >
      {live ? <OrderAlerts /> : null}
      {allowed && pathname !== "/" ? children : <PageSkeleton />}
    </Main>
  );
  return live ? <RealtimeProvider apiOrigin={config.apiOrigin}>{body}</RealtimeProvider> : body;
}

function Main({ nav, toolbar, children }: { nav?: ReactNode; toolbar?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 md:flex-row md:px-8">
      {nav}
      <main className="flex min-w-0 flex-1 flex-col gap-6">
        {toolbar}
        {children}
      </main>
    </div>
  );
}

function Nav({ merchant }: { merchant: MyMerchant | null }) {
  const t = useTranslations("nav");
  const pathname = usePathname();
  const items = navItems(merchant);
  return (
    <nav aria-label={t("label")} className="flex flex-col gap-3 md:w-56 md:shrink-0">
      {merchant ? <p className="truncate font-display text-title">{merchant.name}</p> : null}
      <ul className="flex gap-1 overflow-x-auto md:flex-col">
        {items.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <li key={item.key}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "block whitespace-nowrap rounded-input px-3 py-2 text-body-sm",
                  active ? "bg-primary-soft font-semibold text-on-primary-soft" : "text-text-secondary hover:bg-surface-2 hover:text-text",
                )}
              >
                {t(item.key)}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

function Toolbar() {
  const t = useTranslations("realtime");
  const { status } = useRealtime();
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface shadow-card px-4 py-3">
      <StoreSwitch />
      <span className="flex items-center gap-2 text-caption text-text-secondary" aria-live="polite">
        <span
          aria-hidden
          className={cn(
            "inline-block size-2 rounded-full",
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
    <Main>
      <h1 className="font-display text-h1">{t("title")}</h1>
      <p className="text-body text-text-secondary">{t("body")}</p>
      {merchantIds.length === 0 ? <EmptyState title={t("none")} /> : null}
      <ul className="flex flex-col gap-2">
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
                {merchant?.name ?? t("loading")}
              </Button>
            </li>
          );
        })}
      </ul>
    </Main>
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
    <div role="status" className="flex items-center justify-center gap-2 bg-warning/15 px-4 py-2 text-body-sm">
      <WifiOff aria-hidden className="size-4" />
      <span className="font-semibold">{t("offlineTitle")}</span>
      <span className="text-text-secondary">{t("offlineBody")}</span>
    </div>
  );
}
