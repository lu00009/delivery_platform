"use client";

import { type Schemas, unwrap } from "@adamago/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { browserApi, newIdempotencyKey } from "../browser-api";
import { useSession } from "../session";
import {
  addLocalLine,
  type LocalCartLine,
  readLocalCart,
  removeLocalLine,
  serverSnapshot,
  setLocalQuantity,
  subscribeLocalCart,
} from "./local-cart";

export const CART_QUERY_KEY = ["cart"] as const;

type CartOut = Schemas["CartOut"];
export type CartProblem = Schemas["CartItemProblemOut"]["code"];

/** One line, the same shape whether it lives in this browser or on the server. */
export interface CartLine {
  id: string;
  productId: string;
  name: string;
  imageUrl: string | null;
  /** The picture to show without an image; undefined on older lines of a browser cart. */
  iconKey: string | undefined;
  quantity: number;
  optionNames: string[];
  note: string | null;
  unitPriceSantim: number;
  lineTotalSantim: number;
  problems: CartProblem[];
}

export interface CartGroup {
  merchantId: string;
  merchantName: string;
  merchantSlug: string | null;
  /** Unknown (null) for a cart kept in this browser. */
  isOpenNow: boolean | null;
  subtotalSantim: number;
  lines: CartLine[];
}

export interface CartView {
  /** "local": anonymous, in this browser; "server": the signed-in customer's cart. */
  source: "local" | "server";
  groups: CartGroup[];
  itemCount: number;
  subtotalSantim: number;
  hasProblems: boolean;
}

export interface AddToCartInput {
  product: { id: string; name: string; imageUrl: string | null; iconKey: string; priceSantim: number };
  merchant: { id: string; slug: string | null; name: string };
  quantity: number;
  options: { id: string; name: string; priceDeltaSantim: number }[];
  note: string | null;
}

export function useLocalCart(): readonly LocalCartLine[] {
  return useSyncExternalStore(subscribeLocalCart, readLocalCart, serverSnapshot);
}

function fromLocal(lines: readonly LocalCartLine[]): CartView {
  const groups = new Map<string, CartGroup>();
  for (const line of lines) {
    const group =
      groups.get(line.merchantId) ??
      ({
        merchantId: line.merchantId,
        merchantName: line.merchantName,
        merchantSlug: line.merchantSlug,
        isOpenNow: null,
        subtotalSantim: 0,
        lines: [],
      } satisfies CartGroup);
    const total = line.unitPriceSantim * line.quantity;
    group.lines.push({
      id: line.key,
      productId: line.productId,
      name: line.name,
      imageUrl: line.imageUrl,
      iconKey: line.iconKey,
      quantity: line.quantity,
      optionNames: line.optionNames,
      note: line.note,
      unitPriceSantim: line.unitPriceSantim,
      lineTotalSantim: total,
      problems: [],
    });
    group.subtotalSantim += total;
    groups.set(line.merchantId, group);
  }
  const all = [...groups.values()];
  return {
    source: "local",
    groups: all,
    itemCount: lines.reduce((n, l) => n + l.quantity, 0),
    subtotalSantim: all.reduce((n, g) => n + g.subtotalSantim, 0),
    hasProblems: false,
  };
}

function fromServer(cart: CartOut): CartView {
  return {
    source: "server",
    groups: cart.merchants.map((m) => ({
      merchantId: m.merchant_id,
      merchantName: m.name,
      merchantSlug: m.slug,
      isOpenNow: m.is_open_now,
      subtotalSantim: m.subtotal_santim,
      lines: m.items.map((item) => ({
        id: item.id,
        productId: item.product_id,
        name: item.product_name,
        imageUrl: item.image_url,
        iconKey: item.icon_key,
        quantity: item.quantity,
        optionNames: item.options.map((o) => o.name),
        note: item.note,
        unitPriceSantim: item.unit_price_santim,
        lineTotalSantim: item.line_total_santim,
        problems: item.problems.map((p) => p.code),
      })),
    })),
    itemCount: cart.item_count,
    subtotalSantim: cart.subtotal_santim,
    hasProblems: cart.has_problems,
  };
}

export function useServerCart(enabled: boolean) {
  return useQuery({
    queryKey: CART_QUERY_KEY,
    queryFn: () => unwrap(browserApi.GET("/api/v1/cart")),
    enabled,
  });
}

/**
 * The cart: in this browser for anonymous visitors, on the server once signed
 * in (CartMerge moves the browser's lines over at sign-in).
 */
export function useCart() {
  const client = useQueryClient();
  const session = useSession();
  const signedIn = Boolean(session.data);
  const local = useLocalCart();
  const server = useServerCart(signedIn);

  const setServerCart = (cart: CartOut) => {
    client.setQueryData(CART_QUERY_KEY, cart);
  };

  const add = useMutation({
    mutationFn: async (input: AddToCartInput) => {
      if (!signedIn) {
        addLocalLine({
          productId: input.product.id,
          merchantId: input.merchant.id,
          merchantSlug: input.merchant.slug,
          merchantName: input.merchant.name,
          name: input.product.name,
          imageUrl: input.product.imageUrl,
          iconKey: input.product.iconKey,
          unitPriceSantim:
            input.product.priceSantim + input.options.reduce((n, o) => n + o.priceDeltaSantim, 0),
          quantity: input.quantity,
          optionIds: input.options.map((o) => o.id),
          optionNames: input.options.map((o) => o.name),
          note: input.note,
        });
        return;
      }
      setServerCart(
        await unwrap(
          browserApi.POST("/api/v1/cart/items", {
            params: { header: { "Idempotency-Key": newIdempotencyKey() } },
            body: {
              product_id: input.product.id,
              quantity: input.quantity,
              option_ids: input.options.map((o) => o.id),
              note: input.note,
            },
          }),
        ),
      );
    },
  });

  const setQuantity = useMutation({
    mutationFn: async ({ id, quantity }: { id: string; quantity: number }) => {
      if (!signedIn) {
        setLocalQuantity(id, quantity);
        return;
      }
      setServerCart(
        await unwrap(
          browserApi.PATCH("/api/v1/cart/items/{item_id}", {
            params: { path: { item_id: id } },
            body: { quantity },
          }),
        ),
      );
    },
  });

  const remove = useMutation({
    mutationFn: async (id: string) => {
      if (!signedIn) {
        removeLocalLine(id);
        return;
      }
      await unwrap(
        browserApi.DELETE("/api/v1/cart/items/{item_id}", { params: { path: { item_id: id } } }),
      );
      await client.invalidateQueries({ queryKey: CART_QUERY_KEY });
    },
  });

  const view: CartView | null = signedIn
    ? server.data
      ? fromServer(server.data)
      : null
    : session.isPending
      ? null
      : fromLocal(local);

  return {
    view,
    signedIn,
    isLoading: session.isPending || (signedIn && server.isPending),
    error: signedIn ? server.error : null,
    refetch: server.refetch,
    add,
    setQuantity,
    remove,
  };
}
