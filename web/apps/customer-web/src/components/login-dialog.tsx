"use client";

import { Dialog } from "@adamago/ui/components/dialog";
import { PhoneLoginForm } from "@adamago/ui/app/phone-login-form";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef, useState } from "react";

import { useRefreshSession } from "@/lib/session";

import { useSiteConfig } from "./site-config";

type OpenLogin = (onSignedIn?: () => void) => void;

const LoginDialogContext = createContext<OpenLogin>(() => undefined);

/** `openLogin(then?)`: sign in without leaving the page (cart, checkout button). */
export function useLoginDialog(): OpenLogin {
  return useContext(LoginDialogContext);
}

export function LoginDialogProvider({ children }: { children: ReactNode }) {
  const t = useTranslations("auth");
  const router = useRouter();
  const refreshSession = useRefreshSession();
  const { googleClientId } = useSiteConfig();
  const [open, setOpen] = useState(false);
  const then = useRef<(() => void) | undefined>(undefined);

  const openLogin = useCallback<OpenLogin>((onSignedIn) => {
    then.current = onSignedIn;
    setOpen(true);
  }, []);

  const value = useMemo(() => openLogin, [openLogin]);

  return (
    <LoginDialogContext.Provider value={value}>
      {children}
      <Dialog closeOnBackdrop open={open} onClose={() => { setOpen(false); }} title={t("signInTitle")} description={t("signInSubtitle")}>
        <PhoneLoginForm
          next={null}
          homePath="/"
          googleClientId={googleClientId}
          onSignedIn={() => {
            setOpen(false);
            void refreshSession().then(() => {
              router.refresh();
              then.current?.();
            });
          }}
        />
      </Dialog>
    </LoginDialogContext.Provider>
  );
}
