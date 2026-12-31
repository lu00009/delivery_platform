"use client";

import { Notice } from "@adamago/ui/components/notice";
import { Table, TableHead, Td, Th, Tr } from "@/components/table";
import { unwrap } from "@adamago/api-client";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/card";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bike, CreditCard, Flag, History, Send, ShoppingBag, Store, TriangleAlert, UserRound } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { LocationMap } from "@/components/location-map";
import { PageHeader } from "@/components/page-header";
import { DetailSkeleton, Fields, QueryError } from "@/components/query-state";
import { MoneyLines } from "@/components/money-lines";
import { HistoryList } from "@/components/history-list";
import { StatusBadge, statusTone } from "@/components/status-badge";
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
  /** The reason is an issue type (`WRONG_LOCATION`) or free text. */
  const attentionReason = (reason: string) => (tIssue.has(reason as "OTHER") ? tIssue(reason as "OTHER") : reason);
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
      <PageHeader
        breadcrumbs={[{ label: t("title"), href: "/orders" }]}
        title={t("orderTitle", { code: order.short_code })}
        description={t("placedAt", { time: formatDateTime(order.created_at) })}
        badge={
          <>
            <StatusBadge status={order.status} label={tStatus(order.status)} />
            <span className="text-body-sm text-text-secondary">{t(`dispatch.${order.dispatch_status}`)}</span>
          </>
        }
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
      {order.needs_attention ? (
        <Notice role="alert" tone="warning">
          <div className="flex flex-col gap-1">
            <p className="font-medium">
              {tAttention(order.attention ?? "other")} · {formatDateTime(order.needs_attention_at)}
            </p>
            {order.needs_attention_reason ? <p>{attentionReason(order.needs_attention_reason)}</p> : null}
          </div>
        </Notice>
      ) : null}
      {order.cancel_reason || order.settlement ? (
        <Card>
          <CardHeader>
            <CardTitle icon={Flag} tone="warning">{t("outcome")}</CardTitle>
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
      <div className="grid gap-5 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle icon={UserRound} tone="info">{t("customer")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <Fields
              items={[
                {
                  label: t("name"),
                  value: (
                    <Link className="font-medium text-action hover:underline" href={`/customers/${order.customer.id}`}>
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
            <CardTitle icon={Store} tone="accent">{t("merchant")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Fields
              items={[
                {
                  label: t("name"),
                  value: (
                    <Link className="font-medium text-action hover:underline" href={`/merchants/${order.merchant.id}`}>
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
            <CardTitle icon={Bike} tone="primary">{t("courier")}</CardTitle>
          </CardHeader>
          <CardContent>
            {order.courier ? (
              <Fields
                items={[
                  {
                    label: t("name"),
                    value: (
                      <Link className="font-medium text-action hover:underline" href={`/couriers/${order.courier.id}`}>
                        {order.courier.name}
                      </Link>
                    ),
                  },
                  { label: t("phone"), value: order.courier.phone },
                  { label: t("vehicle"), value: tVehicle(order.courier.vehicle_type) },
                  {
                    label: t("online"),
                    value: (
                      <StatusBadge
                        status={order.courier.is_online ? "active" : "offline"}
                        label={order.courier.is_online ? t("yes") : t("no")}
                      />
                    ),
                  },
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
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle icon={ShoppingBag}>{t("items")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ul className="flex flex-col gap-2 border-b border-border pb-4">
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
            <MoneyLines
              lines={[
                { label: t("subtotal"), santim: order.subtotal_santim },
                { label: t("deliveryFee"), santim: order.delivery_fee_santim },
                { label: t("serviceFee"), santim: order.service_fee_santim },
                { label: t("discount"), santim: order.discount_santim },
              ]}
              total={{ label: t("total"), santim: order.total_santim }}
            />
            <Fields
              items={[
                { label: t("commission"), value: formatSantim(order.commission_santim) },
                { label: t("courierEarning"), value: formatSantim(order.courier_earning_santim) },
              ]}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle icon={CreditCard}>{t("payment")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Fields
              items={[
                { label: t("method"), value: t(`paymentMethod.${order.payment.method}`) },
                { label: t("checkoutTotal"), value: formatSantim(order.payment.checkout_total_santim) },
                { label: t("refunded"), value: formatSantim(order.payment.refunded_santim) },
              ]}
            />
            <h3 className="text-label">{t("attempts")}</h3>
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
            <h3 className="text-label">{t("refunds")}</h3>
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
          <CardTitle icon={History}>{t("history")}</CardTitle>
        </CardHeader>
        <CardContent>
          <HistoryList
            entries={order.history.map((change, index) => ({
              key: `${change.created_at}-${String(index)}`,
              title: tStatus(change.to_status),
              meta: `${formatDateTime(change.created_at)} · ${tActor(change.actor_role)}`,
              note: change.reason,
              tone: statusTone(change.to_status),
            }))}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle icon={Send}>{t("offers")}</CardTitle>
        </CardHeader>
        <CardContent>
          {order.offers.length === 0 ? (
            <p className="text-body-sm text-text-secondary">{t("noOffers")}</p>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <caption className="sr-only">{t("offers")}</caption>
                <TableHead>
                  <tr>
                    <Th>{t("round")}</Th>
                    <Th>{t("courier")}</Th>
                    <Th>{t("distance")}</Th>
                    <Th>{t("status")}</Th>
                    <Th>{t("offeredAt")}</Th>
                    <Th>{t("respondedAt")}</Th>
                    <Th>{t("declineReason")}</Th>
                  </tr>
                </TableHead>
                <tbody>
                  {order.offers.map((offer) => (
                    <Tr key={offer.id}>
                      <Td>{offer.round}</Td>
                      <Td>
                        <Link className="font-medium text-action hover:underline" href={`/couriers/${offer.courier_id}`}>
                          {offer.courier_name}
                        </Link>
                      </Td>
                      <Td>
                        {formatDistance(offer.distance_m)} / {formatDistance(offer.radius_m)}
                      </Td>
                      <Td>
                        <StatusBadge status={offer.status} label={tOffer(offer.status)} />
                      </Td>
                      <Td>{formatDateTime(offer.created_at)}</Td>
                      <Td>{formatDateTime(offer.responded_at)}</Td>
                      <Td>{offer.decline_reason ?? "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle icon={TriangleAlert}>{t("issues")}</CardTitle>
        </CardHeader>
        <CardContent>
          {order.delivery_issues.length === 0 ? (
            <p className="text-body-sm text-text-secondary">{t("noIssues")}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {order.delivery_issues.map((issue) => (
                <li key={issue.id} className="flex flex-col gap-1 text-body-sm">
                  <span className="font-medium">{tIssue(issue.type)}</span>
                  <span className="text-caption text-text-secondary">{formatDateTime(issue.created_at)}</span>
                  {issue.note ? <span>{issue.note}</span> : null}
                  {issue.photo_url ? (
                    <a className="font-medium text-action hover:underline" href={issue.photo_url} target="_blank" rel="noopener noreferrer">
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
