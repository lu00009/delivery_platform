"use client";

import { EmptyState } from "@adamago/ui/components/states";
import { FieldError } from "@adamago/ui/components/field";
import { Button } from "@adamago/ui/components/button";
import { Skeleton } from "@adamago/ui/components/skeleton";
import { Thumb } from "@adamago/ui/components/thumb";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { mergeLocalCart } from "@/lib/cart/cart-merge";
import { CART_QUERY_KEY, type CartProblem, useCart } from "@/lib/cart/use-cart";
import { useHydrated } from "@/lib/hydrated";

import { QuantityStepper } from "./add-to-cart";
import { merchantHref, OpenBadge, Price } from "./cards";
import { useLoginDialog } from "./login-dialog";
import { LoadError } from "./states";

export function CartView() {
  const t = useTranslations("cart");
  const router = useRouter();
  const client = useQueryClient();
  const openLogin = useLoginDialog();
  const cart = useCart();
  const hydrated = useHydrated();
  const [continuing, setContinuing] = useState(false);

  if (cart.error && !cart.view) return <LoadError error={cart.error} onRetry={() => void cart.refetch()} />;
  if (!hydrated || cart.isLoading || !cart.view) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        <Skeleton className="h-24 w-full rounded-card" />
        <Skeleton className="h-24 w-full rounded-card" />
      </div>
    );
  }
  const { view } = cart;
  if (view.groups.length === 0) {
    return (
      <EmptyState
        title={t("emptyTitle")}
        body={t("emptyBody")}
        action={
          <Button asChild variant="secondary">
            <Link href="/">{t("browse")}</Link>
          </Button>
        }
      />
    );
  }

  function checkout() {
    if (cart.signedIn) {
      router.push("/checkout");
      return;
    }
    openLogin(() => {
      setContinuing(true);
      void mergeLocalCart()
        .then(() => client.invalidateQueries({ queryKey: CART_QUERY_KEY }))
        .finally(() => {
          router.push("/checkout");
        });
    });
  }

  const busy = cart.setQuantity.isPending || cart.remove.isPending;

  return (
    <div className="flex flex-col gap-5 lg:grid lg:grid-cols-[1fr_22rem] lg:items-start lg:gap-8">
      <div className="flex flex-col gap-5">
        {view.groups.map((group) => (
          <section key={group.merchantId} className="flex flex-col gap-2 rounded-card border border-border bg-surface p-4">
            <header className="flex flex-wrap items-center justify-between gap-2">
              <Link href={merchantHref({ id: group.merchantId, slug: group.merchantSlug })} className="font-display text-title hover:underline">
                {group.merchantName}
              </Link>
              {group.isOpenNow !== null ? <OpenBadge open={group.isOpenNow} /> : null}
            </header>
            <ul className="flex flex-col divide-y divide-border">
              {group.lines.map((line) => (
                <li key={line.id} className="flex flex-wrap gap-3 py-3" data-testid="cart-line">
                  <Thumb src={line.imageUrl} iconKey={line.iconKey} alt="" className="size-16 shrink-0 rounded-input" />
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="text-label">{line.name}</span>
                    {line.optionNames.length > 0 ? (
                      <span className="text-body-sm text-text-secondary">{line.optionNames.join(", ")}</span>
                    ) : null}
                    {line.note ? <span className="text-body-sm italic text-text-secondary">“{line.note}”</span> : null}
                    {line.problems.map((problem) => (
                      <ProblemNote key={problem} problem={problem} />
                    ))}
                    <Price santim={line.lineTotalSantim} className="text-body-sm" />
                  </div>
                  <div className="flex w-full items-center justify-between sm:w-auto sm:flex-col sm:items-end">
                    <QuantityStepper
                      label={t("quantityOf", { name: line.name })}
                      value={line.quantity}
                      disabled={busy}
                      onChange={(quantity) => {
                        cart.setQuantity.mutate({ id: line.id, quantity });
                      }}
                    />
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={busy}
                      onClick={() => {
                        cart.remove.mutate(line.id);
                      }}
                    >
                      <Trash2 aria-hidden />
                      {t("remove")}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
            <p className="flex justify-between border-t border-border pt-3 text-body-sm">
              <span>{t("merchantSubtotal")}</span>
              <Price santim={group.subtotalSantim} />
            </p>
          </section>
        ))}
      </div>

      <div className="sticky bottom-0 -mx-4 flex flex-col gap-3 border-t border-border bg-surface px-4 py-4 sm:static sm:mx-0 sm:rounded-card sm:border lg:sticky lg:bottom-auto lg:top-24">
        <p className="flex justify-between text-title">
          <span>{t("subtotal", { count: view.itemCount })}</span>
          <Price santim={view.subtotalSantim} />
        </p>
        <p className="text-caption font-normal text-text-secondary">{t("feesAtCheckout")}</p>
        {view.hasProblems ? (
          <FieldError>
            {t("fixProblems")}
          </FieldError>
        ) : null}
        <Button size="lg" onClick={checkout} disabled={view.hasProblems || continuing} data-testid="go-to-checkout">
          {cart.signedIn ? t("checkout") : t("signInToCheckout")}
        </Button>
      </div>
    </div>
  );
}

function ProblemNote({ problem }: { problem: CartProblem }) {
  const t = useTranslations("cart.problems");
  return (
    <span className="flex items-center gap-1 text-body-sm text-error">
      <AlertTriangle className="size-4 shrink-0" aria-hidden />
      {t(problem)}
    </span>
  );
}
