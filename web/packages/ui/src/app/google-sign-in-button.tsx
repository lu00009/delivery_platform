"use client";

import Script from "next/script";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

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

/** The script picks its language from `hl`; without it, from the visitor's country, not the page. */
export function googleScriptUrl(locale: string): string {
  // Google has no Afaan Oromo.
  return `${GOOGLE_GSI_SCRIPT}?hl=${locale === "am" ? "am" : "en"}`;
}

function subscribeDark(onChange: () => void): () => void {
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  media.addEventListener("change", onChange);
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => {
    media.removeEventListener("change", onChange);
    observer.disconnect();
  };
}

/** Whether the page is dark now: `data-theme`, else the system setting (tokens.css). */
function isDark(): boolean {
  const theme = document.documentElement.dataset.theme;
  return theme ? theme === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
}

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

  const dark = useSyncExternalStore(subscribeDark, isDark, () => false);

  // next/script keeps the first `onReady` it got, so that only says "loaded".
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    if (!loaded) return;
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
    container.current.replaceChildren();
    gsi.renderButton(container.current, {
      type: "standard",
      theme: dark ? "filled_black" : "outline",
      size: "large",
      text: "continue_with",
      shape: "rectangular",
      width: Math.min(container.current.clientWidth || 320, 400),
      locale,
    });
  }, [loaded, clientId, locale, dark]);

  return (
    <>
      <Script src={googleScriptUrl(locale)} strategy="afterInteractive" onReady={() => { setLoaded(true); }} />
      <div ref={container} className="flex min-h-12 w-full justify-center [color-scheme:light]" />
    </>
  );
}
