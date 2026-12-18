"use client";

import { safeNextPath } from "@adamago/api-client/next/config";
import { PhoneLoginForm } from "@adamago/ui/app/phone-login-form";
import { useRouter } from "next/navigation";

import { useRefreshSession } from "@/lib/session";

/** The sign-in page's form: updates the cached session (header, cart merge) before leaving. */
export function LoginPageForm({ next, googleClientId }: { next: string | null; googleClientId: string }) {
  const router = useRouter();
  const refreshSession = useRefreshSession();
  return (
    <PhoneLoginForm
      next={next}
      homePath="/"
      googleClientId={googleClientId}
      onSignedIn={() => {
        void refreshSession().then(() => {
          router.replace(safeNextPath(next, "/"));
          router.refresh();
        });
      }}
    />
  );
}
