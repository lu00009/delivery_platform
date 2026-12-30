"use client";

import { useTranslations } from "next-intl";

import { PageHeader } from "@adamago/ui/components/page-header";
import { UrlTabs, useUrlTab } from "@/components/url-tabs";

import { AccountChangesTab } from "./account-changes-tab";
import { BalancesTab } from "./balances-tab";
import { BatchesTab } from "./batches-tab";
import { PaymentsTab } from "./payments-tab";
import { PayoutsTab } from "./payouts-tab";
import { RefundsTab } from "./refunds-tab";

const TABS = ["refunds", "payments", "balances", "payouts", "batches", "accountChanges"] as const;
/** Each tab's filters, cleared when switching tabs. */
const FILTERS = [
  "status",
  "provider",
  "q",
  "from_date",
  "to_date",
  "party_type",
  "party_id",
  "all",
  "kind",
  "batch_id",
];

export function FinancePage() {
  const t = useTranslations("finance");
  const tab = useUrlTab(TABS);
  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} />
      <UrlTabs tabs={TABS} label={t("tabs")} tabLabel={(value) => t(`tab.${value}`)} resetParams={FILTERS} />
      {tab === "refunds" ? <RefundsTab /> : null}
      {tab === "payments" ? <PaymentsTab /> : null}
      {tab === "balances" ? <BalancesTab /> : null}
      {tab === "payouts" ? <PayoutsTab /> : null}
      {tab === "batches" ? <BatchesTab /> : null}
      {tab === "accountChanges" ? <AccountChangesTab /> : null}
    </>
  );
}
