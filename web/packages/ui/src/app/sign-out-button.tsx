"use client";

import { postAuth } from "@adamago/api-client/next/browser";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "../components/button";

/**
 * POST /api/auth/logout (revokes the refresh token, clears the cookies), then go to login.
 * The query cache is emptied too: the next account to sign in in this tab must
 * never see this one's data.
 */
export function SignOutButton({ loginPath }: { loginPath: string }) {
  const t = useTranslations("common");
  const router = useRouter();
  const queryClient = useQueryClient();
  const [pending, setPending] = useState(false);

  return (
    <Button
      variant="ghost"
      disabled={pending}
      onClick={() => {
        setPending(true);
        void postAuth("logout")
          .catch(() => undefined) // the cookies are cleared either way
          .finally(() => {
            queryClient.clear();
            router.replace(loginPath);
            router.refresh();
          });
      }}
    >
      {t("signOut")}
    </Button>
  );
}
