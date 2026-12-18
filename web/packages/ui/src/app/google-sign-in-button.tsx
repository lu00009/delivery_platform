"use client";

import Script from "next/script";
import { useCallback, useEffect, useRef } from "react";

// The parts of Google Identity Services used here.
interface CredentialResponse {
  credential: string;
}
interface GoogleAccountsId {
  initialize(options: {
    client_id: string;
    callback: (response: CredentialResponse) => void;
    ux_mode?: "popup" | "redirect";
    use_fedcm_for_button?: boolean;
  }): void;
  renderButton(
    parent: HTMLElement,
    options: {
      type?: "standard" | "icon";
      theme?: "outline" | "filled_blue" | "filled_black";
      size?: "large" | "medium" | "small";
      text?: "signin_with" | "signup_with" | "continue_with" | "signin";
      shape?: "rectangular" | "pill";
      width?: number;
      locale?: string;
    },
  ): void;
}
declare global {
  interface Window {
    google?: { accounts: { id: GoogleAccountsId } };
  }
}

export const GOOGLE_GSI_SCRIPT = "https://accounts.google.com/gsi/client";

/**
 * Google's own "Continue with Google" button (Google Identity Services). The
 * ID token goes to `onCredential`, which posts it to the app's
 * /api/auth/google route handler; the browser never sees an API token.
 */
export function GoogleSignInButton({
  clientId,
  locale,
  onCredential,
}: {
  clientId: string;
  locale: string;
  onCredential: (idToken: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const callback = useRef(onCredential);
  useEffect(() => {
    callback.current = onCredential;
  }, [onCredential]);

  const render = useCallback(() => {
    const gsi = window.google?.accounts.id;
    if (!gsi || !container.current) return;
    gsi.initialize({
      client_id: clientId,
      callback: (response) => {
        callback.current(response.credential);
      },
      ux_mode: "popup",
      use_fedcm_for_button: true,
    });
    gsi.renderButton(container.current, {
      type: "standard",
      theme: "outline",
      size: "large",
      text: "continue_with",
      shape: "rectangular",
      width: Math.min(container.current.clientWidth || 320, 400),
      locale,
    });
  }, [clientId, locale]);

  return (
    <>
      <Script src={GOOGLE_GSI_SCRIPT} strategy="afterInteractive" onReady={render} />
      <div ref={container} className="flex min-h-12 w-full justify-center" />
    </>
  );
}
