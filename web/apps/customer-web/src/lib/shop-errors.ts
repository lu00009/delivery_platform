"use client";

import { toApiError } from "@adamago/api-client";
import { useApiErrorText } from "@adamago/ui/lib/use-api-error-toast";
import { useTranslations } from "next-intl";
import { useCallback } from "react";

/** Cart, checkout and payment codes with their own message (others: the shared error texts). */
const SHOP_CODES = [
  "CART_EMPTY",
  "CART_HAS_PROBLEMS",
  "MERCHANT_CLOSED",
  "ADDRESS_NOT_SERVED",
  "DELIVERY_TOO_FAR",
  "BELOW_MIN_ORDER",
  "QUOTE_EXPIRED",
  "QUOTE_CHANGED",
  "PRODUCT_UNAVAILABLE",
  "OUT_OF_STOCK",
  "OPTION_SELECTION_INVALID",
  "QUANTITY_LIMIT_EXCEEDED",
  "CART_MERCHANT_LIMIT_REACHED",
  "ORDERS_NOT_PAYABLE",
  "PAYMENT_ALREADY_CLOSED",
  "PAYMENT_PROVIDER_ERROR",
  "PROMO_CODE_NOT_FOUND",
  "PROMO_CODE_INVALID",
  "PROMO_MIN_SUBTOTAL_NOT_MET",
  "PROMO_USAGE_LIMIT_REACHED",
  "PROMO_PER_USER_LIMIT_REACHED",
] as const;
type ShopCode = (typeof SHOP_CODES)[number];

function isShopCode(code: string): code is ShopCode {
  return (SHOP_CODES as readonly string[]).includes(code);
}

export function useShopErrorText(): (error: unknown) => string {
  const t = useTranslations("shopErrors");
  const generic = useApiErrorText();
  return useCallback(
    (error: unknown) => {
      const { code } = toApiError(error);
      return isShopCode(code) ? t(code) : generic(error).message;
    },
    [t, generic],
  );
}
