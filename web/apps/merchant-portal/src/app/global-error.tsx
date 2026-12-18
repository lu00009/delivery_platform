"use client";

import "./globals.css";

import { GlobalErrorPage } from "@adamago/ui/app/global-error-page";

export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body className="min-h-dvh bg-bg font-sans text-body text-text antialiased">
        <GlobalErrorPage reset={reset} />
      </body>
    </html>
  );
}
