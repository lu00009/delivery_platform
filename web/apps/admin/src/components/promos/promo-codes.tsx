"use client";

import { Field } from "@adamago/ui/components/field";
import { Select } from "@adamago/ui/components/select";
import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { toast } from "@adamago/ui/components/toaster";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ActionDialog } from "@/components/action-dialog";
import { type Column, DataTable } from "@/components/data-table";
import { FormDialog } from "@/components/form-dialog";
import { PageHeader } from "@adamago/ui/components/page-header";
import { formatHundredths, parseHundredths } from "@/components/settings/settings-fields";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import { formatBps, formatDateTime, formatSantim, fromLocalInput, parseEtb, santimToEtbText, toLocalInput } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

type Promo = Schemas["PromoCodeOut"];
type DiscountType = Schemas["DiscountType"];

const CODE = /^[A-Za-z0-9_-]{3,32}$/;
const MAX_PERCENT = 100;
const MAX_AMOUNT_ETB_HUNDREDTHS = 10_000_000; // 100,000 ETB in santim
const MAX_LIMIT = 1_000_000;
const QUERY_KEY = ["admin", "promo-codes"];

export function PromoCodes() {
  const t = useTranslations("promos");
  const client = useQueryClient();
  const { page } = useUrlState();
  const query = useQuery({
    queryKey: [...QUERY_KEY, page],
    queryFn: () => unwrap(api.GET("/api/v1/admin/promo-codes", { params: { query: { page } } })),
    placeholderData: keepPreviousData,
  });
  const remove = useMutation({
    mutationFn: (promo: Promo) =>
      unwrap(api.DELETE("/api/v1/admin/promo-codes/{promo_id}", { params: { path: { promo_id: promo.id } } })),
    onSuccess: async () => {
      toast.success(t("deleted"));
      await client.invalidateQueries({ queryKey: QUERY_KEY });
    },
  });

  const columns: Column<Promo>[] = [
    { key: "code", header: t("code"), cell: (p) => <span className="font-mono font-medium">{p.code}</span> },
    {
      key: "discount",
      header: t("discount"),
      cell: (p) => (
        <span className="flex flex-col">
          <span>{p.discount_type === "percent" ? formatBps(p.discount_value) : formatSantim(p.discount_value)}</span>
          {p.max_discount_santim !== null ? (
            <span className="text-caption text-text-secondary">{t("cap", { amount: formatSantim(p.max_discount_santim) })}</span>
          ) : null}
          {p.min_subtotal_santim > 0 ? (
            <span className="text-caption text-text-secondary">
              {t("minimum", { amount: formatSantim(p.min_subtotal_santim) })}
            </span>
          ) : null}
        </span>
      ),
    },
    {
      key: "validity",
      header: t("validity"),
      cell: (p) => `${formatDateTime(p.valid_from)} – ${p.valid_to ? formatDateTime(p.valid_to) : t("noEnd")}`,
    },
    {
      key: "usage",
      header: t("usage"),
      cell: (p) => (
        <span className="flex flex-col">
          <span>{p.usage_limit === null ? t("usedUnlimited", { used: p.used_count }) : t("used", { used: p.used_count, limit: p.usage_limit })}</span>
          {p.per_user_limit !== null ? (
            <span className="text-caption text-text-secondary">{t("perUser", { limit: p.per_user_limit })}</span>
          ) : null}
        </span>
      ),
    },
    {
      key: "status",
      header: t("status"),
      cell: (p) => (
        <StatusBadge status={p.is_active ? "active" : "deleted"} label={p.is_active ? t("active") : t("inactive")} />
      ),
    },
    {
      key: "actions",
      header: t("actions"), actions: true,
      cell: (p) => (
        <span className="flex flex-wrap gap-2">
          <PromoDialog promo={p} />
          <ActionDialog
            title={t("deleteTitle", { code: p.code })}
            description={p.used_count > 0 ? t("deleteUsedBody") : t("deleteBody")}
            confirmLabel={t("delete")}
            destructive
            pending={remove.isPending}
            onConfirm={() => remove.mutateAsync(p)}
            trigger={(open) => (
              <Button size="sm" variant="ghost" onClick={open}>
                {t("delete")}
              </Button>
            )}
          />
        </span>
      ),
    },
  ];

  return (
    <>
      <PageHeader title={t("title")} description={t("subtitle")} actions={<PromoDialog />} />
      <DataTable
        caption={t("title")}
        columns={columns}
        data={query.data}
        isPending={query.isPending}
        error={query.error}
        onRetry={() => void query.refetch()}
        rowKey={(p) => p.id}
        sort=""
        emptyText={t("empty")}
      />
    </>
  );
}

interface Form {
  code: string;
  type: DiscountType;
  value: string;
  maxDiscount: string;
  minSubtotal: string;
  validFrom: string;
  validTo: string;
  usageLimit: string;
  perUserLimit: string;
  active: boolean;
}
type Errors = Partial<Record<keyof Form, string>>;

function toForm(promo: Promo | undefined): Form {
  if (!promo) {
    return {
      code: "",
      type: "percent",
      value: "",
      maxDiscount: "",
      minSubtotal: "0",
      validFrom: toLocalInput(new Date().toISOString()),
      validTo: "",
      usageLimit: "",
      perUserLimit: "1",
      active: true,
    };
  }
  return {
    code: promo.code,
    type: promo.discount_type,
    value: promo.discount_type === "percent" ? formatHundredths(promo.discount_value) : santimToEtbText(promo.discount_value),
    maxDiscount: promo.max_discount_santim === null ? "" : santimToEtbText(promo.max_discount_santim),
    minSubtotal: santimToEtbText(promo.min_subtotal_santim),
    validFrom: toLocalInput(promo.valid_from),
    validTo: toLocalInput(promo.valid_to),
    usageLimit: promo.usage_limit === null ? "" : String(promo.usage_limit),
    perUserLimit: promo.per_user_limit === null ? "" : String(promo.per_user_limit),
    active: promo.is_active,
  };
}

/** A whole number 1..MAX_LIMIT, null for empty (unlimited), false when invalid. */
function parseLimit(text: string): number | null | false {
  if (!text.trim()) return null;
  if (!/^\d+$/.test(text.trim())) return false;
  const value = Number(text.trim());
  return value >= 1 && value <= MAX_LIMIT ? value : false;
}

function PromoDialog({ promo }: { promo?: Promo }) {
  const t = useTranslations("promos");
  const client = useQueryClient();
  const [form, setForm] = useState<Form>(() => toForm(promo));
  const [errors, setErrors] = useState<Errors>({});
  const set = <K extends keyof Form>(name: K, value: Form[K]) => {
    setForm((current) => ({ ...current, [name]: value }));
  };

  const mutation = useMutation({
    mutationFn: (body: Schemas["PromoCodeCreateIn"]) => {
      if (!promo) return unwrap(api.POST("/api/v1/admin/promo-codes", { body }));
      const { code: _code, ...changes } = body;
      return unwrap(
        api.PATCH("/api/v1/admin/promo-codes/{promo_id}", { params: { path: { promo_id: promo.id } }, body: changes }),
      );
    },
    onSuccess: async () => {
      toast.success(t("saved"));
      await client.invalidateQueries({ queryKey: QUERY_KEY });
    },
  });

  function submit(): false | Promise<unknown> {
    const found: Errors = {};
    if (!promo && !CODE.test(form.code.trim())) found.code = t("codeInvalid");
    const value = form.type === "percent" ? parseHundredths(form.value) : parseEtb(form.value);
    if (value === null || value < 1) found.value = t("valueInvalid");
    else if (form.type === "percent" && value > MAX_PERCENT * 100) found.value = t("percentTooHigh");
    else if (form.type === "fixed" && value > MAX_AMOUNT_ETB_HUNDREDTHS) found.value = t("amountTooHigh");
    const maxDiscount = form.maxDiscount.trim() ? parseEtb(form.maxDiscount) : null;
    if (form.maxDiscount.trim() && (maxDiscount === null || maxDiscount < 1)) found.maxDiscount = t("amountInvalid");
    const minSubtotal = parseEtb(form.minSubtotal || "0");
    if (minSubtotal === null) found.minSubtotal = t("amountInvalid");
    const validFrom = fromLocalInput(form.validFrom);
    const validTo = fromLocalInput(form.validTo);
    if (!validFrom) found.validFrom = t("startRequired");
    if (validFrom && validTo && form.validTo <= form.validFrom) found.validTo = t("endBeforeStart");
    const usageLimit = parseLimit(form.usageLimit);
    const perUserLimit = parseLimit(form.perUserLimit);
    if (usageLimit === false) found.usageLimit = t("limitInvalid");
    if (perUserLimit === false) found.perUserLimit = t("limitInvalid");
    setErrors(found);
    if (Object.keys(found).length > 0 || value === null || minSubtotal === null || !validFrom) return false;
    if (usageLimit === false || perUserLimit === false) return false;
    return mutation.mutateAsync({
      code: form.code.trim(),
      discount_type: form.type,
      discount_value: value,
      max_discount_santim: form.type === "percent" ? maxDiscount : null,
      min_subtotal_santim: minSubtotal,
      valid_from: validFrom,
      valid_to: validTo,
      usage_limit: usageLimit,
      per_user_limit: perUserLimit,
      is_active: form.active,
    });
  }

  return (
    <FormDialog
      title={promo ? t("editTitle", { code: promo.code }) : t("newTitle")}
      description={t("timesInAdama")}
      confirmLabel={promo ? t("save") : t("create")}
      wide
      pending={mutation.isPending}
      onOpen={() => {
        setForm(toForm(promo));
        setErrors({});
      }}
      onSubmit={submit}
      trigger={(open) => (
        <Button size={promo ? "sm" : "default"} variant={promo ? "ghost" : "primary"} onClick={open}>
          {promo ? t("edit") : t("new")}
        </Button>
      )}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("code")} hint={promo ? t("codeFixed") : t("codeHint")} error={errors.code}>
          {(props) => (
            <Input
              {...props}
              className="font-mono uppercase"
              maxLength={32}
              disabled={Boolean(promo)}
              value={form.code}
              onChange={(event) => {
                set("code", event.target.value);
              }}
            />
          )}
        </Field>
        <Field label={t("type")}>
          {(props) => (
            <Select
              {...props}
              value={form.type}
              onChange={(event) => {
                set("type", event.target.value as DiscountType);
              }}
            >
              <option value="percent">{t("percent")}</option>
              <option value="fixed">{t("fixed")}</option>
            </Select>
          )}
        </Field>
        <Field label={form.type === "percent" ? t("valuePercent") : t("valueEtb")} error={errors.value}>
          {(props) => (
            <Input
              {...props}
              inputMode="decimal"
              value={form.value}
              onChange={(event) => {
                set("value", event.target.value);
              }}
            />
          )}
        </Field>
        {form.type === "percent" ? (
          <Field label={t("maxDiscount")} hint={t("maxDiscountHint")} error={errors.maxDiscount}>
            {(props) => (
              <Input
                {...props}
                inputMode="decimal"
                value={form.maxDiscount}
                onChange={(event) => {
                  set("maxDiscount", event.target.value);
                }}
              />
            )}
          </Field>
        ) : (
          <span />
        )}
        <Field label={t("minSubtotal")} error={errors.minSubtotal}>
          {(props) => (
            <Input
              {...props}
              inputMode="decimal"
              value={form.minSubtotal}
              onChange={(event) => {
                set("minSubtotal", event.target.value);
              }}
            />
          )}
        </Field>
        <span />
        <Field label={t("validFrom")} error={errors.validFrom}>
          {(props) => (
            <Input
              {...props}
              type="datetime-local"
              value={form.validFrom}
              onChange={(event) => {
                set("validFrom", event.target.value);
              }}
            />
          )}
        </Field>
        <Field label={t("validTo")} hint={t("validToHint")} error={errors.validTo}>
          {(props) => (
            <Input
              {...props}
              type="datetime-local"
              value={form.validTo}
              onChange={(event) => {
                set("validTo", event.target.value);
              }}
            />
          )}
        </Field>
        <Field label={t("usageLimit")} hint={t("unlimitedHint")} error={errors.usageLimit}>
          {(props) => (
            <Input
              {...props}
              inputMode="numeric"
              value={form.usageLimit}
              onChange={(event) => {
                set("usageLimit", event.target.value);
              }}
            />
          )}
        </Field>
        <Field label={t("perUserLimit")} hint={t("unlimitedHint")} error={errors.perUserLimit}>
          {(props) => (
            <Input
              {...props}
              inputMode="numeric"
              value={form.perUserLimit}
              onChange={(event) => {
                set("perUserLimit", event.target.value);
              }}
            />
          )}
        </Field>
      </div>
      <label className="flex items-center gap-3 text-body-sm">
        <input
          type="checkbox"
          className="size-4 shrink-0 coarse:size-5"
          checked={form.active}
          onChange={(event) => {
            set("active", event.target.checked);
          }}
        />
        {t("activeLabel")}
      </label>
    </FormDialog>
  );
}
