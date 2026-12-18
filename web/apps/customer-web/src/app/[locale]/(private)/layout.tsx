import type { ReactNode } from "react";

import { SiteHeader } from "@/components/site-header";
import { OfflineBanner } from "@/components/states";
import { requireSession } from "@/lib/server-auth";

/** Every page in this group needs a signed-in customer (proxy.ts checks it first). */
export default async function PrivateLayout({ children }: { children: ReactNode }) {
  await requireSession();
  return (
    <>
      <SiteHeader />
      <OfflineBanner />
      <main className="mx-auto w-full max-w-5xl px-4 py-6 md:px-8">{children}</main>
    </>
  );
}
