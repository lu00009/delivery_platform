"use client";

import { unwrap } from "@adamago/api-client";
import { Card, CardContent, Stat } from "@/components/card";
import type { Tone } from "@adamago/ui/components/badge";
import { cn } from "@adamago/ui/lib/cn";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useQuery } from "@tanstack/react-query";
import { Banknote, Bike, CircleX, ClipboardList, PackageCheck, Radio, Store, TriangleAlert, Users, Wallet } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import type { ComponentProps } from "react";

import { PageHeader } from "@/components/page-header";
import { statusTone } from "@/components/status-badge";
import { QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { formatCount, formatDate, formatDateTime, formatSantim } from "@/lib/format";
import { usePermissions } from "@/lib/permissions";

const REFRESH_MS = 30_000;
/** The bars use the colors of the status badges. */
const BARS: Record<Tone, string> = {
  neutral: "bg-text-secondary",
  info: "bg-info",
  success: "bg-success",
  warning: "bg-warning",
  error: "bg-error",
};

/** A figure that opens its list, when the admin may see it. */
function LinkedStat({ href, ...stat }: ComponentProps<typeof Stat> & { href?: string }) {
  if (!href) return <Stat {...stat} />;
  return (
    <Link href={href} className="rounded-card">
      <Stat {...stat} className="transition-colors hover:border-border-strong hover:bg-primary/5" />
    </Link>
  );
}

/** Totals and today's activity; GET /admin/stats/overview is cached 30 s by the API. */
export function OverviewPage() {
  const t = useTranslations("overview");
  const tStatus = useTranslations("orderStatus");
  const { can } = usePermissions();
  const query = useQuery({
    queryKey: ["admin", "overview"],
    queryFn: () => unwrap(api.GET("/api/v1/admin/stats/overview")),
    refetchInterval: REFRESH_MS,
  });

  if (query.isPending) {
    return (
      <div role="status" className="flex flex-col gap-4">
        <span className="sr-only">{t("loading")}</span>
        <Skeleton className="h-8 w-1/3" />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-20 rounded-card" />
          ))}
        </div>
      </div>
    );
  }
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;

  const data = query.data;
  const active = data.orders_today_by_status.filter((s) => s.count > 0);

  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("subtitle", { day: formatDate(data.day), time: formatDateTime(data.generated_at) })}
      />
      <section aria-labelledby="totals" className="flex flex-col gap-3">
        <h2 id="totals" className="font-display text-title">
          {t("totals")}
        </h2>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <LinkedStat
            icon={Users}
            tone="info"
            label={t("customers")}
            value={formatCount(data.customers_total)}
            href={can("customers.view") ? "/customers" : undefined}
          />
          <LinkedStat
            icon={Store}
            tone="accent"
            label={t("merchants")}
            value={formatCount(data.merchants_approved)}
            href={can("merchants.view") ? "/merchants?status=approved" : undefined}
          />
          <LinkedStat
            icon={Bike}
            tone="primary"
            label={t("couriers")}
            value={formatCount(data.couriers_approved)}
            href={can("couriers.view") ? "/couriers?status=approved" : undefined}
          />
          <LinkedStat
            icon={Radio}
            tone="primary"
            label={t("couriersOnline")}
            value={formatCount(data.couriers_online)}
            href={can("couriers.view") ? "/couriers?status=approved&is_online=true" : undefined}
          />
        </div>
      </section>
      <section aria-labelledby="today" className="flex flex-col gap-3">
        <h2 id="today" className="font-display text-title">
          {t("today")}
        </h2>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
          <Stat
            icon={ClipboardList}
            label={t("ordersToday")}
            value={formatCount(data.orders_today)}
          />
          <Stat
            icon={PackageCheck}
            tone="success"
            label={t("delivered")}
            value={formatCount(data.deliveries_completed_today)}
          />
          <Stat
            icon={CircleX}
            label={t("cancelled")}
            value={formatCount(data.orders_cancelled_today)}
          />
          <Stat
            icon={Banknote}
            tone="success"
            label={t("sales")}
            value={formatSantim(data.sales_today_santim)}
          />
          <Stat
            icon={Wallet}
            tone="success"
            label={t("platformEarnings")}
            value={formatSantim(data.platform_earnings_today_santim)}
          />
          <Stat
            icon={TriangleAlert}
            tone={data.orders_needing_attention > 0 ? "warning" : "neutral"}
            label={t("needsAttention")}
            value={formatCount(data.orders_needing_attention)}
          />
        </div>
        <Card>
          <CardContent className="flex flex-col gap-3 p-4">
            <h3 className="text-label">{t("byStatus")}</h3>
            {active.length === 0 ? (
              <p className="text-body-sm text-text-secondary">{t("noOrdersToday")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {active.map((item) => (
                  <li key={item.status} className="grid grid-cols-[8rem_1fr_3rem] sm:grid-cols-[10rem_1fr_3rem] items-center gap-3 text-body-sm">
                    <span>{tStatus(item.status)}</span>
                    <span className="h-2 rounded-chip bg-surface-2" aria-hidden>
                      <span
                        className={cn("block h-2 rounded-chip", BARS[statusTone(item.status)])}
                        style={{ width: `${Math.max(2, (item.count / Math.max(1, data.orders_today)) * 100)}%` }}
                      />
                    </span>
                    <span className="text-right font-medium tabular-nums">{formatCount(item.count)}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </section>
    </>
  );
}
