"use client";

import { toApiError, unwrap } from "@adamago/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect } from "react";
import { toast } from "sonner";

import { browserApi } from "../browser-api";
import { useSession } from "../session";
import { readLocalCart, removeLocalLine } from "./local-cart";
import { CART_QUERY_KEY, useLocalCart } from "./use-cart";

let merging: Promise<number> | null = null;

async function moveLines(): Promise<number> {
  let refused = 0;
  for (const line of readLocalCart()) {
    try {
      await unwrap(
        browserApi.POST("/api/v1/cart/items", {
          // The line's key: a merge cut short and run again cannot add it twice.
          params: { header: { "Idempotency-Key": `merge-${line.key}` } },
          body: { product_id: line.productId, quantity: line.quantity, option_ids: line.optionIds, note: line.note },
        }),
      );
      removeLocalLine(line.key);
    } catch (error) {
      const { status } = toApiError(error);
      if (status === 0 || status === 401 || status >= 500) break; // keep the rest for the next try
      refused += 1; // unavailable product, merchant limit...: it can never be added
      removeLocalLine(line.key);
    }
  }
  return refused;
}

/**
 * Moves the lines kept in this browser into the signed-in customer's server
 * cart and forgets them here. Concurrent callers share one run. Resolves to
 * the number of lines the server refused.
 */
export function mergeLocalCart(): Promise<number> {
  merging ??= moveLines().finally(() => {
    merging = null;
  });
  return merging;
}

/** Runs the merge whenever a signed-in customer has lines in this browser (dialog, sign-in page, Google). */
export function CartMerge() {
  const t = useTranslations("cart");
  const client = useQueryClient();
  const session = useSession();
  const local = useLocalCart();
  const signedIn = Boolean(session.data);

  useEffect(() => {
    if (!signedIn || local.length === 0) return;
    void mergeLocalCart().then(async (refused) => {
      await client.invalidateQueries({ queryKey: CART_QUERY_KEY });
      if (refused > 0) toast.warning(t("mergeRefused", { count: refused }));
    });
  }, [signedIn, local, client, t]);

  return null;
}
