"use client";

import { choiceVariants } from "@adamago/ui/components/choice";
import { cn } from "@adamago/ui/lib/cn";
import { EmptyState } from "@adamago/ui/components/states";
import { Field, FieldError } from "@adamago/ui/components/field";
import { type Schemas, toApiError, unwrap } from "@adamago/api-client";
import { Button } from "@adamago/ui/components/button";
import { Input } from "@adamago/ui/components/input";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";

import { browserApi, newIdempotencyKey } from "@/lib/browser-api";
import { CART_QUERY_KEY, useServerCart } from "@/lib/cart/use-cart";
import { savePendingPayment } from "@/lib/pending-payment";
import { useShopErrorText } from "@/lib/shop-errors";

import { AddressForm } from "./address-form";
import { Price } from "./cards";
import { LoadError } from "./states";

type PaymentMethod = Schemas["PaymentMethod"];
const METHODS: PaymentMethod[] = ["telebirr", "cbe_birr", "chapa"];

export function CheckoutView() {
  const t = useTranslations("checkout");
  const shopError = useShopErrorText();
  const client = useQueryClient();
  const cart = useServerCart(true);
  const addresses = useQuery({
    queryKey: ["addresses"],
    queryFn: () => unwrap(browserApi.GET("/api/v1/me/addresses")),
  });
  const [chosenAddressId, setAddressId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [promoInput, setPromoInput] = useState("");
  const [promo, setPromo] = useState<string | null>(null);
  const [method, setMethod] = useState<PaymentMethod>("telebirr");
  const promoId = useId();

  // The one chosen here, else the default address, else the first one.
  const items = addresses.data?.items ?? [];
  const addressId =
    chosenAddressId && items.some((a) => a.id === chosenAddressId)
      ? chosenAddressId
      : ((items.find((a) => a.is_default) ?? items[0])?.id ?? null);

  const hasItems = (cart.data?.item_count ?? 0) > 0;
  const quote = useQuery({
    queryKey: ["quote", addressId, promo, cart.data?.subtotal_santim, cart.data?.item_count],
    queryFn: () =>
      unwrap(browserApi.POST("/api/v1/checkout/quote", { body: { address_id: addressId ?? "", promo_code: promo } })),
    enabled: Boolean(addressId) && hasItems && !cart.data?.has_problems,
    retry: false,
    staleTime: 0,
    meta: { silent: true },
  });

  // A quote is valid until expires_at: ask for a fresh one just before.
  useEffect(() => {
    if (!quote.data) return;
    const ms = new Date(quote.data.expires_at).getTime() - Date.now() - 5_000;
    const timer = setTimeout(() => void quote.refetch(), Math.max(1_000, ms));
    return () => {
      clearTimeout(timer);
    };
  }, [quote.data, quote]);

  // One Idempotency-Key per (quote, method): a double click or a retry after a
  // lost response places the order once; a new quote or method is a new order.
  const placeKey = useRef<{ for: string; key: string } | null>(null);
  function keyFor(quoteId: string): string {
    const scope = `${quoteId}:${method}`;
    if (placeKey.current?.for !== scope) placeKey.current = { for: scope, key: newIdempotencyKey() };
    return placeKey.current.key;
  }

  const place = useMutation({
    meta: { silent: true },
    mutationFn: async (current: Schemas["QuoteOut"]) => {
      const placed = await unwrap(
        browserApi.POST("/api/v1/checkout/place", {
          params: { header: { "Idempotency-Key": keyFor(current.quote_id) } },
          body: { quote_id: current.quote_id, payment_method: method },
        }),
      );
      const payment = await unwrap(
        browserApi.POST("/api/v1/payments/initiate", {
          // Per checkout group: retrying after a failure here reuses the same payment.
          params: { header: { "Idempotency-Key": `pay-${placed.checkout_group_id}` } },
          body: { checkout_group_id: placed.checkout_group_id },
        }),
      );
      savePendingPayment({
        paymentId: payment.payment_id,
        checkoutGroupId: placed.checkout_group_id,
        orderIds: placed.orders.map((o) => o.id),
      });
      return payment;
    },
    onSuccess: (payment) => {
      void client.invalidateQueries({ queryKey: CART_QUERY_KEY });
      window.location.assign(payment.checkout_url); // the provider's page, then /checkout/return
    },
    onError: (error) => {
      const { code } = toApiError(error);
      if (code === "QUOTE_EXPIRED" || code === "QUOTE_CHANGED") void quote.refetch();
    },
  });

  if (cart.isPending || addresses.isPending) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-32 w-full rounded-card" />
        <Skeleton className="h-48 w-full rounded-card" />
      </div>
    );
  }
  if (cart.isError) return <LoadError error={cart.error} onRetry={() => void cart.refetch()} />;
  if (addresses.isError) return <LoadError error={addresses.error} onRetry={() => void addresses.refetch()} />;
  if (!hasItems && !place.isSuccess) {
    return (
      <EmptyState
        title={t("emptyTitle")}
        action={
          <Button asChild variant="secondary">
            <Link href="/">{t("browse")}</Link>
          </Button>
        }
      />
    );
  }

  const noAddresses = addresses.data.items.length === 0;

  return (
    <div className="grid gap-5 md:grid-cols-[1fr_20rem] lg:grid-cols-[1fr_22rem] lg:gap-8">
      <div className="flex flex-col gap-5">
        <section className="flex flex-col gap-3 rounded-card border border-border bg-surface p-4" aria-labelledby="address-heading">
          <h2 id="address-heading" className="font-display text-title">
            {t("deliveryAddress")}
          </h2>
          {noAddresses || adding ? (
            <AddressForm
              onSaved={(address) => {
                setAddressId(address.id);
                setAdding(false);
              }}
              onCancel={noAddresses ? undefined : () => { setAdding(false); }}
            />
          ) : (
            <>
              <ul className="flex flex-col gap-2" role="radiogroup" aria-labelledby="address-heading">
                {addresses.data.items.map((address) => (
                  <li key={address.id}>
                    <label className={cn(choiceVariants({ selected: addressId === address.id }), "items-start")}>
                      <input
                        type="radio"
                        name="address"
                        className="mt-0.5 size-4 shrink-0 coarse:size-5"
                        checked={addressId === address.id}
                        onChange={() => {
                          setAddressId(address.id);
                        }}
                      />
                      <span className="flex flex-col">
                        <span>{address.address_text}</span>
                        {address.landmark ? <span className="font-normal text-text-secondary">{address.landmark}</span> : null}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
              <Button variant="secondary" size="sm" className="self-start" onClick={() => { setAdding(true); }}>
                {t("addAddress")}
              </Button>
            </>
          )}
        </section>

        <section className="flex flex-col gap-3 rounded-card border border-border bg-surface p-4" aria-labelledby="pay-heading">
          <h2 id="pay-heading" className="font-display text-title">
            {t("paymentMethod")}
          </h2>
          <div className="flex flex-col gap-2" role="radiogroup" aria-labelledby="pay-heading">
            {METHODS.map((value) => (
              <label key={value} className={choiceVariants({ selected: method === value })}>
                <input
                  type="radio"
                  name="method"
                  className="size-4 shrink-0 coarse:size-5"
                  checked={method === value}
                  onChange={() => {
                    setMethod(value);
                  }}
                />
                {t(`methods.${value}`)}
              </label>
            ))}
          </div>
          <p className="text-caption font-normal text-text-secondary">{t("digitalOnly")}</p>
        </section>
      </div>

      <aside className="flex flex-col gap-4 self-start rounded-card border border-border bg-surface p-4 md:sticky md:top-24" aria-labelledby="summary-heading">
        <h2 id="summary-heading" className="font-display text-title">
          {t("summary")}
        </h2>
        <form
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setPromo(promoInput.trim() ? promoInput.trim().toUpperCase() : null);
          }}
        >
          <Field id={promoId} label={t("promo")} className="flex-1">
            <Input id={promoId} maxLength={32} value={promoInput} onChange={(event) => { setPromoInput(event.target.value); }} />
          </Field>
          <Button type="submit" variant="secondary">
            {t("apply")}
          </Button>
        </form>

        {cart.data.has_problems ? (
          <p role="alert" className="text-body-sm text-error">
            {t("cartProblems")} <Link href="/cart" className="underline">{t("reviewCart")}</Link>
          </p>
        ) : !addressId ? (
          <p className="text-body-sm text-text-secondary">{t("chooseAddress")}</p>
        ) : quote.isPending ? (
          <Skeleton className="h-40 w-full" />
        ) : quote.isError ? (
          <div role="alert" className="flex flex-col gap-2">
            <p className="text-body-sm text-error">{shopError(quote.error)}</p>
            {promo ? (
              <Button variant="ghost" size="sm" onClick={() => { setPromo(null); setPromoInput(""); }}>
                {t("removePromo")}
              </Button>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => void quote.refetch()}>
                {t("retryQuote")}
              </Button>
            )}
          </div>
        ) : (
          <QuoteBreakdown quote={quote.data} />
        )}

        {place.isError ? (
          <FieldError>
            {shopError(place.error)}
          </FieldError>
        ) : null}
        <Button
          size="lg"
          data-testid="place-order"
          disabled={!quote.data || quote.isFetching || place.isPending || place.isSuccess}
          onClick={() => {
            if (quote.data) place.mutate(quote.data);
          }}
        >
          {place.isPending || place.isSuccess ? (
            t("redirecting")
          ) : quote.data ? (
            <>
              {t("placeAndPay")} · <Price santim={quote.data.total_santim} />
            </>
          ) : (
            t("place")
          )}
        </Button>
      </aside>
    </div>
  );
}

function QuoteBreakdown({ quote }: { quote: Schemas["QuoteOut"] }) {
  const t = useTranslations("checkout");
  const row = (label: string, santim: number, negative = false) => (
    <div className="flex justify-between gap-2">
      <dt>{label}</dt>
      <dd>
        {negative ? "− " : ""}
        <Price santim={santim} />
      </dd>
    </div>
  );
  return (
    <div className="flex flex-col gap-3 text-body-sm" data-testid="quote">
      {quote.groups.length > 1
        ? quote.groups.map((g) => (
            <dl key={g.merchant_id} className="flex flex-col gap-1 border-b border-border pb-2">
              <dt className="font-medium">{g.merchant_name}</dt>
              {row(t("subtotal"), g.subtotal_santim)}
              {row(t("deliveryFee"), g.delivery_fee_santim)}
            </dl>
          ))
        : null}
      <dl className="flex flex-col gap-1">
        {row(t("subtotal"), quote.subtotal_santim)}
        {row(t("deliveryFee"), quote.delivery_fee_santim)}
        {row(t("serviceFee"), quote.service_fee_santim)}
        {quote.discount_santim > 0 ? row(t("discount", { code: quote.promo_code ?? "" }), quote.discount_santim, true) : null}
        <div className="mt-1 flex justify-between gap-2 border-t border-border pt-2 text-title">
          <dt>{t("total")}</dt>
          <dd>
            <Price santim={quote.total_santim} />
          </dd>
        </div>
      </dl>
    </div>
  );
}
