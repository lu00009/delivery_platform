"use client";

import { cn } from "@adamago/ui/lib/cn";
import { Button, buttonVariants } from "@adamago/ui/components/button";
import { ShoppingBag, User } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { useCart } from "@/lib/cart/use-cart";
import { useSession } from "@/lib/session";

import { useLoginDialog } from "./login-dialog";

export function CartButton() {
  const t = useTranslations("cart");
  const { view } = useCart();
  const count = view?.itemCount ?? 0;
  return (
    <Link
      href="/cart"
      className={cn(buttonVariants({ variant: "ghost", size: "icon" }), "relative")}
      aria-label={t("openCart", { count })}
      data-testid="cart-button"
    >
      <ShoppingBag aria-hidden />
      {count > 0 ? (
        <span className="absolute right-0 top-0 flex min-w-4 coarse:right-1 coarse:top-1 items-center justify-center rounded-chip bg-action px-1 text-caption leading-4 text-on-action">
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
  if (session.isPending) return <span className="size-control" aria-hidden />;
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
      className="px-2 sm:px-3"
      onClick={() => {
        openLogin();
      }}
    >
      {/* Icon only on narrow screens: room for the delivery address. */}
      <User className="sm:hidden" aria-hidden />
      <span className="hidden sm:inline">{t("signIn")}</span>
    </Button>
  );
}
