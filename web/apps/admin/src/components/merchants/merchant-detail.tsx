"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { ActionDialog } from "@/components/action-dialog";
import { DocumentViewer } from "@/components/document-viewer";
import { LocationMap } from "@/components/location-map";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatBps, formatDateTime } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { useAdminAction } from "@/lib/use-admin-action";

import { CommissionDialog } from "./commission-dialog";

type Merchant = Schemas["MerchantAdminOut"];
type Action = "approve" | "reject" | "suspend" | "reactivate";

const REASON_MAX = 1000;
const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;

export function MerchantDetail({ id, tileHost }: { id: string; tileHost: string | null }) {
  const t = useTranslations("merchants");
  const tStatus = useTranslations("merchantStatus");
  const tCategory = useTranslations("merchantCategory");
  const tDoc = useTranslations("merchantDocument");
  const tDay = useTranslations("weekday");
  const detailKey = ["admin", "merchants", "detail", id];
  const query = useQuery({
    queryKey: detailKey,
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/merchants/{merchant_id}", { params: { path: { merchant_id: id } } })),
  });

  const mutation = useAdminAction<{ action: Action; reason: string | null }, Merchant>({
    detailKey,
    listKey: ["admin", "merchants", "list"],
    successMessage: t("saved"),
    action: ({ action, reason }) => {
      const path = { merchant_id: id };
      switch (action) {
        case "approve":
          return unwrap(api.POST("/api/v1/admin/merchants/{merchant_id}/approve", { params: { path } }));
        case "reject":
          return unwrap(
            api.POST("/api/v1/admin/merchants/{merchant_id}/reject", {
              params: { path },
              body: { reason: reason ?? "" },
            }),
          );
        case "suspend":
          return unwrap(api.POST("/api/v1/admin/merchants/{merchant_id}/suspend", { params: { path } }));
        case "reactivate":
          return unwrap(api.POST("/api/v1/admin/merchants/{merchant_id}/reactivate", { params: { path } }));
      }
    },
  });

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const merchant = query.data;

  function run(action: Action) {
    return (reason: string | null) => mutation.mutateAsync({ action, reason });
  }

  const actions = (
    <Can permission="merchants.approve">
      {merchant.status === "submitted" ? (
        <>
          <ActionDialog
            title={t("approveTitle", { name: merchant.name })}
            description={t("approveBody")}
            confirmLabel={t("approve")}
            pending={mutation.isPending}
            onConfirm={run("approve")}
            trigger={(open) => <Button onClick={open}>{t("approve")}</Button>}
          />
          <ActionDialog
            title={t("rejectTitle", { name: merchant.name })}
            description={t("rejectBody")}
            confirmLabel={t("reject")}
            destructive
            reason={{ label: t("reason"), maxLength: REASON_MAX }}
            pending={mutation.isPending}
            onConfirm={run("reject")}
            trigger={(open) => (
              <Button variant="secondary" onClick={open}>
                {t("reject")}
              </Button>
            )}
          />
        </>
      ) : null}
      {merchant.status === "approved" ? (
        <ActionDialog
          title={t("suspendTitle", { name: merchant.name })}
          description={t("suspendBody")}
          confirmLabel={t("suspend")}
          destructive
          pending={mutation.isPending}
          onConfirm={run("suspend")}
          trigger={(open) => (
            <Button variant="destructive" onClick={open}>
              {t("suspend")}
            </Button>
          )}
        />
      ) : null}
      {merchant.status === "suspended" ? (
        <ActionDialog
          title={t("reactivateTitle", { name: merchant.name })}
          confirmLabel={t("reactivate")}
          pending={mutation.isPending}
          onConfirm={run("reactivate")}
          trigger={(open) => <Button onClick={open}>{t("reactivate")}</Button>}
        />
      ) : null}
    </Can>
  );

  const hours = WEEKDAYS.map((day) => {
    const row = merchant.hours.find((h) => h.weekday === day);
    let value = t("hoursNotSet");
    if (row?.closed) value = t("closed");
    else if (row?.opens_at && row.closes_at) value = `${row.opens_at.slice(0, 5)}–${row.closes_at.slice(0, 5)}`;
    return { label: tDay(`${day}`), value };
  });

  return (
    <>
      <Link href="/merchants" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader title={merchant.name} actions={actions} />
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={merchant.status} label={tStatus(merchant.status)} />
        <span className="text-body-sm text-text-secondary">{tCategory(merchant.category)}</span>
      </div>
      {merchant.status === "rejected" && merchant.rejection_reason ? (
        <p className="rounded-card border border-error/40 bg-error/10 p-4 text-body-sm">
          {t("rejectedBecause", { reason: merchant.rejection_reason })}
        </p>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("info")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                { label: t("phone"), value: merchant.phone },
                { label: t("address"), value: merchant.address_text },
                { label: t("description"), value: merchant.description },
                { label: t("prepTime"), value: t("minutes", { count: merchant.prep_time_default_min }) },
                {
                  label: t("commission"),
                  value: (
                    <span className="flex flex-wrap items-center gap-2">
                      {merchant.commission_rate_bps === null
                        ? t("commissionDefault")
                        : t("commissionOwn", { rate: formatBps(merchant.commission_rate_bps) })}
                      <Can permission="settings.edit">
                        <CommissionDialog merchant={merchant} />
                      </Can>
                    </span>
                  ),
                },
                { label: t("storeOpen"), value: merchant.is_open ? t("yes") : t("no") },
                { label: t("created"), value: formatDateTime(merchant.created_at) },
                { label: t("updated"), value: formatDateTime(merchant.updated_at) },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("location")}</CardTitle>
          </CardHeader>
          <CardContent>
            {merchant.latitude !== null && merchant.longitude !== null && tileHost ? (
              <LocationMap
                latitude={merchant.latitude}
                longitude={merchant.longitude}
                tileHost={tileHost}
                label={merchant.address_text ?? merchant.name}
              />
            ) : (
              <p className="text-body-sm text-text-secondary">{t("noLocation")}</p>
            )}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("documents")}</CardTitle>
        </CardHeader>
        <CardContent>
          <DocumentViewer
            documents={merchant.documents}
            typeLabel={(type) => tDoc(type)}
            onRefresh={() => void query.refetch()}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("hours")}</CardTitle>
        </CardHeader>
        <CardContent>
          <Fields items={hours} />
        </CardContent>
      </Card>
    </>
  );
}
