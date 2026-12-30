"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SelectFilter } from "@/components/filters";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

import { PARTY_TYPES } from "./create-payout-dialog";

type Change = Schemas["PayoutAccountChangeOut"];

/** Every payout account entered or changed, and names finance accepted. Numbers are masked. */
export function AccountChangesTab() {
  const t = useTranslations("finance");
  const tParty = useTranslations("partyType");
  const tEvent = useTranslations("payoutAccountEvent");
  const { get, page } = useUrlState();
  const params = compact({ party_type: oneOf(get("party_type"), PARTY_TYPES), page });
  const query = useQuery({
    queryKey: ["admin", "finance", "account-changes", params],
    queryFn: () => unwrap(api.GET("/api/v1/admin/payouts/account-changes", { params: { query: params } })),
    placeholderData: keepPreviousData,
  });
  const columns: Column<Change>[] = [
    { key: "when", header: t("created"), cell: (c) => formatDateTime(c.created_at) },
    {
      key: "party",
      header: t("party"),
      cell: (c) => (
        <span className="flex flex-col">
          <span className="font-medium">{c.party_name ?? c.party_id}</span>
          <span className="text-caption text-text-secondary">{tParty(c.party_type)}</span>
        </span>
      ),
    },
    { key: "event", header: t("change"), cell: (c) => tEvent(c.event) },
    {
      key: "account",
      header: t("payTo"),
      cell: (c) => (
        <span className="flex flex-col">
          {c.before ? (
            <span className="text-caption text-text-secondary">{t("accountBefore", { account: c.before })}</span>
          ) : null}
          <span>{c.after}</span>
          {c.reason ? <span className="text-caption text-text-secondary">{c.reason}</span> : null}
        </span>
      ),
    },
    { key: "by", header: t("by"), secondary: true, cell: (c) => c.by ?? "—" },
  ];
  return (
    <>
      <FilterBar>
        <SelectFilter
          name="party_type"
          label={t("partyType")}
          options={PARTY_TYPES.map((p) => ({ value: p, label: tParty(p) }))}
        />
      </FilterBar>
      <DataTable
        caption={t("tab.accountChanges")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(c) => c.id}
        sort=""
        emptyText={t("noAccountChanges")}
      />
    </>
  );
}
