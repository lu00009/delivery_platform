"use client";

import { unwrap } from "@adamago/api-client";
import { Card, CardContent, CardHeader, CardTitle } from "@adamago/ui/components/card";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { LocationMap } from "@/components/location-map";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatDateTime, formatDistance, formatSantim } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { useInvalidateOn, usePollingFallback } from "@/lib/realtime";

import { LiveIndicator } from "./live-indicator";
import { CancelOrderDialog, FailOrderDialog, ReassignDialog, UnlockOtpDialog } from "./order-actions";

export function OrderDetail({ id, tileHost }: { id: string; tileHost: string | null }) {
  const t = useTranslations("orders");
  const tStatus = useTranslations("orderStatus");
  const tAttention = useTranslations("attention");
  const tActor = useTranslations("actorRole");
  const tVehicle = useTranslations("vehicle");
  const tOffer = useTranslations("offerStatus");
  const tIssue = useTranslations("deliveryIssue");
  const tPayment = useTranslations("paymentStatus");
  const tRefund = useTranslations("refundStatus");
  const client = useQueryClient();
  const detailKey = ["admin", "orders", "detail", id];

  useInvalidateOn(["order.updated"], detailKey);
  const query = useQuery({
    queryKey: detailKey,
    queryFn: () => unwrap(api.GET("/api/v1/admin/orders/{order_id}", { params: { path: { order_id: id } } })),
    refetchInterval: usePollingFallback(),
  });

  const mutation = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSuccess: async () => {
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: ["admin", "orders"] });
    },
  });

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;
  const order = query.data;
  const can = new Set(order.allowed_actions);
  const actionProps = { order, pending: mutation.isPending, run: (call: () => Promise<unknown>) => mutation.mutateAsync(call) };

  return (
    <>
      <Link href="/orders" className="inline-flex items-center gap-1 text-body-sm text-text-secondary hover:underline">
        <ArrowLeft aria-hidden className="size-4" />
        {t("back")}
      </Link>
      <PageHeader
        title={t("orderTitle", { code: order.short_code })}
        description={t("placedAt", { time: formatDateTime(order.created_at) })}
        actions={
          <>
            <LiveIndicator />
            <Can permission="orders.manage">
              {can.has("reassign") ? <ReassignDialog {...actionProps} /> : null}
              {can.has("unlock_otp") ? <UnlockOtpDialog {...actionProps} /> : null}
              {can.has("fail") ? <FailOrderDialog {...actionProps} /> : null}
              {can.has("cancel") ? <CancelOrderDialog {...actionProps} /> : null}
            </Can>
          </>
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={order.status} label={tStatus(order.status)} />
        <span className="text-body-sm text-text-secondary">{t(`dispatch.${order.dispatch_status}`)}</span>
      </div>
      {order.needs_attention ? (
        <div role="alert" className="flex gap-3 rounded-card border border-warning bg-warning/15 p-4 text-body-sm">
          <TriangleAlert aria-hidden className="size-5 shrink-0" />
          <div className="flex flex-col gap-1">
            <p className="font-semibold">
              {tAttention(order.attention ?? "other")} · {formatDateTime(order.needs_attention_at)}
            </p>
            {order.needs_attention_reason ? <p>{order.needs_attention_reason}</p> : null}
          </div>
        </div>
      ) : null}
      {order.cancel_reason || order.settlement ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("outcome")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                { label: t("cancelReason"), value: order.cancel_reason },
                { label: t("refundAmount"), value: typeof order.refund_santim === "number" ? formatSantim(order.refund_santim) : null },
                { label: t("settlement"), value: order.settlement ? t(`settlementChoice.${order.settlement}`) : null },
                { label: t("settlementReason"), value: order.settlement_reason },
              ]}
            />
          </CardContent>
        </Card>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>{t("customer")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <Fields
              items={[
                {
                  label: t("name"),
                  value: (
                    <Link className="underline" href={`/customers/${order.customer.id}`}>
                      {order.customer.name}
                    </Link>
                  ),
                },
                { label: t("phone"), value: order.customer.phone },
                { label: t("contactPhone"), value: order.delivery_address.contact_phone },
                { label: t("address"), value: order.delivery_address.address_text },
                { label: t("landmark"), value: order.delivery_address.landmark },
                { label: t("instructions"), value: order.delivery_address.instructions },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("merchant")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                {
                  label: t("name"),
                  value: (
                    <Link className="underline" href={`/merchants/${order.merchant.id}`}>
                      {order.merchant.name}
                    </Link>
                  ),
                },
                { label: t("phone"), value: order.merchant.phone },
                { label: t("prepTime"), value: t("minutes", { minutes: order.merchant_prep_min }) },
                { label: t("distance"), value: formatDistance(order.distance_m) },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("courier")}</CardTitle>
          </CardHeader>
          <CardContent>
            {order.courier ? (
              <Fields
                items={[
                  {
                    label: t("name"),
                    value: (
                      <Link className="underline" href={`/couriers/${order.courier.id}`}>
                        {order.courier.name}
                      </Link>
                    ),
                  },
                  { label: t("phone"), value: order.courier.phone },
                  { label: t("vehicle"), value: tVehicle(order.courier.vehicle_type) },
                  { label: t("online"), value: order.courier.is_online ? t("yes") : t("no") },
                  { label: t("lastLocation"), value: formatDateTime(order.courier.location_at) },
                  { label: t("otpAttempts"), value: String(order.delivery_otp_attempts) },
                ]}
              />
            ) : (
              <p className="text-body-sm text-text-secondary">{t("noCourier")}</p>
            )}
          </CardContent>
        </Card>
      </div>
      {tileHost ? (
        <LocationMap
          latitude={order.delivery_address.latitude}
          longitude={order.delivery_address.longitude}
          tileHost={tileHost}
          label={t("dropoff")}
        />
      ) : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{t("items")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ul className="flex flex-col gap-2">
              {order.items.map((item) => (
                <li key={item.id} className="flex justify-between gap-4 text-body-sm">
                  <span>
                    {item.quantity} × {item.product_name}
                    {item.options.length > 0 ? (
                      <span className="block text-caption text-text-secondary">
                        {item.options.map((option) => `${option.group_name}: ${option.name}`).join(", ")}
                      </span>
                    ) : null}
                    {item.note ? <span className="block text-caption text-text-secondary">{item.note}</span> : null}
                  </span>
                  <span>{formatSantim(item.line_total_santim)}</span>
                </li>
              ))}
            </ul>
            <Fields
              items={[
                { label: t("subtotal"), value: formatSantim(order.subtotal_santim) },
                { label: t("deliveryFee"), value: formatSantim(order.delivery_fee_santim) },
                { label: t("serviceFee"), value: formatSantim(order.service_fee_santim) },
                { label: t("discount"), value: formatSantim(order.discount_santim) },
                { label: t("total"), value: <strong>{formatSantim(order.total_santim)}</strong> },
                { label: t("commission"), value: formatSantim(order.commission_santim) },
                { label: t("courierEarning"), value: formatSantim(order.courier_earning_santim) },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{t("payment")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Fields
              items={[
                { label: t("method"), value: t(`paymentMethod.${order.payment.method}`) },
                { label: t("checkoutTotal"), value: formatSantim(order.payment.checkout_total_santim) },
                { label: t("refunded"), value: formatSantim(order.payment.refunded_santim) },
              ]}
            />
            <h3 className="text-title">{t("attempts")}</h3>
            {order.payment.attempts.length === 0 ? (
              <p className="text-body-sm text-text-secondary">{t("noAttempts")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {order.payment.attempts.map((attempt) => (
                  <li key={attempt.id} className="flex flex-wrap items-center justify-between gap-2 text-body-sm">
                    <span className="flex flex-col">
                      <span className="font-mono text-caption">{attempt.tx_ref}</span>
                      <span className="text-caption text-text-secondary">
                        {attempt.provider} · {formatDateTime(attempt.paid_at ?? attempt.created_at)}
                      </span>
                    </span>
                    <span className="flex items-center gap-2">
                      {formatSantim(attempt.amount_santim)}
                      <StatusBadge status={attempt.status} label={tPayment(attempt.status)} />
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <h3 className="text-title">{t("refunds")}</h3>
            {order.payment.refunds.length === 0 ? (
              <p className="text-body-sm text-text-secondary">{t("noRefunds")}</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {order.payment.refunds.map((refund) => (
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
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t("history")}</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="flex flex-col gap-3 border-l border-border pl-4">
            {order.history.map((change, index) => (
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
      <Card>
        <CardHeader>
          <CardTitle>{t("offers")}</CardTitle>
        </CardHeader>
        <CardContent>
          {order.offers.length === 0 ? (
            <p className="text-body-sm text-text-secondary">{t("noOffers")}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-body-sm">
                <caption className="sr-only">{t("offers")}</caption>
                <thead className="text-caption text-text-secondary">
                  <tr>
                    <th scope="col" className="py-2 pr-3">{t("round")}</th>
                    <th scope="col" className="py-2 pr-3">{t("courier")}</th>
                    <th scope="col" className="py-2 pr-3">{t("distance")}</th>
                    <th scope="col" className="py-2 pr-3">{t("status")}</th>
                    <th scope="col" className="py-2 pr-3">{t("offeredAt")}</th>
                    <th scope="col" className="py-2 pr-3">{t("respondedAt")}</th>
                    <th scope="col" className="py-2 pr-3">{t("declineReason")}</th>
                  </tr>
                </thead>
                <tbody>
                  {order.offers.map((offer) => (
                    <tr key={offer.id} className="border-t border-border">
                      <td className="py-2 pr-3">{offer.round}</td>
                      <td className="py-2 pr-3">
                        <Link className="underline" href={`/couriers/${offer.courier_id}`}>
                          {offer.courier_name}
                        </Link>
                      </td>
                      <td className="py-2 pr-3">
                        {formatDistance(offer.distance_m)} / {formatDistance(offer.radius_m)}
                      </td>
                      <td className="py-2 pr-3">
                        <StatusBadge status={offer.status} label={tOffer(offer.status)} />
                      </td>
                      <td className="py-2 pr-3">{formatDateTime(offer.created_at)}</td>
                      <td className="py-2 pr-3">{formatDateTime(offer.responded_at)}</td>
                      <td className="py-2 pr-3">{offer.decline_reason ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{t("issues")}</CardTitle>
        </CardHeader>
        <CardContent>
          {order.delivery_issues.length === 0 ? (
            <p className="text-body-sm text-text-secondary">{t("noIssues")}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {order.delivery_issues.map((issue) => (
                <li key={issue.id} className="flex flex-col gap-1 text-body-sm">
                  <span className="font-semibold">{tIssue(issue.type)}</span>
                  <span className="text-caption text-text-secondary">{formatDateTime(issue.created_at)}</span>
                  {issue.note ? <span>{issue.note}</span> : null}
                  {issue.photo_url ? (
                    <a className="underline" href={issue.photo_url} target="_blank" rel="noopener noreferrer">
                      {t("viewPhoto")}
                    </a>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </>
  );
}
