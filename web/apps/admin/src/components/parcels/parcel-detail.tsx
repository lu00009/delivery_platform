"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Lock, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { LocationMap } from "@/components/location-map";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime, formatDistance, formatSantim } from "@/lib/format";
import { Can } from "@/lib/permissions";

import {
  FailParcelDialog,
  ReassignParcelDialog,
  RefundParcelDialog,
  ResolveParcelDialog,
  ReturnParcelDialog,
  UnlockCodeDialog,
} from "./parcel-actions";
import { PARCEL_REFRESH_MS } from "./parcels-board";

type Parcel = Schemas["AdminParcelDetailOut"];

/** Wrong codes allowed before a code locks (parcels/codes.py). */
const MAX_CODE_ATTEMPTS = 5;

export function ParcelDetail({ id, tileHost }: { id: string; tileHost: string | null }) {
  const t = useTranslations("parcels");
  const tStatus = useTranslations("parcelStatus");
  const tSize = useTranslations("parcelSize");
  const tAttention = useTranslations("parcelAttention");
  const tActor = useTranslations("actorRole");
  const tVehicle = useTranslations("vehicle");
  const tIssue = useTranslations("parcelIssue");
  const tRefusal = useTranslations("refusalReason");
  const tStop = useTranslations("waitStop");
  const tRefund = useTranslations("refundStatus");
  const client = useQueryClient();
  const detailKey = ["admin", "parcels", "detail", id];

  const query = useQuery({
    queryKey: detailKey,
    queryFn: () => unwrap(api.GET("/api/v1/admin/parcels/{parcel_id}", { params: { path: { parcel_id: id } } })),
    refetchInterval: PARCEL_REFRESH_MS,
  });

  const mutation = useMutation({
    mutationFn: (call: () => Promise<Parcel>) => call(),
    onSuccess: async (parcel) => {
      client.setQueryData(detailKey, parcel);
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: ["admin", "parcels", "list"] });
    },
  });

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const parcel = query.data;
  const can = new Set(parcel.allowed_actions);
  const actionProps = {
    parcel,
    pending: mutation.isPending,
    run: (call: () => Promise<Parcel>) => mutation.mutateAsync(call),
  };
  const attempts = (used: number) => t("attemptsUsed", { used, max: MAX_CODE_ATTEMPTS });
  const locked = (used: number) =>
    used >= MAX_CODE_ATTEMPTS ? (
      <span className="inline-flex items-center gap-1 font-semibold text-error">
        <Lock aria-hidden className="size-4" />
        {t("locked")}
      </span>
    ) : null;

  return (
    <>
      <Link href="/parcels" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={t("parcelTitle", { code: parcel.short_code })}
        description={t("createdAt", { time: formatDateTime(parcel.created_at) })}
        actions={
          <Can permission="orders.manage">
            {can.has("resolve") ? <ResolveParcelDialog {...actionProps} /> : null}
            {can.has("reassign") ? <ReassignParcelDialog {...actionProps} /> : null}
            {can.has("unlock_code") ? <UnlockCodeDialog {...actionProps} /> : null}
            {can.has("return") ? <ReturnParcelDialog {...actionProps} /> : null}
            {can.has("refund") ? <RefundParcelDialog {...actionProps} /> : null}
            {can.has("fail") ? <FailParcelDialog {...actionProps} /> : null}
          </Can>
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={parcel.status} label={tStatus(parcel.status)} />
        <span className="text-body-sm text-text-secondary">
          {tSize(parcel.size)} · {formatDistance(parcel.distance_m)}
        </span>
      </div>
      {parcel.needs_attention ? (
        <div role="alert" className="flex gap-3 rounded-card border border-warning bg-warning/15 p-4 text-body-sm">
          <TriangleAlert aria-hidden className="size-5 shrink-0" />
          <div className="flex flex-col gap-1">
            <p className="font-semibold">
              {tAttention(parcel.attention ?? "other")} · {formatDateTime(parcel.needs_attention_at)}
            </p>
            {parcel.needs_attention_reason ? <p>{parcel.needs_attention_reason}</p> : null}
          </div>
        </div>
      ) : null}
      {parcel.cancel_reason || parcel.refusal_reason || parcel.settlement || typeof parcel.return_fee_santim === "number" ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("outcome")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Fields
              items={[
                { label: t("cancelReason"), value: parcel.cancel_reason },
                { label: t("refusalReason"), value: parcel.refusal_reason ? tRefusal(parcel.refusal_reason) : null },
                {
                  label: t("cancellationFee"),
                  value: typeof parcel.cancellation_fee_santim === "number" ? formatSantim(parcel.cancellation_fee_santim) : null,
                },
                {
                  label: t("returnFee"),
                  value: typeof parcel.return_fee_santim === "number" ? formatSantim(parcel.return_fee_santim) : null,
                },
                { label: t("settlement"), value: parcel.settlement ? t(`settlementChoice.${parcel.settlement}`) : null },
                { label: t("settlementReason"), value: parcel.settlement_reason },
              ]}
            />
            {parcel.refusal_photo_url ? <Photo url={parcel.refusal_photo_url} alt={t("refusalPhoto")} /> : null}
          </CardContent>
        </Card>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>{t("sender")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                {
                  label: t("account"),
                  value: (
                    <Link className="underline" href={`/customers/${parcel.sender_user_id}`}>
                      {t("viewCustomer")}
                    </Link>
                  ),
                },
                { label: t("contact"), value: parcel.pickup.contact_name },
                { label: t("phone"), value: parcel.pickup.contact_phone },
                { label: t("address"), value: parcel.pickup.address_text },
                { label: t("landmark"), value: parcel.pickup.landmark },
                { label: t("instructions"), value: parcel.pickup.instructions },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("recipient")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                { label: t("name"), value: parcel.dropoff.recipient_name },
                { label: t("phone"), value: parcel.dropoff.recipient_phone },
                { label: t("address"), value: parcel.dropoff.address_text },
                { label: t("landmark"), value: parcel.dropoff.landmark },
                { label: t("instructions"), value: parcel.dropoff.instructions },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("courier")}</CardTitle>
          </CardHeader>
          <CardContent>
            {parcel.courier ? (
              <Fields
                items={[
                  {
                    label: t("name"),
                    value: (
                      <Link className="underline" href={`/couriers/${parcel.courier.id}`}>
                        {parcel.courier.name}
                      </Link>
                    ),
                  },
                  { label: t("phone"), value: parcel.courier.phone },
                  { label: t("vehicle"), value: tVehicle(parcel.courier.vehicle_type) },
                  { label: t("courierEarning"), value: formatSantim(parcel.courier_earning_santim) },
                ]}
              />
            ) : (
              <p className="text-body-sm text-text-secondary">{t("noCourier")}</p>
            )}
          </CardContent>
        </Card>
      </div>
      {tileHost ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <LocationMap
            latitude={parcel.pickup.latitude}
            longitude={parcel.pickup.longitude}
            tileHost={tileHost}
            label={t("pickup")}
          />
          <LocationMap
            latitude={parcel.dropoff.latitude}
            longitude={parcel.dropoff.longitude}
            tileHost={tileHost}
            label={t("dropoff")}
          />
        </div>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("item")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Fields
              items={[
                { label: t("size"), value: tSize(parcel.size) },
                { label: t("declaredValue"), value: formatSantim(parcel.declared_value_santim) },
                { label: t("description"), value: parcel.description },
                { label: t("prohibitedConfirmed"), value: formatDateTime(parcel.prohibited_items_confirmed_at) },
              ]}
            />
            <h3 className="text-title">{t("photos")}</h3>
            {parcel.photo_urls.length === 0 && !parcel.pickup_photo_url ? (
              <p className="text-body-sm text-text-secondary">{t("noPhotos")}</p>
            ) : (
              <div className="flex flex-wrap gap-3">
                {parcel.photo_urls.map((url, index) => (
                  <Photo key={url} url={url} alt={t("senderPhoto", { number: index + 1 })} />
                ))}
                {parcel.pickup_photo_url ? <Photo url={parcel.pickup_photo_url} alt={t("pickupPhoto")} /> : null}
              </div>
            )}
            <p className="text-caption text-text-secondary">
              {t("photosExpire", { minutes: Math.round(parcel.photo_url_expires_in / 60) })}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("codes")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                { label: t("pickupCode"), value: parcel.pickup_code ? <span className="font-mono">{parcel.pickup_code}</span> : null },
                {
                  label: t("pickupAttempts"),
                  value: (
                    <span className="flex flex-wrap gap-2">
                      {attempts(parcel.pickup_code_attempts)}
                      {locked(parcel.pickup_code_attempts)}
                    </span>
                  ),
                },
                {
                  label: t("deliveryAttempts"),
                  value: (
                    <span className="flex flex-wrap gap-2">
                      {attempts(parcel.delivery_code_attempts)}
                      {locked(parcel.delivery_code_attempts)}
                    </span>
                  ),
                },
                { label: t("returnCode"), value: parcel.return_code ? <span className="font-mono">{parcel.return_code}</span> : null },
              ]}
            />
          </CardContent>
        </Card>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("money")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Fields
              items={[
                { label: t("baseFee"), value: formatSantim(parcel.base_fee_santim) },
                { label: t("distanceFee"), value: formatSantim(parcel.distance_fee_santim) },
                { label: t("total"), value: <strong>{formatSantim(parcel.total_santim)}</strong> },
                { label: t("commission"), value: formatSantim(parcel.commission_santim) },
                { label: t("courierEarning"), value: formatSantim(parcel.courier_earning_santim) },
                { label: t("paid"), value: formatSantim(parcel.paid_santim) },
                { label: t("refunded"), value: formatSantim(parcel.refunded_santim) },
                { label: t("refundable"), value: formatSantim(parcel.refundable_santim) },
              ]}
            />
            <h3 className="text-title">{t("refunds")}</h3>
            {parcel.refunds.length === 0 ? (
              <p className="text-body-sm text-text-secondary">{t("noRefunds")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {parcel.refunds.map((refund) => (
                  <li key={refund.id} className="flex flex-wrap items-center justify-between gap-2 text-body-sm">
                    <span className="flex flex-col">
                      <span>{refund.reason}</span>
                      <span className="text-caption text-text-secondary">
                        {formatDateTime(refund.created_at)}
                        {refund.provider_reference ? ` · ${refund.provider_reference}` : ""}
                        {refund.failure_reason ? ` · ${refund.failure_reason}` : ""}
                      </span>
                    </span>
                    <span className="flex items-center gap-2">
                      {formatSantim(refund.amount_santim)}
                      <StatusBadge status={refund.status} label={tRefund(refund.status)} />
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("waits")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {parcel.waits.length === 0 ? (
              <p className="text-body-sm text-text-secondary">{t("noWaits")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {parcel.waits.map((wait) => (
                  <li key={`${wait.stop}-${wait.arrived_at}`} className="flex flex-wrap justify-between gap-2 text-body-sm">
                    <span className="flex flex-col">
                      <span className="font-semibold">{tStop(wait.stop)}</span>
                      <span className="text-caption text-text-secondary">
                        {formatDateTime(wait.arrived_at)} → {formatDateTime(wait.ended_at)}
                      </span>
                    </span>
                    <span>
                      {wait.extra_min === null
                        ? t("waiting")
                        : t("extraMinutes", { minutes: wait.extra_min, fee: formatSantim(wait.wait_fee_santim ?? 0) })}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-caption text-text-secondary">
              {t("waitFeesNote", { total: formatSantim(parcel.wait_fee_total_santim) })}
            </p>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("issues")}</CardTitle>
        </CardHeader>
        <CardContent>
          {parcel.issues.length === 0 ? (
            <p className="text-body-sm text-text-secondary">{t("noIssues")}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {parcel.issues.map((issue) => (
                <li key={issue.id} className="flex flex-col gap-1 text-body-sm">
                  <span className="font-semibold">{tIssue(issue.type)}</span>
                  <span className="text-caption text-text-secondary">{formatDateTime(issue.created_at)}</span>
                  {issue.note ? <span>{issue.note}</span> : null}
                  {issue.photo_url ? <Photo url={issue.photo_url} alt={tIssue(issue.type)} /> : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("timeline")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="flex flex-col gap-3 border-l border-border pl-4">
            {parcel.history.map((change, index) => (
              <li key={`${change.created_at}-${String(index)}`} className="flex flex-col gap-1 text-body-sm">
                <span className="font-semibold">
                  {change.from_status ? `${tStatus(change.from_status)} → ` : ""}
                  {tStatus(change.to_status)}
                </span>
                <span className="text-caption text-text-secondary">
                  {formatDateTime(change.created_at)} · {tActor(change.actor_role)}
                </span>
                {change.reason ? <span>{change.reason}</span> : null}
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </>
  );
}

/** A photo thumbnail that opens the full image (presigned, short-lived storage URL). */
function Photo({ url, alt }: { url: string; alt: string }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="block w-fit">
      {/* Presigned, short-lived URL on the storage host: next/image would cache it. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={url} alt={alt} className="size-32 rounded-card border border-border object-cover" />
    </a>
  );
}
