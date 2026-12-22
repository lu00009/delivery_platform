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
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDate, formatDateTime, todayLocal } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { useAdminAction } from "@/lib/use-admin-action";

import { CourierBonuses } from "./courier-bonuses";

type Courier = Schemas["CourierAdminOut"];
type Action = "approve" | "reject" | "suspend" | "reactivate";

const REASON_MAX = 1000;

export function CourierDetail({ id }: { id: string }) {
  const t = useTranslations("couriers");
  const tStatus = useTranslations("courierStatus");
  const tVehicle = useTranslations("vehicle");
  const tDoc = useTranslations("courierDocument");
  const detailKey = ["admin", "couriers", "detail", id];
  const query = useQuery({
    queryKey: detailKey,
    queryFn: () => unwrap(api.GET("/api/v1/admin/couriers/{courier_id}", { params: { path: { courier_id: id } } })),
  });

  const mutation = useAdminAction<{ action: Action; reason: string | null }, Courier>({
    detailKey,
    listKey: ["admin", "couriers", "list"],
    successMessage: t("saved"),
    action: ({ action, reason }) => {
      const path = { courier_id: id };
      switch (action) {
        case "approve":
          return unwrap(api.POST("/api/v1/admin/couriers/{courier_id}/approve", { params: { path } }));
        case "reject":
          return unwrap(
            api.POST("/api/v1/admin/couriers/{courier_id}/reject", { params: { path }, body: { reason: reason ?? "" } }),
          );
        case "suspend":
          return unwrap(api.POST("/api/v1/admin/couriers/{courier_id}/suspend", { params: { path } }));
        case "reactivate":
          return unwrap(api.POST("/api/v1/admin/couriers/{courier_id}/reactivate", { params: { path } }));
      }
    },
  });

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const courier = query.data;

  function run(action: Action) {
    return (reason: string | null) => mutation.mutateAsync({ action, reason });
  }

  const insuranceUntil = courier.insurance_expires_on;
  // YYYY-MM-DD strings compare as dates.
  const insuranceExpired = insuranceUntil !== null && insuranceUntil < todayLocal();
  const attached = new Set(courier.documents.map((d) => d.type));
  const missing = courier.required_documents.filter((type) => !attached.has(type));

  return (
    <>
      <Link href="/couriers" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={courier.full_name}
        actions={
          <Can permission="couriers.approve">
            {courier.status === "submitted" ? (
              <>
                <ActionDialog
                  title={t("approveTitle", { name: courier.full_name })}
                  description={t("approveBody")}
                  confirmLabel={t("approve")}
                  pending={mutation.isPending}
                  onConfirm={run("approve")}
                  trigger={(open) => <Button onClick={open}>{t("approve")}</Button>}
                />
                <ActionDialog
                  title={t("rejectTitle", { name: courier.full_name })}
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
            {courier.status === "approved" ? (
              <ActionDialog
                title={t("suspendTitle", { name: courier.full_name })}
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
            {courier.status === "suspended" ? (
              <ActionDialog
                title={t("reactivateTitle", { name: courier.full_name })}
                description={t("reactivateBody")}
                confirmLabel={t("reactivate")}
                pending={mutation.isPending}
                onConfirm={run("reactivate")}
                trigger={(open) => <Button onClick={open}>{t("reactivate")}</Button>}
              />
            ) : null}
          </Can>
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={courier.status} label={tStatus(courier.status)} />
        <span className="text-body-sm text-text-secondary">{courier.is_online ? t("online") : t("offline")}</span>
      </div>
      {courier.status === "rejected" && courier.rejection_reason ? (
        <p className="rounded-card border border-error/40 bg-error/10 p-4 text-body-sm">
          {t("rejectedBecause", { reason: courier.rejection_reason })}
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
                { label: t("phone"), value: courier.phone },
                { label: t("nationalId"), value: courier.national_id_number },
                {
                  label: t("rating"),
                  value:
                    courier.rating_avg === null
                      ? t("noRating")
                      : t("ratingValue", { rating: courier.rating_avg.toFixed(1), count: courier.rating_count }),
                },
                { label: t("created"), value: formatDateTime(courier.created_at) },
                { label: t("updated"), value: formatDateTime(courier.updated_at) },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("vehicleInfo")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                { label: t("vehicle"), value: tVehicle(courier.vehicle_type) },
                { label: t("plate"), value: courier.plate_number ?? t("noPlate") },
                { label: t("insurancePolicy"), value: courier.insurance_policy_number ?? t("noInsurance") },
                {
                  label: t("insuranceUntil"),
                  value:
                    insuranceUntil === null ? (
                      "—"
                    ) : insuranceExpired ? (
                      <span className="font-semibold text-error">
                        {t("insuranceExpired", { date: formatDate(insuranceUntil) })}
                      </span>
                    ) : (
                      formatDate(insuranceUntil)
                    ),
                },
                { label: t("activeOrders"), value: String(courier.current_order_count) },
                { label: t("lastLocation"), value: formatDateTime(courier.last_location_at) },
              ]}
            />
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("documents")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {missing.length > 0 ? (
            <p className="text-body-sm text-error">
              {t("missingDocuments", { list: missing.map((type) => tDoc(type)).join(", ") })}
            </p>
          ) : null}
          <DocumentViewer
            documents={courier.documents}
            typeLabel={(type) => tDoc(type)}
            onRefresh={() => void query.refetch()}
          />
        </CardContent>
      </Card>
      <Can permission="finance.view">
        <CourierBonuses courierId={courier.id} courierName={courier.full_name} />
      </Can>
    </>
  );
}
