"use client";

import { unwrap } from "@adamago/api-client";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useMerchant } from "@/lib/merchant";

import { ConfirmDialog } from "./confirm-dialog";
import { Switch } from "./switch";

/** The manual open/closed switch (owner and staff of an approved store); `compact` leaves out the hint. */
export function StoreSwitch({ compact = false }: { compact?: boolean }) {
  const t = useTranslations("store");
  const { merchant, merchantId, refresh } = useMerchant();
  const showError = useErrorToast();
  const [confirmClose, setConfirmClose] = useState(false);
  const mutation = useMutation({
    mutationFn: (open: boolean) =>
      unwrap(
        api.POST(open ? "/api/v1/merchant/store/open" : "/api/v1/merchant/store/close", {
          params: { query: { merchant_id: merchantId } },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async (out) => {
      toast.success(out.is_open ? t("openedToast") : t("closedToast"));
      await refresh();
    },
  });
  const canOpen = merchant.view === "staff" || merchant.status === "approved";

  return (
    <div className="flex items-center gap-2">
      <Switch
        checked={merchant.is_open}
        disabled={mutation.isPending || (!merchant.is_open && !canOpen)}
        label={t("switchLabel")}
        onChange={(open) => {
          if (open) mutation.mutate(true);
          else setConfirmClose(true);
        }}
      />
      <span className="flex flex-col leading-tight">
        <span className="text-body-sm font-medium">{merchant.is_open ? t("open") : t("closed")}</span>
        {compact ? null : (
          <span className="text-caption font-normal text-text-secondary">
            {merchant.is_open ? t("openHint") : t("closedHint")}
          </span>
        )}
      </span>
      <ConfirmDialog
        open={confirmClose}
        title={t("closeTitle")}
        description={t("closeBody")}
        confirmLabel={t("closeConfirm")}
        destructive
        pending={mutation.isPending}
        onCancel={() => {
          setConfirmClose(false);
        }}
        onConfirm={() => {
          mutation.mutate(false, {
            onSettled: () => {
              setConfirmClose(false);
            },
          });
        }}
      />
    </div>
  );
}
