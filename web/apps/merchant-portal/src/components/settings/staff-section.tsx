"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Field } from "@adamago/ui/components/field";
import { ListSkeleton, QueryError } from "@/components/query-state";
import { Section } from "@/components/section";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";

const staffKey = (merchantId: string) => ["merchant", merchantId, "staff"] as const;

/** Staff accounts: invite by phone (they sign in with it), list, remove. */
export function StaffSection({ merchantId }: { merchantId: string }) {
  const t = useTranslations("staff");
  const id = useId();
  const format = useFormat();
  const client = useQueryClient();
  const showError = useErrorToast();
  const [phone, setPhone] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Schemas["StaffOut"] | null>(null);
  const query = useQuery({
    queryKey: staffKey(merchantId),
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchants/{merchant_id}/staff", { params: { path: { merchant_id: merchantId } } })),
  });
  const invite = useMutation({
    mutationFn: (value: string) =>
      unwrap(
        api.POST("/api/v1/merchants/{merchant_id}/staff", {
          params: { path: { merchant_id: merchantId } },
          body: { phone: value },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      setPhone("");
      toast.success(t("invited"));
      await client.invalidateQueries({ queryKey: staffKey(merchantId) });
    },
  });
  const remove = useMutation({
    mutationFn: (staffId: string) =>
      unwrap(
        api.DELETE("/api/v1/merchants/{merchant_id}/staff/{staff_id}", {
          params: { path: { merchant_id: merchantId, staff_id: staffId } },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      setRemoving(null);
      toast.success(t("removed"));
      await client.invalidateQueries({ queryKey: staffKey(merchantId) });
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = phone.trim().replace(/\s/g, "");
    if (!/^(\+?251|0)[79]\d{8}$/.test(value)) {
      setError(t("phoneInvalid"));
      return;
    }
    setError(null);
    invite.mutate(value);
  }

  const staff = query.data?.items.filter((member) => member.role === "staff") ?? [];

  return (
    <Section title={t("title")} description={t("hint")}>
      <form noValidate onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="w-64">
          <Field id={`${id}-phone`} label={t("phone")} error={error}>
            <Input
              id={`${id}-phone`}
              type="tel"
              inputMode="tel"
              placeholder="0911223344"
              value={phone}
              aria-invalid={error ? true : undefined}
              onChange={(event) => {
                setPhone(event.target.value);
              }}
            />
          </Field>
        </div>
        <Button type="submit" variant="secondary" disabled={invite.isPending}>
          {t("invite")}
        </Button>
      </form>
      {query.isPending ? <ListSkeleton rows={2} /> : null}
      {query.isError ? (
        <QueryError
          error={query.error}
          onRetry={() => {
            void query.refetch();
          }}
        />
      ) : null}
      {query.isSuccess && staff.length === 0 ? <EmptyState bare title={t("empty")} body={t("emptyBody")} /> : null}
      {staff.length > 0 ? (
        <ul className="flex flex-col divide-y divide-border border-y border-border">
          {staff.map((member) => (
            <li key={member.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <span className="flex flex-col">
                <span className="text-body-sm font-medium">{member.full_name ?? member.phone}</span>
                <span className="text-caption text-text-secondary">
                  {member.phone} · {member.has_signed_in ? t("active") : t("pending")} ·{" "}
                  {t("added", { date: format.dateTime(member.created_at) })}
                </span>
              </span>
              <Button
                variant="destructive-outline"
                size="sm"
                onClick={() => {
                  setRemoving(member);
                }}
              >
                {t("remove")}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      <ConfirmDialog
        open={removing !== null}
        title={t("removeTitle")}
        description={t("removeBody", { name: removing?.full_name ?? removing?.phone ?? "" })}
        confirmLabel={t("remove")}
        destructive
        pending={remove.isPending}
        onCancel={() => {
          setRemoving(null);
        }}
        onConfirm={() => {
          if (removing) remove.mutate(removing.id);
        }}
      />
    </Section>
  );
}
