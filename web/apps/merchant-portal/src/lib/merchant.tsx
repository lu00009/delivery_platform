"use client";

import { ApiError, type Schemas, unwrap } from "@adamago/api-client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";

import { api } from "./api";
import { readStoreCookie, writeStoreCookie } from "./store-cookie";

export type OwnerMerchant = Schemas["MerchantOwnerMeOut"];
export type StaffMerchant = Schemas["MerchantStaffMeOut"];
export type MyMerchant = OwnerMerchant | StaffMerchant;

export const merchantKeys = {
  me: (merchantId: string | null) => ["merchant", "me", merchantId] as const,
  all: ["merchant"] as const,
};

/** What GET /merchants/me said: a merchant, none yet, or several to choose from. */
export type MerchantState =
  | { kind: "loading" }
  | { kind: "error"; error: unknown; retry: () => void }
  | { kind: "none" }
  | { kind: "choose"; merchantIds: string[] }
  | { kind: "ready"; merchant: MyMerchant };

interface MerchantContextValue {
  state: MerchantState;
  /** Choose one of several stores (staff working for more than one). */
  choose: (merchantId: string | null) => void;
  /** Reload after a change (registration, settings). */
  refresh: () => Promise<void>;
}

const MerchantContext = createContext<MerchantContextValue | null>(null);

function merchantIdsOf(error: unknown): string[] | null {
  if (!(error instanceof ApiError) || error.code !== "MERCHANT_ID_REQUIRED") return null;
  const ids = error.details.merchant_ids;
  return Array.isArray(ids) ? ids.map(String) : [];
}

export function MerchantProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [chosen, setChosen] = useState<string | null>(() =>
    typeof document === "undefined" ? null : readStoreCookie(),
  );
  const query = useQuery({
    queryKey: merchantKeys.me(chosen),
    queryFn: () =>
      unwrap(api.GET("/api/v1/merchants/me", { params: { query: chosen ? { merchant_id: chosen } : {} } })),
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    meta: { silent: true },
  });

  const choose = useCallback((merchantId: string | null) => {
    writeStoreCookie(merchantId);
    setChosen(merchantId);
  }, []);
  const refresh = useCallback(async () => {
    await client.invalidateQueries({ queryKey: merchantKeys.all });
  }, [client]);

  const state = useMemo<MerchantState>(() => {
    if (query.data) return { kind: "ready", merchant: query.data };
    if (query.isPending) return { kind: "loading" };
    const error = query.error;
    const ids = merchantIdsOf(error);
    if (ids) return { kind: "choose", merchantIds: ids };
    if (error instanceof ApiError && error.code === "MERCHANT_NOT_FOUND") {
      // A chosen store they no longer work for: forget it and ask again.
      if (chosen) {
        queueMicrotask(() => {
          choose(null);
        });
        return { kind: "loading" };
      }
      return { kind: "none" };
    }
    return {
      kind: "error",
      error,
      retry: () => {
        void query.refetch();
      },
    };
  }, [query, chosen, choose]);

  const value = useMemo(() => ({ state, choose, refresh }), [state, choose, refresh]);
  return <MerchantContext.Provider value={value}>{children}</MerchantContext.Provider>;
}

export function useMerchantState(): MerchantContextValue {
  const value = useContext(MerchantContext);
  if (!value) throw new Error("useMerchantState outside MerchantProvider");
  return value;
}

/** The current merchant; only inside pages the gate renders once it is loaded. */
export function useMerchant(): {
  merchant: MyMerchant;
  merchantId: string;
  isOwner: boolean;
  owner: OwnerMerchant | null;
  refresh: () => Promise<void>;
} {
  const { state, refresh } = useMerchantState();
  if (state.kind !== "ready") throw new Error("useMerchant before the merchant loaded");
  const { merchant } = state;
  const owner = merchant.view === "owner" ? merchant : null;
  return { merchant, merchantId: merchant.id, isOwner: owner !== null, owner, refresh };
}
