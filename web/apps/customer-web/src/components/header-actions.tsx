"use client";

import { Button } from "@adamago/ui/components/button";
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
      className="relative flex size-12 items-center justify-center rounded-input hover:bg-surface-2"
      aria-label={t("openCart", { count })}
      data-testid="cart-button"
    >
      <ShoppingBag className="size-6" aria-hidden />
      {count > 0 ? (
        <span className="absolute right-1 top-1 flex min-w-5 items-center justify-center rounded-chip bg-action px-1 text-caption font-medium text-on-action">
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
  if (session.isPending) return <span className="size-12" aria-hidden />;
  if (session.data) {
    return (
      <Link
        href="/orders"
        className="flex size-12 items-center justify-center rounded-input hover:bg-surface-2"
        aria-label={t("myOrders")}
      >
        <User className="size-6" aria-hidden />
      </Link>
    );
  }
  return (
    <Button
      size="sm"
      variant="secondary"
      aria-label={t("signIn")}
      className="size-12 px-0 sm:size-auto sm:px-3"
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
