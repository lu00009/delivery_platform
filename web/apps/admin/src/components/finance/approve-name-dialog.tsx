"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { ActionDialog } from "@/components/action-dialog";
import { api } from "@/lib/api";

const REASON_MAX = 500;

/** Accept a payout account whose holder's name is not the payee's, with a reason (audited). */
export function ApproveNameDialog({
  partyType,
  partyId,
  account,
}: {
  partyType: Schemas["PayoutPartyType"];
  partyId: string;
  account: Schemas["PayoutAccountOut"];
}) {
  const t = useTranslations("finance");
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: (reason: string) =>
      unwrap(
        api.POST("/api/v1/admin/payouts/accounts/{party_type}/{party_id}/approve-name", {
          params: { path: { party_type: partyType, party_id: partyId } },
          body: { reason },
        }),
      ),
    onSuccess: async () => {
      toast.success(t("nameApproved"));
      await client.invalidateQueries({ queryKey: ["admin", "finance"] });
    },
  });
  return (
    <ActionDialog
      title={t("approveNameTitle", { name: account.account_holder_name })}
      description={t("approveNameBody", { expected: account.expected_name })}
      confirmLabel={t("approveName")}
      reason={{ label: t("reason"), maxLength: REASON_MAX }}
      pending={mutation.isPending}
      onConfirm={(reason) => mutation.mutateAsync(reason ?? "")}
      trigger={(open) => (
        <Button size="sm" variant="ghost" onClick={open}>
          {t("approveName")}
        </Button>
      )}
    />
  );
}
