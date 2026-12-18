"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { ActionDialog } from "@/components/action-dialog";
import { type Column, DataTable } from "@/components/data-table";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatCount, formatDateTime, formatSantim } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { useAdminAction } from "@/lib/use-admin-action";
import { useUrlState } from "@/lib/url-state";

type Customer = Schemas["CustomerDetailOut"];
type Order = Schemas["AdminOrderSummaryOut"];

const REASON_MAX = 500;

export function CustomerDetail({ id }: { id: string }) {
  const t = useTranslations("customers");
  const tStatus = useTranslations("userStatus");
  const tLanguage = useTranslations("language");
  const detailKey = ["admin", "customers", "detail", id];
  const query = useQuery({
    queryKey: detailKey,
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/customers/{customer_id}", { params: { path: { customer_id: id } } })),
  });

  const mutation = useAdminAction<{ suspend: boolean; reason: string | null }, Customer>({
    detailKey,
    listKey: ["admin", "customers", "list"],
    successMessage: t("saved"),
    action: ({ suspend, reason }) => {
      const path = { customer_id: id };
      return suspend
        ? unwrap(
            api.POST("/api/v1/admin/customers/{customer_id}/suspend", {
              params: { path },
              body: { reason: reason ?? "" },
            }),
          )
        : unwrap(api.POST("/api/v1/admin/customers/{customer_id}/reactivate", { params: { path } }));
    },
  });

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const customer = query.data;
  const name = customer.full_name ?? customer.phone ?? t("noName");

  return (
    <>
      <Link href="/customers" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={name}
        actions={
          <Can permission="customers.manage">
            {customer.status === "active" ? (
              <ActionDialog
                title={t("suspendTitle", { name })}
                description={t("suspendBody")}
                confirmLabel={t("suspend")}
                destructive
                reason={{ label: t("reason"), maxLength: REASON_MAX }}
                pending={mutation.isPending}
                onConfirm={(reason) => mutation.mutateAsync({ suspend: true, reason })}
                trigger={(open) => (
                  <Button variant="destructive" onClick={open}>
                    {t("suspend")}
                  </Button>
                )}
              />
            ) : null}
            {customer.status === "suspended" ? (
              <ActionDialog
                title={t("reactivateTitle", { name })}
                confirmLabel={t("reactivate")}
                pending={mutation.isPending}
                onConfirm={(reason) => mutation.mutateAsync({ suspend: false, reason })}
                trigger={(open) => <Button onClick={open}>{t("reactivate")}</Button>}
              />
            ) : null}
          </Can>
        }
      />
      <div>
        <StatusBadge status={customer.status} label={tStatus(customer.status)} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("info")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                {
                  label: t("phone"),
                  value: customer.phone ? `${customer.phone}${customer.phone_verified ? "" : ` (${t("unverified")})`}` : null,
                },
                { label: t("email"), value: customer.email },
                { label: t("language"), value: tLanguage(customer.preferred_language) },
                { label: t("joined"), value: formatDateTime(customer.created_at) },
                { label: t("lastLogin"), value: formatDateTime(customer.last_login_at) },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("orderTotals")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                { label: t("orders"), value: formatCount(customer.order_count) },
                { label: t("delivered"), value: formatCount(customer.delivered_count) },
                { label: t("cancelled"), value: formatCount(customer.cancelled_count) },
                { label: t("spent"), value: formatSantim(customer.spent_santim) },
                { label: t("lastOrder"), value: formatDateTime(customer.last_order_at) },
              ]}
            />
          </CardContent>
        </Card>
      </div>
      <Can permission="orders.view">
        <OrderHistory customerId={id} />
      </Can>
    </>
  );
}

function OrderHistory({ customerId }: { customerId: string }) {
  const t = useTranslations("customers");
  const tOrder = useTranslations("orderStatus");
  const { page } = useUrlState();
  const params = { customer_id: customerId, page };
  const query = useQuery({
    queryKey: ["admin", "orders", "list", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/orders", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Order>[] = [
    { key: "code", header: t("orderCode"), cell: (o) => <span className="font-mono">{o.short_code}</span> },
    { key: "merchant", header: t("merchant"), cell: (o) => o.merchant_name },
    { key: "status", header: t("status"), cell: (o) => <StatusBadge status={o.status} label={tOrder(o.status)} /> },
    { key: "total", header: t("total"), cell: (o) => formatSantim(o.total_santim) },
    { key: "placed", header: t("placed"), cell: (o) => formatDateTime(o.created_at) },
  ];

  return (
    <section aria-labelledby="order-history" className="flex flex-col gap-3">
      <h2 id="order-history" className="font-display text-h2">
        {t("orderHistory")}
      </h2>
      <DataTable
        caption={t("orderHistory")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(o) => o.id}
        sort="-created_at"
        emptyText={t("noOrders")}
      />
    </section>
  );
}
