"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Badge, type Tone } from "@adamago/ui/components/badge";
import { Button } from "@adamago/ui/components/button";
import { Stat } from "@adamago/ui/components/card";
import { Notice } from "@adamago/ui/components/notice";
import { PageHeader } from "@adamago/ui/components/page-header";
import { EmptyState } from "@adamago/ui/components/states";
import { Table, TableCard, TableHead, Td, Th, Tr } from "@adamago/ui/components/table";
import { toast } from "@adamago/ui/components/toaster";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ListPager } from "@/components/list-pager";
import { usePayoutAccountSummary } from "@/components/payout-account-form";
import { ListSkeleton, QueryError } from "@/components/query-state";
import { Section } from "@/components/section";
import { Switch } from "@/components/switch";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { useMerchant } from "@/lib/merchant";

import { WithdrawDialog } from "./withdraw-dialog";

type Summary = Schemas["PayoutSummaryOut"];

const ACCOUNT_HREF = "/settings#payout-account";

export function earningsKey(merchantId: string) {
  return ["earnings", merchantId];
}

/** The owner's money: what can be withdrawn, the weekly payout, where it goes, and every payout. */
export function EarningsPage() {
  const t = useTranslations("earnings");
  const { merchantId } = useMerchant();
  const query = useQuery({
    queryKey: [...earningsKey(merchantId), "summary"],
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchant/payouts/summary", { params: { query: { merchant_id: merchantId } } })),
  });
  return (
    <div className="flex flex-col gap-5">
      <PageHeader title={t("title")} description={t("subtitle")} />
      {query.isPending ? <ListSkeleton rows={3} /> : null}
      {query.isError ? (
        <QueryError
          error={query.error}
          onRetry={() => {
            void query.refetch();
          }}
        />
      ) : null}
      {query.isSuccess ? (
        <>
          <Balances summary={query.data} />
          <WeeklyPayout summary={query.data} />
          <AccountSection summary={query.data} />
        </>
      ) : null}
      <PayoutHistory />
    </div>
  );
}

function Balances({ summary }: { summary: Summary }) {
  const t = useTranslations("earnings");
  const format = useFormat();
  const { merchantId } = useMerchant();
  const [open, setOpen] = useState(false);
  const blocked = summary.blocked;
  const values = {
    amount: format.money(summary.min_withdrawal_santim),
    time: format.dateTime(summary.payout_account?.withdrawals_blocked_until),
    name: summary.payout_account?.expected_name ?? "",
    count: summary.max_withdrawals_per_day,
  };
  const fixAccount = blocked === "no_account" || blocked === "account_unverified";
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label={t("available")} value={format.money(summary.available_santim)} hint={t("availableHint")} />
        <Stat
          label={t("pending")}
          value={format.money(summary.pending_santim)}
          hint={t("pendingHint", { days: summary.settlement_hold_days })}
        />
        <Stat label={t("onTheWay")} value={format.money(summary.requested_santim)} hint={t("onTheWayHint")} />
      </div>
      {blocked ? (
        <Notice
          tone={blocked === "below_minimum" ? "info" : "warning"}
          role="status"
          action={
            fixAccount ? (
              <Button asChild size="sm" variant="secondary">
                <Link href={ACCOUNT_HREF}>{t(blocked === "no_account" ? "addAccount" : "changeAccount")}</Link>
              </Button>
            ) : undefined
          }
        >
          {t(`blocked.${blocked}`, values)}
        </Notice>
      ) : null}
      <Button
        className="self-start"
        disabled={blocked !== null}
        onClick={() => {
          setOpen(true);
        }}
      >
        {t("withdraw")}
      </Button>
      {blocked === null ? (
        <WithdrawDialog
          merchantId={merchantId}
          summary={summary}
          open={open}
          onClose={() => {
            setOpen(false);
          }}
        />
      ) : null}
    </>
  );
}

function WeeklyPayout({ summary }: { summary: Summary }) {
  const t = useTranslations("earnings");
  const format = useFormat();
  const client = useQueryClient();
  const showError = useErrorToast();
  const { merchantId } = useMerchant();
  const mutation = useMutation({
    mutationFn: (enabled: boolean) =>
      unwrap(
        api.PATCH("/api/v1/merchant/payouts/settings", {
          params: { query: { merchant_id: merchantId } },
          body: { auto_weekly_payout: enabled },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: (saved) => {
      client.setQueryData([...earningsKey(merchantId), "summary"], saved);
      toast.success(t(saved.auto_weekly_payout ? "weeklyOn" : "weeklyOff"));
    },
  });
  return (
    <Section title={t("weeklyTitle")} description={t("weeklyHint")}>
      <div className="flex items-center justify-between gap-4 text-body-sm">
        <span>
          {summary.next_auto_payout_at
            ? t("weeklyNext", { time: format.dateTime(summary.next_auto_payout_at) })
            : t("weeklyNone")}
        </span>
        <Switch
          label={t("weeklyTitle")}
          checked={summary.auto_weekly_payout}
          disabled={mutation.isPending}
          onChange={(enabled) => {
            mutation.mutate(enabled);
          }}
        />
      </div>
    </Section>
  );
}

function AccountSection({ summary }: { summary: Summary }) {
  const t = useTranslations("earnings");
  const describe = usePayoutAccountSummary();
  const account = summary.payout_account;
  return (
    <Section title={t("accountTitle")}>
      <div className="flex flex-wrap items-center justify-between gap-3 text-body-sm">
        {account ? (
          <span className="flex flex-col">
            <span className="font-medium">{describe(account)}</span>
            <span className="text-text-secondary">{account.account_holder_name}</span>
          </span>
        ) : (
          <span>{t("noAccount")}</span>
        )}
        <Button asChild size="sm" variant="secondary">
          <Link href={ACCOUNT_HREF}>{t(account ? "changeAccount" : "addAccount")}</Link>
        </Button>
      </div>
    </Section>
  );
}

const TONES: Record<Schemas["PayoutStatus"], Tone> = {
  requested: "warning",
  processing: "info",
  paid: "success",
  failed: "error",
  cancelled: "neutral",
};

function PayoutHistory() {
  const t = useTranslations("earnings");
  const format = useFormat();
  const { merchantId } = useMerchant();
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: [...earningsKey(merchantId), "payouts", page],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/merchant/payouts", { params: { query: { merchant_id: merchantId, page, page_size: 20 } } }),
      ),
    placeholderData: keepPreviousData,
  });
  return (
    <Section title={t("historyTitle")}>
      {query.isPending ? <ListSkeleton rows={3} /> : null}
      {query.isError ? (
        <QueryError
          error={query.error}
          onRetry={() => {
            void query.refetch();
          }}
        />
      ) : null}
      {query.isSuccess && query.data.items.length === 0 ? <EmptyState bare title={t("noPayouts")} /> : null}
      {query.isSuccess && query.data.items.length > 0 ? (
        <TableCard bare>
          <Table>
            <TableHead>
              <tr>
                <Th>{t("requestedOn")}</Th>
                <Th>{t("kind")}</Th>
                <Th numeric>{t("amount")}</Th>
                <Th>{t("status")}</Th>
                <Th>{t("sentTo")}</Th>
                <Th>{t("reference")}</Th>
              </tr>
            </TableHead>
            <tbody>
              {query.data.items.map((payout) => (
                <Tr key={payout.id}>
                  <Td>{format.dateTime(payout.created_at)}</Td>
                  <Td>{t(`kinds.${payout.kind}`)}</Td>
                  <Td numeric className="font-medium">
                    {format.money(payout.amount_santim)}
                    {payout.fee_santim > 0 ? (
                      <span className="block text-caption font-normal text-text-secondary">
                        {t("feeOf", { fee: format.money(payout.fee_santim) })}
                      </span>
                    ) : null}
                  </Td>
                  <Td>
                    <Badge tone={TONES[payout.status]}>{t(`statuses.${payout.status}`)}</Badge>
                    {payout.paid_at ? (
                      <span className="block text-caption text-text-secondary">{format.dateTime(payout.paid_at)}</span>
                    ) : null}
                  </Td>
                  <Td>{payout.sent_to ?? "—"}</Td>
                  <Td className="font-mono">{payout.reference ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </TableCard>
      ) : null}
      {query.data ? <ListPager page={page} hasNext={query.data.has_next} onPage={setPage} /> : null}
    </Section>
  );
}
