"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { type Column, DataTable } from "@/components/data-table";
import { FilterBar, SearchFilter, SelectFilter } from "@/components/filters";
import { api } from "@/lib/api";
import { formatSantim } from "@/lib/format";
import { Can } from "@/lib/permissions";
import { compact } from "@/lib/query";
import { oneOf, useUrlState } from "@/lib/url-state";

import { ApproveNameDialog } from "./approve-name-dialog";
import { CreatePayoutDialog, PARTY_TYPES } from "./create-payout-dialog";
import { PayoutAccountInfo } from "./payout-account-info";

type Balance = Schemas["PartyBalanceOut"];

/** What each merchant or courier is owed (ledger balance), less payouts already requested. */
export function BalancesTab() {
  const t = useTranslations("finance");
  const tParty = useTranslations("partyType");
  const { get, page } = useUrlState();
  const partyType = oneOf(get("party_type"), PARTY_TYPES) ?? "merchant";
  const params = compact({
    party_type: partyType,
    q: get("q"),
    nonzero_only: get("all") !== "true",
    page,
  });
  const query = useQuery({
    queryKey: ["admin", "finance", "balances", params],
    queryFn: () =>
      unwrap(api.GET("/api/v1/admin/payouts/balances", { params: { query: { ...params, party_type: partyType } } })),
    placeholderData: keepPreviousData,
  });

  const columns: Column<Balance>[] = [
    {
      key: "name",
      header: t("name"),
      cell: (b) => (
        <Link className="font-medium hover:underline" href={`/${b.party_type}s/${b.party_id}`}>
          {b.name}
        </Link>
      ),
    },
    { key: "payTo", header: t("payTo"), cell: (b) => <PayoutAccountInfo account={b.payout_account} /> },
    { key: "balance", header: t("balance"), numeric: true, cell: (b) => formatSantim(b.balance_santim) },
    {
      key: "requested",
      header: t("requested"),
      numeric: true,
      cell: (b) => formatSantim(b.requested_santim),
    },
    {
      key: "pending",
      header: t("pendingColumn"),
      numeric: true,
      secondary: true,
      cell: (b) => formatSantim(b.pending_santim),
    },
    {
      key: "available",
      header: t("availableColumn"),
      numeric: true,
      className: "font-medium",
      cell: (b) => formatSantim(b.available_santim),
    },
    {
      key: "actions",
      header: t("actions"), actions: true,
      cell: (b) => (
        <Can permission="finance.payout">
          <span className="flex justify-end gap-1">
            {b.payout_account && !b.payout_account.verified ? (
              <ApproveNameDialog partyType={b.party_type} partyId={b.party_id} account={b.payout_account} />
            ) : null}
            {b.available_santim > 0 ? (
              <CreatePayoutDialog
                triggerLabel={t("createPayout")}
                party={{
                  party_type: b.party_type,
                  party_id: b.party_id,
                  name: b.name,
                  available_santim: b.available_santim,
                }}
              />
            ) : null}
          </span>
        </Can>
      ),
    },
  ];

  return (
    <>
      <FilterBar>
        <SelectFilter
          name="party_type"
          label={t("partyType")}
          allLabel={tParty("merchant")}
          options={[{ value: "courier", label: tParty("courier") }]}
        />
        <SearchFilter label={t("nameSearch")} />
        <SelectFilter
          name="all"
          label={t("show")}
          allLabel={t("nonzeroOnly")}
          options={[{ value: "true", label: t("everyone") }]}
        />
      </FilterBar>
      <DataTable
        caption={t("tab.balances")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(b) => b.party_id}
        sort=""
        emptyText={t("noBalances")}
      />
    </>
  );
}
