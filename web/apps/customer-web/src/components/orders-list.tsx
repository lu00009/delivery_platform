"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useInfiniteQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";

import { browserApi } from "@/lib/browser-api";

import { Price } from "./cards";
import { StatusBadge } from "./order-status";
import { LoadError } from "./states";

export function OrdersList() {
  const t = useTranslations("orders");
  const format = useFormatter();
  const query = useInfiniteQuery({
    queryKey: ["orders"],
    initialPageParam: 1,
    queryFn: ({ pageParam }) =>
      unwrap(browserApi.GET("/api/v1/orders", { params: { query: { page: pageParam, page_size: 20 } } })),
    getNextPageParam: (last) => (last.has_next ? last.page + 1 : undefined),
  });

  if (query.isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="h-20 w-full rounded-card" />
        ))}
      </div>
    );
  }
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  const orders = query.data.pages.flatMap((p) => p.items);
  if (orders.length === 0) {
    return (
      <EmptyState
        title={t("emptyTitle")}
        body={t("emptyBody")}
        action={
          <Button asChild variant="secondary">
            <Link href="/">{t("browse")}</Link>
          </Button>
        }
      />
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-col divide-y divide-border overflow-hidden rounded-card border border-border bg-surface">
        {orders.map((order) => (
          <li key={order.id}>
            <Link
              href={`/orders/${order.id}`}
              className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 transition-colors hover:bg-bg focus-visible:-outline-offset-2"
            >
              <span className="flex flex-col gap-1">
                <span className="text-label">{order.merchant_name}</span>
                <span className="text-body-sm text-text-secondary">
                  {order.short_code} · {format.dateTime(new Date(order.created_at), { dateStyle: "medium", timeStyle: "short" })} ·{" "}
                  {t("items", { count: order.item_count })}
                </span>
              </span>
              <span className="flex w-full items-center justify-between gap-2 sm:w-auto sm:flex-col sm:items-end sm:gap-1">
                <StatusBadge status={order.status} />
                <Price santim={order.total_santim} className="text-label" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {query.hasNextPage ? (
        <Button variant="secondary" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
          {t("more")}
        </Button>
      ) : null}
    </div>
  );
}
