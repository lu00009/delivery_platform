"use client";

import { cn } from "@adamago/ui/lib/cn";
import { Button, buttonVariants } from "@adamago/ui/components/button";
import { ShoppingBag, User } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { useCart } from "@/lib/cart/use-cart";
import { useHydrated } from "@/lib/hydrated";
import { useSession } from "@/lib/session";

import { useLoginDialog } from "./login-dialog";

export function CartButton() {
  const t = useTranslations("cart");
  const { view } = useCart();
  const hydrated = useHydrated();
  const count = hydrated ? (view?.itemCount ?? 0) : 0;
  return (
    <Link
      href="/cart"
      className={cn(buttonVariants({ variant: "ghost", size: "icon" }), "relative")}
      aria-label={t("openCart", { count })}
      data-testid="cart-button"
    >
      <ShoppingBag aria-hidden />
      {count > 0 ? (
        <span className="absolute right-0 top-0 flex min-w-4 items-center justify-center rounded-chip bg-action px-1 text-caption leading-4 text-on-action coarse:right-1 coarse:top-1">
          {count}
        </span>
      ) : null}
    </Link>
  );
}

export function AccountButton() {
  const t = useTranslations("shop");
  const session = useSession();
  const openLogin = useLoginDialog();
  const hydrated = useHydrated();
  if (!hydrated || session.isPending) return <span className="size-control" aria-hidden />;
  if (session.data) {
    return (
      <Link
        href="/orders"
        className={buttonVariants({ variant: "ghost", size: "icon" })}
        aria-label={t("myOrders")}
      >
        <User aria-hidden />
      </Link>
    );
  }
  return (
    <Button
      variant="secondary"
      aria-label={t("signIn")}
      // On phones an icon like the cart beside it: room for the delivery address.
      className="max-sm:size-control max-sm:border-transparent max-sm:bg-transparent max-sm:px-0"
      onClick={() => {
        openLogin();
      }}
    >
      <User className="sm:hidden" aria-hidden />
      <span className="hidden sm:inline">{t("signIn")}</span>
    </Button>
  );
}
