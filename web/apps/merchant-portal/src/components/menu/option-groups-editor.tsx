"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { type SubmitEvent, useId, useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { Section } from "@/components/section";
import { Switch } from "@/components/switch";
import { api } from "@/lib/api";
import { useErrorToast } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { parseEtb, santimToInput } from "@/lib/money";

import { menuKeys, type OptionGroup, type Product } from "./queries";

type Option = Schemas["OptionOut"];

/**
 * Choices on a product, e.g. "Size" (pick exactly 1) or "Extras" (pick 0 to
 * 3). A group is required exactly when customers must pick at least one.
 * Each group and option saves on its own.
 */
export function OptionGroupsEditor({ merchantId, product }: { merchantId: string; product: Product }) {
  const t = useTranslations("options");
  const [adding, setAdding] = useState(false);
  return (
    <Section title={t("title")} description={t("hint")}>
      {product.option_groups.length === 0 && !adding ? (
        <p className="text-body-sm text-text-secondary">{t("empty")}</p>
      ) : null}
      {product.option_groups.map((group) => (
        <GroupCard key={`${group.id}-${group.name}-${group.min_select}-${group.max_select}`} merchantId={merchantId} productId={product.id} group={group} />
      ))}
      {adding ? (
        <GroupForm
          merchantId={merchantId}
          productId={product.id}
          group={null}
          nextSort={nextSort(product.option_groups)}
          onDone={() => {
            setAdding(false);
          }}
        />
      ) : (
        <Button variant="secondary" className="self-start" onClick={() => { setAdding(true); }}>
          <Plus aria-hidden />
          {t("addGroup")}
        </Button>
      )}
    </Section>
  );
}

/** One past the highest position, so a new entry goes last. */
function nextSort(items: { sort_order: number }[]): number {
  return items.reduce((max, item) => Math.max(max, item.sort_order + 1), 0);
}

function useRefreshProduct(merchantId: string, productId: string) {
  const client = useQueryClient();
  return async () => {
    await client.invalidateQueries({ queryKey: menuKeys.product(merchantId, productId) });
    await client.invalidateQueries({ queryKey: menuKeys.all(merchantId) });
  };
}

function GroupCard({ merchantId, productId, group }: { merchantId: string; productId: string; group: OptionGroup }) {
  const t = useTranslations("options");
  const tc = useTranslations("common");
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const refresh = useRefreshProduct(merchantId, productId);
  const showError = useErrorToast();
  const remove = useMutation({
    mutationFn: () =>
      unwrap(
        api.DELETE("/api/v1/merchants/{merchant_id}/option-groups/{group_id}", {
          params: { path: { merchant_id: merchantId, group_id: group.id } },
        }),
      ),
    meta: { silent: true },
    onError: showError,
    onSuccess: refresh,
  });

  return (
    <div className="flex flex-col gap-3 rounded-card border border-border p-4">
      {editing ? (
        <GroupForm merchantId={merchantId} productId={productId} group={group} onDone={() => { setEditing(false); }} />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="flex flex-col">
            <span className="text-title">{group.name}</span>
            <span className="text-caption text-text-secondary">
              {t("rule", { min: group.min_select, max: group.max_select })} · {group.required ? t("required") : t("optional")}
            </span>
          </span>
          <span className="flex gap-1">
            <Button size="sm" variant="ghost" onClick={() => { setEditing(true); }}>
              {t("editGroup")}
            </Button>
            <Button size="sm" variant="ghost" aria-label={t("deleteGroup", { name: group.name })} onClick={() => { setDeleting(true); }}>
              <Trash2 aria-hidden />
            </Button>
          </span>
        </div>
      )}
      <ul className="flex flex-col gap-2">
        {group.options.map((option) => (
          <li key={`${option.id}-${option.name}-${option.price_delta_santim}-${String(option.is_available)}`}>
            <OptionRow merchantId={merchantId} productId={productId} groupId={group.id} option={option} />
          </li>
        ))}
        <li>
          <OptionRow
            merchantId={merchantId}
            productId={productId}
            groupId={group.id}
            option={null}
            nextSort={nextSort(group.options)}
          />
        </li>
      </ul>
      <ConfirmDialog
        open={deleting}
        title={t("deleteGroupTitle", { name: group.name })}
        description={t("deleteGroupBody")}
        confirmLabel={tc("delete")}
        destructive
        pending={remove.isPending}
        onCancel={() => { setDeleting(false); }}
        onConfirm={() => {
          remove.mutate(undefined, { onSettled: () => { setDeleting(false); } });
        }}
      />
    </div>
  );
}

function GroupForm({
  merchantId,
  productId,
  group,
  nextSort = 0,
  onDone,
}: {
  merchantId: string;
  productId: string;
  group: OptionGroup | null;
  /** Position for a new group: after the existing ones. */
  nextSort?: number;
  onDone: () => void;
}) {
  const t = useTranslations("options");
  const tc = useTranslations("common");
  const id = useId();
  const refresh = useRefreshProduct(merchantId, productId);
  const showError = useErrorToast();
  const [name, setName] = useState(group?.name ?? "");
  const [min, setMin] = useState(String(group?.min_select ?? 0));
  const [max, setMax] = useState(String(group?.max_select ?? 1));
  const [error, setError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: { name: string; min_select: number; max_select: number; required: boolean }) =>
      group
        ? unwrap(
            api.PATCH("/api/v1/merchants/{merchant_id}/option-groups/{group_id}", {
              params: { path: { merchant_id: merchantId, group_id: group.id } },
              body,
            }),
          )
        : unwrap(
            api.POST("/api/v1/merchants/{merchant_id}/products/{product_id}/option-groups", {
              params: { path: { merchant_id: merchantId, product_id: productId } },
              body: { ...body, sort_order: nextSort, options: [] },
            }),
          ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      await refresh();
      onDone();
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const minimum = Number.parseInt(min, 10);
    const maximum = Number.parseInt(max, 10);
    if (!name.trim()) {
      setError(t("nameRequired"));
      return;
    }
    if (!/^\d+$/.test(min) || !/^\d+$/.test(max) || maximum < 1 || maximum > 50 || minimum > maximum) {
      setError(t("rangeInvalid"));
      return;
    }
    setError(null);
    save.mutate({ name: name.trim(), min_select: minimum, max_select: maximum, required: minimum >= 1 });
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <label className="flex flex-1 flex-col gap-1 text-body-sm" htmlFor={`${id}-name`}>
        {t("groupName")}
        <Input id={`${id}-name`} maxLength={100} placeholder={t("groupNamePlaceholder")} value={name} onChange={(e) => { setName(e.target.value); }} />
      </label>
      <label className="flex w-24 flex-col gap-1 text-body-sm" htmlFor={`${id}-min`}>
        {t("min")}
        <Input id={`${id}-min`} inputMode="numeric" value={min} onChange={(e) => { setMin(e.target.value); }} />
      </label>
      <label className="flex w-24 flex-col gap-1 text-body-sm" htmlFor={`${id}-max`}>
        {t("max")}
        <Input id={`${id}-max`} inputMode="numeric" value={max} onChange={(e) => { setMax(e.target.value); }} />
      </label>
      <Button type="button" variant="ghost" onClick={onDone}>
        {tc("cancel")}
      </Button>
      <Button type="submit" disabled={save.isPending}>
        {tc("save")}
      </Button>
      <p className="w-full text-caption text-text-secondary">{t("rangeHint")}</p>
      {error ? (
        <p role="alert" className="w-full text-body-sm text-error">
          {error}
        </p>
      ) : null}
    </form>
  );
}

/** One option (or, with `option` null, the row that adds one). */
function OptionRow({
  merchantId,
  productId,
  groupId,
  option,
  nextSort = 0,
}: {
  merchantId: string;
  productId: string;
  groupId: string;
  option: Option | null;
  /** Position for a new option: after the existing ones. */
  nextSort?: number;
}) {
  const t = useTranslations("options");
  const tc = useTranslations("common");
  const format = useFormat();
  const refresh = useRefreshProduct(merchantId, productId);
  const showError = useErrorToast();
  const [name, setName] = useState(option?.name ?? "");
  const [price, setPrice] = useState(option ? santimToInput(option.price_delta_santim) : "0");
  const [error, setError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: { name?: string; price_delta_santim?: number; is_available?: boolean }) =>
      option
        ? unwrap(
            api.PATCH("/api/v1/merchants/{merchant_id}/options/{option_id}", {
              params: { path: { merchant_id: merchantId, option_id: option.id } },
              body,
            }),
          )
        : unwrap(
            api.POST("/api/v1/merchants/{merchant_id}/option-groups/{group_id}/options", {
              params: { path: { merchant_id: merchantId, group_id: groupId } },
              body: {
                name: body.name ?? "",
                price_delta_santim: body.price_delta_santim ?? 0,
                is_available: true,
                sort_order: nextSort,
              },
            }),
          ),
    meta: { silent: true },
    onError: showError,
    onSuccess: async () => {
      if (!option) {
        setName("");
        setPrice("0");
      }
      await refresh();
    },
  });
  const remove = useMutation({
    mutationFn: () => {
      if (!option) throw new Error("nothing to delete");
      return unwrap(
        api.DELETE("/api/v1/merchants/{merchant_id}/options/{option_id}", {
          params: { path: { merchant_id: merchantId, option_id: option.id } },
        }),
      );
    },
    meta: { silent: true },
    onError: showError,
    onSuccess: refresh,
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const delta = parseEtb(price);
    if (!name.trim()) {
      setError(t("optionNameRequired"));
      return;
    }
    if (delta === null || delta > 100_000_000) {
      setError(t("priceInvalid"));
      return;
    }
    setError(null);
    save.mutate({ name: name.trim(), price_delta_santim: delta });
  }

  const changed = option ? name !== option.name || price !== santimToInput(option.price_delta_santim) : true;

  return (
    <form noValidate onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <Input
        aria-label={option ? t("optionNameOf", { name: option.name }) : t("newOptionName")}
        placeholder={option ? undefined : t("newOptionName")}
        maxLength={100}
        className="min-h-10 flex-1"
        value={name}
        onChange={(e) => { setName(e.target.value); }}
      />
      <Input
        aria-label={t("priceDelta")}
        inputMode="decimal"
        className="min-h-10 w-28"
        value={price}
        onChange={(e) => { setPrice(e.target.value); }}
      />
      {option ? (
        <>
          <span className="hidden text-caption text-text-secondary sm:inline">+{format.money(option.price_delta_santim)}</span>
          <Switch
            checked={option.is_available}
            label={t("optionAvailable", { name: option.name })}
            disabled={save.isPending}
            onChange={(isAvailable) => { save.mutate({ is_available: isAvailable }); }}
          />
          {changed ? (
            <Button type="submit" size="sm" disabled={save.isPending}>
              {tc("save")}
            </Button>
          ) : null}
          <Button type="button" size="sm" variant="ghost" aria-label={t("deleteOption", { name: option.name })} disabled={remove.isPending} onClick={() => { remove.mutate(); }}>
            <Trash2 aria-hidden />
          </Button>
        </>
      ) : (
        <Button type="submit" size="sm" variant="secondary" disabled={save.isPending}>
          <Plus aria-hidden />
          {t("addOption")}
        </Button>
      )}
      {error ? (
        <p role="alert" className="w-full text-body-sm text-error">
          {error}
        </p>
      ) : null}
    </form>
  );
}
