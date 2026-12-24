"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { cn } from "@adamago/ui/lib/cn";
import { useQueries } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { PageHeader } from "@/components/page-header";
import { EmptyState, ListSkeleton, QueryError } from "@/components/query-state";
import { api } from "@/lib/api";
import { adamaToday, useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";
import { useRealtime } from "@/lib/realtime";

import { OrderDetail } from "./order-detail";
import { Countdown, orderKeys } from "./shared";

export type OrderStatus = Schemas["OrderStatus"];
export type OrderSummary = Schemas["MerchantOrderSummaryOut"];

const TABS = {
  new: { statuses: ["payment_confirmed"], today: false },
  preparing: { statuses: ["accepted", "preparing"], today: false },
  ready: { statuses: ["ready_for_pickup", "courier_assigned"], today: false },
  completed: { statuses: ["picked_up", "on_the_way", "delivered"], today: true },
} as const satisfies Record<string, { statuses: readonly OrderStatus[]; today: boolean }>;
type Tab = keyof typeof TABS;
const TAB_KEYS = Object.keys(TABS) as Tab[];
// Without the live connection, look for new orders every 30 s instead.
const FALLBACK_REFETCH_MS = 30_000;

/**
 * Orders by stage: new (accept or reject), preparing, ready for the courier and
 * completed today. Live: the WebSocket reloads the lists on every change.
 */
export function OrdersPage() {
  const t = useTranslations("orders");
  const { merchantId } = useMerchant();
  const { status: live } = useRealtime();
  const [tab, setTab] = useState<Tab>("new");
  const [selected, setSelected] = useState<string | null>(null);
  const today = adamaToday();

  const statuses = TAB_KEYS.flatMap((key) => TABS[key].statuses.map((status) => ({ key, status, today: TABS[key].today })));
  const results = useQueries({
    queries: statuses.map(({ status, today: onlyToday }) => ({
      queryKey: orderKeys.list(merchantId, status, onlyToday ? today : null),
      queryFn: () =>
        unwrap(
          api.GET("/api/v1/merchant/orders", {
            params: {
              query: { merchant_id: merchantId, status, page_size: 50, ...(onlyToday ? { date: today } : {}) },
            },
          }),
        ),
      refetchInterval: live === "live" ? (false as const) : FALLBACK_REFETCH_MS,
    })),
  });

  const byTab = (key: Tab) => {
    const indexes = statuses.flatMap((s, i) => (s.key === key ? [i] : []));
    const items = indexes.flatMap((i) => results[i]?.data?.items ?? []);
    const pending = indexes.some((i) => results[i]?.isPending);
    const error = indexes.map((i) => results[i]?.error).find(Boolean) ?? null;
    // New orders: oldest first (the next to time out on top); the rest newest first.
    items.sort((a, b) => (key === "new" ? a.created_at.localeCompare(b.created_at) : b.updated_at.localeCompare(a.updated_at)));
    return { items, pending, error, retry: () => {
        for (const i of indexes) void results[i]?.refetch();
      },
    };
  };
  const current = byTab(tab);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t("title")} />
      <div role="tablist" aria-label={t("tabs")} className="flex flex-wrap gap-2">
        {TAB_KEYS.map((key) => {
          const count = byTab(key).items.length;
          return (
            <button
              key={key}
              role="tab"
              type="button"
              aria-selected={tab === key}
              onClick={() => {
                setTab(key);
                setSelected(null);
              }}
              className={cn(
                "flex items-center gap-2 rounded-full border px-4 py-2 text-body-sm",
                tab === key ? "border-action bg-primary-soft text-on-primary-soft font-semibold" : "border-border",
              )}
            >
              {t(`tab.${key}`)}
              <span
                className={cn(
                  "min-w-6 rounded-full px-2 text-caption",
                  key === "new" && count > 0 ? "bg-accent text-on-accent" : "bg-surface-2",
                )}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>
      <div className="flex flex-col gap-6 lg:flex-row">
        <div role="tabpanel" className="flex flex-col gap-3 lg:w-96 lg:shrink-0">
          {current.pending && current.items.length === 0 ? <ListSkeleton /> : null}
          {current.error && current.items.length === 0 ? <QueryError error={current.error} onRetry={current.retry} /> : null}
          {!current.pending && !current.error && current.items.length === 0 ? <EmptyState title={t(`empty.${tab}`)} /> : null}
          <ul className="flex flex-col gap-2">
            {current.items.map((order) => (
              <li key={order.id}>
                <OrderCard
                  order={order}
                  active={selected === order.id}
                  onSelect={() => {
                    setSelected(order.id);
                  }}
                />
              </li>
            ))}
          </ul>
        </div>
        <div className="min-w-0 flex-1">
          {selected ? (
            <OrderDetail
              key={selected}
              orderId={selected}
              onClose={() => {
                setSelected(null);
              }}
            />
          ) : (
            <p className="hidden rounded-card border border-dashed border-border p-10 text-center text-body-sm text-text-secondary lg:block">
              {t("selectOrder")}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

function OrderCard({ order, active, onSelect }: { order: OrderSummary; active: boolean; onSelect: () => void }) {
  const t = useTranslations("orders");
  const ts = useTranslations("orderStatus");
  const format = useFormat();
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-current={active ? "true" : undefined}
      className={cn(
        "flex w-full flex-col gap-1 rounded-card border bg-surface p-4 text-left",
        active ? "border-action ring-2 ring-action/30" : "border-border hover:bg-surface-2",
      )}
    >
      <span className="flex items-center justify-between gap-2">
        <span className="font-display text-title">#{order.short_code}</span>
        <span className="text-body-sm font-semibold">{format.money(order.subtotal_santim)}</span>
      </span>
      <span className="text-caption text-text-secondary">
        {ts(order.status)} · {t("items", { count: order.item_count })} · {t("placedAt", { time: format.time(order.created_at) })}
      </span>
      {order.status === "payment_confirmed" && order.accept_deadline_at ? <Countdown deadline={order.accept_deadline_at} /> : null}
    </button>
  );
}
