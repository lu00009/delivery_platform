"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { ActionDialog } from "@/components/action-dialog";
import { QueryError } from "@/components/query-state";
import { api } from "@/lib/api";

type MerchantCategory = Schemas["MerchantCategory"];

const QUERY_KEY = ["admin", "merchant-categories"];

/** Whether a merchant type (the tab) is on for customers, and a button to switch it. */
export function MerchantTypeSwitch({ merchantCategory }: { merchantCategory: MerchantCategory }) {
  const t = useTranslations("merchantTypes");
  const tMerchant = useTranslations("merchantCategory");
  const client = useQueryClient();
  const query = useQuery({
    queryKey: QUERY_KEY,
    queryFn: () => unwrap(api.GET("/api/v1/admin/merchant-categories")),
  });
  const save = useMutation({
    mutationFn: (isActive: boolean) =>
      unwrap(
        api.PATCH("/api/v1/admin/merchant-categories/{category}", {
          params: { path: { category: merchantCategory } },
          body: { is_active: isActive },
        }),
      ),
    onSuccess: async (saved) => {
      const name = tMerchant(saved.category);
      toast.success(saved.is_active ? t("switchedOn", { name }) : t("switchedOff", { name }));
      await client.invalidateQueries({ queryKey: QUERY_KEY });
    },
  });

  if (query.isPending) {
    return (
      <div role="status">
        <span className="sr-only">{t("loading")}</span>
        <Skeleton className="h-16" />
      </div>
    );
  }
  if (query.isError) return <QueryError error={query.error} onRetry={() => void query.refetch()} />;

  const state = query.data.find((row) => row.category === merchantCategory);
  if (!state) return null;
  const name = tMerchant(state.category);
  const merchants = t("merchants", { count: state.merchant_count });

  return (
    <section
      aria-label={t("label", { name })}
      className={
        state.is_active
          ? "flex flex-wrap items-center gap-3 rounded-card border border-border bg-surface shadow-card p-4"
          : "flex flex-wrap items-center gap-3 rounded-card border border-error bg-surface p-4"
      }
    >
      <div className="flex min-w-48 flex-1 flex-col">
        <span className="font-semibold">{state.is_active ? t("on", { name }) : t("off", { name })}</span>
        <span className="text-body-sm text-text-secondary">
          {state.is_active ? t("onHint", { merchants }) : t("offHint", { merchants })}
        </span>
      </div>
      <ActionDialog
        title={state.is_active ? t("offTitle", { name }) : t("onTitle", { name })}
        description={state.is_active ? t("offBody", { merchants }) : t("onBody")}
        confirmLabel={state.is_active ? t("switchOff") : t("switchOn")}
        destructive={state.is_active}
        pending={save.isPending}
        onConfirm={() => save.mutateAsync(!state.is_active)}
        trigger={(open) => (
          <Button size="sm" variant={state.is_active ? "secondary" : "primary"} onClick={open}>
            {state.is_active ? t("switchOff") : t("switchOn")}
          </Button>
        )}
      />
    </section>
  );
}
