import type { ReactNode } from "react";

import { SitePage } from "@/components/site-page";
import { requireSession } from "@/lib/server-auth";

/** Every page in this group needs a signed-in customer (proxy.ts checks it first). */
export default async function PrivateLayout({ children }: { children: ReactNode }) {
  await requireSession();
  return <SitePage>{children}</SitePage>;
}
