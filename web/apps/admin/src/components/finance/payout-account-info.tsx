"use client";

import type { Schemas } from "@adamago/api-client";
import { useTranslations } from "next-intl";

import { formatDateTime } from "@/lib/format";

type PayoutAccount = Schemas["PayoutAccountOut"];

/**
 * Where to send a party's money, as they entered it: the bank and account
 * number, or the Telebirr number, with the holder's name. Warns when there
 * is none, or when the holder's name is not theirs.
 */
export function PayoutAccountInfo({ account }: { account: PayoutAccount | null | undefined }) {
  const t = useTranslations("finance");
  const tMethod = useTranslations("payoutMethod");
  if (!account) {
    return <span className="text-body-sm font-medium text-error">{t("noPayoutAccount")}</span>;
  }
  return (
    <span className="flex flex-col text-body-sm">
      <span className="font-medium">
        {account.method === "telebirr"
          ? `${tMethod("telebirr")} · ${account.telebirr_phone ?? ""}`
          : `${account.bank_name ?? ""} · ${account.account_number ?? ""}`}
      </span>
      <span className="text-caption text-text-secondary">
        {account.account_holder_name} · {t("accountChanged", { date: formatDateTime(account.updated_at) })}
      </span>
      {account.verified ? null : (
        <span className="text-caption text-error">{t("nameMismatch", { name: account.expected_name })}</span>
      )}
    </span>
  );
}
