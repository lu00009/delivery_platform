"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { cn } from "@adamago/ui/lib/cn";
import { Dialog } from "@adamago/ui/components/dialog";
import { Field, FieldError } from "@adamago/ui/components/field";
import type { Schemas } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Thumb } from "@adamago/ui/components/thumb";
import { Minus, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { toast } from "sonner";

import { useCart } from "@/lib/cart/use-cart";

import { Price } from "./cards";

type Product = Schemas["PublicProductOut"];
type OptionGroup = Schemas["OptionGroupOut"];
export interface MerchantRef {
  id: string;
  slug: string | null;
  name: string;
  isOpenNow: boolean;
}

/** Ids chosen per group; the first available option preselected in a required single choice. */
function initialChoice(groups: OptionGroup[]): Record<string, string[]> {
  return Object.fromEntries(
    groups.map((g) => {
      const first = g.options.find((o) => o.is_available);
      return [g.id, g.required && g.max_select === 1 && first ? [first.id] : []];
    }),
  );
}

function groupValid(group: OptionGroup, chosen: string[]): boolean {
  const min = group.required ? Math.max(1, group.min_select) : group.min_select;
  return chosen.length >= min && chosen.length <= group.max_select;
}

export function QuantityStepper({
  value,
  onChange,
  disabled,
  label,
}: {
  value: number;
  onChange: (next: number) => void;
  disabled?: boolean;
  label: string;
}) {
  const t = useTranslations("cart");
  return (
    <div className="flex items-center gap-1" role="group" aria-label={label}>
      <Button
        type="button"
        size="icon"
        variant="ghost"
        aria-label={t("decrease")}
        disabled={disabled || value <= 1}
        onClick={() => {
          onChange(value - 1);
        }}
      >
        <Minus aria-hidden />
      </Button>
      <span className="min-w-8 text-center text-title tabular-nums" aria-live="polite">
        {value}
      </span>
      <Button
        type="button"
        size="icon"
        variant="ghost"
        aria-label={t("increase")}
        disabled={disabled || value >= 50}
        onClick={() => {
          onChange(value + 1);
        }}
      >
        <Plus aria-hidden />
      </Button>
    </div>
  );
}

/** Options, quantity and note for one product, and the add button. */
export function AddToCartForm({
  product,
  merchant,
  onAdded,
}: {
  product: Product;
  merchant: MerchantRef;
  onAdded?: () => void;
}) {
  const t = useTranslations("shop");
  const { add } = useCart();
  const [chosen, setChosen] = useState(() => initialChoice(product.option_groups));
  const [quantity, setQuantity] = useState(1);
  const [note, setNote] = useState("");
  const [showErrors, setShowErrors] = useState(false);
  const noteId = useId();

  const options = product.option_groups.flatMap((g) => g.options.filter((o) => chosen[g.id]?.includes(o.id)));
  const unit = product.price_santim + options.reduce((n, o) => n + o.price_delta_santim, 0);
  const valid = product.option_groups.every((g) => groupValid(g, chosen[g.id] ?? []));

  function toggle(group: OptionGroup, optionId: string) {
    setChosen((current) => {
      const selected = current[group.id] ?? [];
      if (group.max_select === 1) return { ...current, [group.id]: [optionId] };
      if (selected.includes(optionId)) return { ...current, [group.id]: selected.filter((id) => id !== optionId) };
      if (selected.length >= group.max_select) return current;
      return { ...current, [group.id]: [...selected, optionId] };
    });
  }

  function submit() {
    if (!valid) {
      setShowErrors(true);
      return;
    }
    add.mutate(
      {
        product: {
          id: product.id,
          name: product.name,
          imageUrl: product.thumbnail_url,
          iconKey: product.icon_key,
          priceSantim: product.price_santim,
        },
        merchant: { id: merchant.id, slug: merchant.slug, name: merchant.name },
        quantity,
        options: options.map((o) => ({ id: o.id, name: o.name, priceDeltaSantim: o.price_delta_santim })),
        note: note.trim() || null,
      },
      {
        onSuccess: () => {
          toast.success(t("added", { name: product.name }));
          onAdded?.();
        },
      },
    );
  }

  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      {product.option_groups.map((group) => {
        const selected = chosen[group.id] ?? [];
        const single = group.max_select === 1;
        const invalid = showErrors && !groupValid(group, selected);
        return (
          <fieldset key={group.id} className="flex flex-col gap-2" aria-invalid={invalid || undefined}>
            <legend className="mb-1.5 flex w-full items-baseline justify-between gap-2 text-label">
              {group.name}
              <span className="text-caption font-normal text-text-secondary">
                {group.required ? t("required") : t("optional")}
                {!single ? ` · ${t("chooseUpTo", { count: group.max_select })}` : ""}
              </span>
            </legend>
            {group.options.map((option) => (
              <label
                key={option.id}
                className={cn(
                  choiceVariants({ selected: selected.includes(option.id) }),
                  "justify-between",
                  !option.is_available && "pointer-events-none opacity-50",
                )}
              >
                <span className="flex items-center gap-3">
                  <input
                    type={single ? "radio" : "checkbox"}
                    name={group.id}
                    className="size-4 shrink-0 coarse:size-5"
                    checked={selected.includes(option.id)}
                    disabled={!option.is_available}
                    onChange={() => {
                      toggle(group, option.id);
                    }}
                  />
                  {option.name}
                </span>
                {option.price_delta_santim ? (
                  <span className="text-body-sm text-text-secondary">
                    + <Price santim={option.price_delta_santim} />
                  </span>
                ) : null}
              </label>
            ))}
            {invalid ? (
              <FieldError>
                {t("chooseOptions", { count: Math.max(1, group.min_select) })}
              </FieldError>
            ) : null}
          </fieldset>
        );
      })}

      <Field id={noteId} label={t("note")}>
        <Input
          id={noteId}
          maxLength={200}
          placeholder={t("notePlaceholder")}
          value={note}
          onChange={(event) => {
            setNote(event.target.value);
          }}
        />
      </Field>

      {!merchant.isOpenNow ? <p className="text-body-sm text-text-secondary">{t("closedCanStillAdd")}</p> : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <QuantityStepper value={quantity} onChange={setQuantity} label={t("quantity")} />
        <Button type="submit" size="lg" disabled={add.isPending} className="flex-1" data-testid="add-to-cart">
          {t("addToCart")} · <Price santim={unit * quantity} />
        </Button>
      </div>
    </form>
  );
}

/** A product row on the merchant page; opens the options dialog. */
export function ProductRow({ product, merchant, href }: { product: Product; merchant: MerchantRef; href: string }) {
  const t = useTranslations("shop");
  const [open, setOpen] = useState(false);
  return (
    <li className="flex gap-3 rounded-card border border-border bg-surface p-3 transition-colors hover:border-border-strong">
      <a href={href} className="flex min-w-0 flex-1 gap-3" onClick={(event) => {
        // Plain click: options in a dialog; new-tab clicks follow the shareable product link.
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
        event.preventDefault();
        setOpen(true);
      }}>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h3 className="text-label">{product.name}</h3>
          {product.description ? (
            <p className="line-clamp-2 text-body-sm text-text-secondary">{product.description}</p>
          ) : null}
          <Price santim={product.price_santim} className="mt-auto text-body-sm" />
        </div>
        <Thumb src={product.thumbnail_url} iconKey={product.icon_key} iconSize={72} alt="" className="size-20 shrink-0 rounded-input sm:size-24" />
      </a>
      <Dialog
        size="md"
        closeOnBackdrop
        open={open}
        onClose={() => {
          setOpen(false);
        }}
        title={product.name}
      >
        {product.description ? <p className="text-body-sm text-text-secondary">{product.description}</p> : null}
        <AddToCartForm
          product={product}
          merchant={merchant}
          onAdded={() => {
            setOpen(false);
          }}
        />
        <a href={href} className="text-body-sm text-action underline-offset-4 hover:underline">
          {t("productDetails")}
        </a>
      </Dialog>
    </li>
  );
}
