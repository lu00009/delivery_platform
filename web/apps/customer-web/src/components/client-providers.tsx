"use client";

import type { ReactNode } from "react";

import { CartMerge } from "@/lib/cart/cart-merge";

import { LoginDialogProvider } from "./login-dialog";
import { type SiteConfig, SiteConfigContext } from "./site-config";

export function ClientProviders({ children, ...config }: SiteConfig & { children: ReactNode }) {
  return (
    <SiteConfigContext.Provider value={config}>
      <LoginDialogProvider>
        <CartMerge />
        {children}
      </LoginDialogProvider>
    </SiteConfigContext.Provider>
  );
}
